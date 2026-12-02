"""观测引用溯源领域服务。

覆盖规则：
1. 旧版来源描述迁移为可回查的观测引用，旧报告原结论原样保留、不可覆盖。
2. 迟到订正只能从行为观测「原记录详情页」发起；订正不新增独立观测记录，
   避免被误算成另一个独立来源。
3. 订正由另一位审核员独立审核（办理人 ≠ 请求人），审核可见原值/新值，
   审核成功产生可回查的订正确认号（CR-xxxx）；待审核确认号不得用于复算。
4. 复算（RC-xxxx）必须绑定该次采用说明：原观测（原口径）或已获准订正确认号，
   结果凭据必须指明究竟采用哪一个；乙报告来源不可核，禁止用当前观测冒充历史输入。
5. 新入口可回滚为旧字段；回滚期间旧入口登记的复算确认在恢复后仍然有效，
   两次编辑各自事实与实际采用的观测均可回查。
"""
from __future__ import annotations

from typing import Any

from app.provenance_seed import (
    JIA_ANALYSIS_ID,
    NIGHT_OBSERVATION_ID,
    NIGHT_DATE,
)
from app.store import store

BEHAVIOR_MODULE = "behavior_observe"
ANALYSIS_MODULE = "data_analysis"

CORRECTION_PREFIX = "CR"
RECALC_PREFIX = "RC"
BASIS_LABELS = {"original": "原观测（原口径）", "correction": "已批准订正（更正口径）"}
ENTRY_LABELS = {"legacy": "旧入口", "new": "新入口"}


class ProvenanceError(Exception):
    """业务规则拒绝；路由层转成 ok=False 的回执。"""


class ProvenanceService:
    # ── 入口状态（新入口 / 回滚旧字段） ──
    def entry_status(self) -> dict[str, Any]:
        enabled = store.get_setting("new_entry_enabled", "true") == "true"
        return {
            "new_entry_enabled": enabled,
            "active_entry": "新入口" if enabled else "旧入口（回滚中，旧字段已打开）",
        }

    def set_entry_status(self, enabled: bool, operator: str) -> dict[str, Any]:
        with store.edit_settings():
            db = store.active.get()[0]
            previous = store.get_setting("new_entry_enabled", "true") == "true"
            store.set_setting("new_entry_enabled", "true" if enabled else "false")
            db.execute(
                "CREATE TABLE IF NOT EXISTS entry_audit_log ("
                "seq INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)"
            )
            event = (
                f"{ '启用新入口' if enabled else '回滚为旧入口' }"
                f"|办理人={operator}|前态={'新入口' if previous else '旧入口'}"
            )
            db.execute("INSERT INTO entry_audit_log(payload) VALUES(?)", (event,))
        return self.entry_status()

    def entry_events(self) -> list[dict[str, str]]:
        active = store.active.get()
        db = active[0] if active else store.connect()
        try:
            db.execute(
                "CREATE TABLE IF NOT EXISTS entry_audit_log ("
                "seq INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)"
            )
            rows = db.execute(
                "SELECT payload FROM entry_audit_log ORDER BY seq"
            ).fetchall()
        finally:
            if not active:
                db.close()
        events = []
        for (line,) in rows:
            action, _, rest = line.partition("|")
            facts = dict(part.split("=", 1) for part in rest.split("|") if "=" in part)
            events.append({
                "event": action,
                "operator": facts.get("办理人", ""),
                "previous": facts.get("前态", ""),
            })
        return events

    # ── 行为观测与订正 ──
    def list_observations(self) -> list[dict[str, Any]]:
        return store.rows(BEHAVIOR_MODULE)

    def get_observation(self, observation_id: int) -> dict[str, Any]:
        entry = store.find(BEHAVIOR_MODULE, observation_id)
        if entry is None:
            raise ProvenanceError(f"观测记录 {observation_id} 不存在")
        return entry

    def list_corrections(self, status: str | None = None) -> list[dict[str, Any]]:
        items = []
        for observation in store.rows(BEHAVIOR_MODULE):
            for correction in observation.get("corrections", []):
                if status is None or correction.get("status") == status:
                    items.append({**correction, "observation": {
                        "id": observation["id"],
                        "观测对象": observation.get("观测对象"),
                        "观测日期": observation.get("观测日期"),
                        "参与个体数": observation.get("参与个体数"),
                    }})
        return items

    def _find_correction(self, confirmation_no: str) -> tuple[dict[str, Any], dict[str, Any]]:
        for observation in store.rows(BEHAVIOR_MODULE):
            for correction in observation.get("corrections", []):
                if correction.get("confirmation_no") == confirmation_no:
                    return observation, correction
        raise ProvenanceError(f"订正确认号 {confirmation_no} 不存在")

    def submit_correction(
        self,
        observation_id: int,
        *,
        field_name: str,
        new_value: str,
        reason: str,
        requester: str,
        requested_at: str,
    ) -> dict[str, Any]:
        field_name = (field_name or "").strip()
        new_value = str(new_value or "").strip()
        reason = (reason or "").strip()
        requester = (requester or "").strip()
        if not field_name or not new_value or not reason or not requester:
            raise ProvenanceError("订正字段、新值、订正理由和请求人都必须填写")
        if not requested_at:
            raise ProvenanceError("缺少请求时间")
        with store.edit(BEHAVIOR_MODULE):
            observation = store.find(BEHAVIOR_MODULE, observation_id)
            if observation is None:
                raise ProvenanceError(f"观测记录 {observation_id} 不存在，无法发起迟到订正")
            original_value = str(observation.get(field_name, "")).strip()
            if not original_value:
                raise ProvenanceError(f"观测记录没有字段「{field_name}」，无法订正")
            if original_value == new_value:
                raise ProvenanceError("新值与原值相同，不构成订正")
            # 待审核期间不得就同一字段重复发起，防止在原观测下堆出多条被误算为独立来源的记录。
            if any(item.get("field_name") == field_name and item.get("status") == "待审核"
                   for item in observation.get("corrections", [])):
                raise ProvenanceError("该观测同一字段已有待审核订正，不得再登记一条被误算为独立来源的新记录")
            with store.edit_settings():
                seq = store.next_seq("correction_seq")
            confirmation_no = f"{CORRECTION_PREFIX}-{seq:04d}"
            correction = {
                "confirmation_no": confirmation_no,
                "observation_id": observation_id,
                "field_name": field_name,
                "original_value": original_value,
                "new_value": new_value,
                "reason": reason,
                "requester": requester,
                "requested_at": requested_at,
                "reviewer": "",
                "reviewed_at": "",
                "status": "待审核",
            }
            observation.setdefault("corrections", []).append(correction)
            # 原观测值保持不变：订正获准前/后都不改写历史输入，原口径始终可复算。
            return dict(correction)

    def review_correction(
        self,
        confirmation_no: str,
        *,
        reviewer: str,
        reviewed_at: str,
        approved: bool,
        review_note: str = "",
    ) -> dict[str, Any]:
        reviewer = (reviewer or "").strip()
        if not reviewer:
            raise ProvenanceError("办理审核必须填写审核员")
        if not reviewed_at:
            raise ProvenanceError("缺少审核时间")
        with store.edit(BEHAVIOR_MODULE):
            _observation, correction = self._find_correction(confirmation_no)
            if correction["status"] != "待审核":
                raise ProvenanceError(
                    f"订正确认号 {confirmation_no} 状态为「{correction['status']}」，不能重复审核")
            # 独立审核：审核员必须是另一位办理人。
            if reviewer == correction["requester"]:
                raise ProvenanceError("审核员不能是订正请求人本人，须由另一位审核员独立审核")
            correction["reviewer"] = reviewer
            correction["reviewed_at"] = reviewed_at
            correction["review_note"] = (review_note or "").strip()
            correction["status"] = "已批准" if approved else "已退回"
            return dict(correction)

    # ── 数据分析：观测引用与复算 ──
    def list_analyses(self) -> list[dict[str, Any]]:
        return store.rows(ANALYSIS_MODULE)

    def get_analysis(self, analysis_id: int) -> dict[str, Any]:
        entry = store.find(ANALYSIS_MODULE, analysis_id)
        if entry is None:
            raise ProvenanceError(f"分析记录 {analysis_id} 不存在")
        return entry

    def _traceable_refs(self, analysis: dict[str, Any]) -> list[dict[str, Any]]:
        return [ref for ref in analysis.get("source_references", []) if ref.get("traceable")]

    def _adopt_observation_value(
        self, analysis: dict[str, Any], *, basis: str, observation_id: int | None,
        correction_no: str,
    ) -> tuple[int, dict[str, Any], dict[str, Any] | None]:
        """解析该次采用说明绑定的同夜观测版本，返回 (采用值, 观测, 订正)。"""
        refs = self._traceable_refs(analysis)
        if not refs:
            raise ProvenanceError(
                "这份分析的来源不可回查（仅有描述/出处未明）：只能回看原材料，"
                "不能用当前观测冒充历史输入")
        bound_ids = {ref.get("observation_id") for ref in refs}
        if observation_id is None or observation_id not in bound_ids:
            raise ProvenanceError("复算必须绑定这份分析已迁移的同一次可核观测")
        observation = store.find(BEHAVIOR_MODULE, observation_id)
        if observation is None:
            raise ProvenanceError(f"绑定的观测记录 {observation_id} 不存在")
        try:
            original = int(str(observation.get("参与个体数", "")).strip())
        except ValueError:
            raise ProvenanceError("原观测参与个体数不是数字，无法复算")

        if basis == "original":
            return original, observation, None

        if basis == "correction":
            if not correction_no:
                raise ProvenanceError("更正口径必须绑定已获准的订正确认号")
            _obs, correction = self._find_correction(correction_no)
            if correction.get("observation_id") != observation_id:
                raise ProvenanceError("订正确认号与绑定的观测不是同一次观测")
            if correction.get("status") != "已批准":
                raise ProvenanceError(
                    f"订正确认号 {correction_no} 状态为「{correction.get('status')}」，"
                    "审核获准前不得用于复算")
            try:
                return int(correction["new_value"]), observation, correction
            except (KeyError, ValueError):
                raise ProvenanceError("订正确认号的新值无法解析为数字")

        raise ProvenanceError("basis 只能是 original（原口径）或 correction（更正口径）")

    def register_recalculation(
        self,
        analysis_id: int,
        *,
        entry: str,
        basis: str,
        observation_id: int | None,
        correction_no: str,
        operator: str,
        submitted_at: str,
        round_no: int | None = None,
        adoption_note: str = "",
    ) -> dict[str, Any]:
        operator = (operator or "").strip()
        adoption_note = (adoption_note or "").strip()
        if not operator:
            raise ProvenanceError("复算登记必须留下办理人")
        if not submitted_at:
            raise ProvenanceError("缺少提交时间")
        if entry not in ENTRY_LABELS:
            raise ProvenanceError("entry 只能是 legacy（旧入口）或 new（新入口）")
        if basis not in BASIS_LABELS:
            raise ProvenanceError("basis 只能是 original 或 correction")

        with store.edit(ANALYSIS_MODULE):
            analysis = store.find(ANALYSIS_MODULE, analysis_id)
            if analysis is None:
                raise ProvenanceError(f"分析记录 {analysis_id} 不存在")
            if basis not in analysis.get("allowed_basis", []):
                raise ProvenanceError(f"这份分析不允许采用「{BASIS_LABELS[basis]}」")

            new_entry_enabled = store.get_setting("new_entry_enabled", "true") == "true"
            if entry == "new" and not new_entry_enabled:
                raise ProvenanceError("新入口回滚期间不能登记新入口复算，请改用旧入口")
            if entry == "legacy" and new_entry_enabled:
                raise ProvenanceError("新入口启用期间旧入口仅可查看，复算请走新入口")

            adopted_value, observation, correction = self._adopt_observation_value(
                analysis,
                basis=basis,
                observation_id=observation_id,
                correction_no=(correction_no or "").strip(),
            )
            baseline = int(analysis.get("comparison_draft", {}).get("baseline_value", 20))
            if round_no is None:
                round_no = int(analysis.get("comparison_draft", {}).get("round_no", 1))
            with store.edit_settings():
                seq = store.next_seq("recalc_seq")
            confirmation_no = f"{RECALC_PREFIX}-{seq:04d}"
            credential = (
                f"复算凭据 {confirmation_no}：采用"
                + (f"原观测 {BEHAVIOR_MODULE}#{observation['id']}（原口径 {adopted_value} 只）"
                   if basis == "original"
                   else f"已批准订正确认号 {correction['confirmation_no']}（更正口径 {adopted_value} 只）")
                + f"，较前夜已核 {baseline} 只"
                + (f"少 {abs(adopted_value - baseline)} 只" if adopted_value < baseline
                   else f"多 {abs(adopted_value - baseline)} 只" if adopted_value > baseline
                   else "持平")
            )
            record = {
                "confirmation_no": confirmation_no,
                "round_no": round_no,
                "entry": ENTRY_LABELS[entry],
                "basis": basis,
                "basis_label": BASIS_LABELS[basis],
                "observation_id": observation["id"],
                "correction_confirmation_no": correction["confirmation_no"] if correction else "",
                "adopted_value": adopted_value,
                "baseline_value": baseline,
                "delta": adopted_value - baseline,
                "operator": operator,
                "submitted_at": submitted_at,
                "status": "已提交",
                "result_credential": credential,
                "adoption_note": adoption_note,
                "rolled_back": not new_entry_enabled,
            }
            analysis.setdefault("recalculations", []).append(record)
            return dict(record)

    def comparison_overview(self, analysis_id: int) -> dict[str, Any]:
        """新一轮比较：审核员可看哪份采用说明已一起采用、哪份还需要处理。"""
        analysis = self.get_analysis(analysis_id)
        refs = []
        recalcs = analysis.get("recalculations", [])
        for ref in analysis.get("source_references", []):
            if not ref.get("traceable"):
                refs.append({**ref, "adopted": False,
                             "pending_reason": "来源不可核：仅可回看原材料/出处未明说明"})
                continue
            obs_id = ref.get("observation_id")
            adopted = [r for r in recalcs if r.get("observation_id") == obs_id]
            refs.append({
                **ref,
                "adopted": bool(adopted),
                "adopted_confirmations": [r["confirmation_no"] for r in adopted],
                "pending_reason": "" if adopted else "还需要处理：尚未绑定该观测提交复算",
            })
        corrections = []
        for observation in store.rows(BEHAVIOR_MODULE):
            for correction in observation.get("corrections", []):
                if any(ref.get("observation_id") == observation["id"]
                       for ref in self._traceable_refs(analysis)):
                    used = any(
                        r.get("correction_confirmation_no") == correction["confirmation_no"]
                        for r in recalcs)
                    corrections.append({
                        **correction,
                        "usable": correction["status"] == "已批准",
                        "adopted": used,
                        "pending_reason": "" if used else (
                            "已获准，可按更正口径采用" if correction["status"] == "已批准"
                            else f"{correction['status']}：批准前不得使用"),
                    })
        return {
            "analysis_id": analysis_id,
            "analysis_topic": analysis.get("分析主题"),
            "published_conclusion": analysis.get("分析结论"),
            "published_conclusion_locked": analysis.get("published_conclusion_locked", True),
            "legacy_source_text": analysis.get("数据来源"),
            "allowed_basis": analysis.get("allowed_basis", []),
            "allowed_basis_labels": [BASIS_LABELS[b] for b in analysis.get("allowed_basis", [])],
            "draft": analysis.get("comparison_draft", {}),
            "entry_status": self.entry_status(),
            "source_references": refs,
            "available_corrections": corrections,
            "recalculations": recalcs,
        }

    def scenario_facts(self) -> dict[str, Any]:
        """把题目里的固定数字事实集中暴露，便于核对与回归测试。"""
        jia = self.get_analysis(JIA_ANALYSIS_ID)
        observation = self.get_observation(NIGHT_OBSERVATION_ID)
        corrections = {c["confirmation_no"]: c for c in observation.get("corrections", [])}
        return {
            "night_date": NIGHT_DATE,
            "original_observation": {
                "observation_id": NIGHT_OBSERVATION_ID,
                "value": int(observation["参与个体数"]),
            },
            "approved_correction": {
                "confirmation_no": "CR-0001",
                "value": int(corrections["CR-0001"]["new_value"]),
                "status": corrections["CR-0001"]["status"],
            },
            "late_correction": {
                "confirmation_no": "CR-0002",
                "value": int(corrections["CR-0002"]["new_value"]),
                "status": corrections["CR-0002"]["status"],
            },
            "baseline_value": jia["comparison_draft"]["baseline_value"],
            "expected": {
                "original_basis_delta": 18 - 20,
                "correction_basis_delta": 21 - 20,
            },
        }


provenance_service = ProvenanceService()
