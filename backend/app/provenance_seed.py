"""旧版来源描述 → 可回查观测引用的迁移与场景事实（幂等）。

领域事实（同一主题「同夜行为观测」两份旧报告）：
- 甲报告：留有可核原观察 18 只（behavior_observe#8）。
- 乙报告：只有描述，无可核原观察，只能回看原材料与出处未明说明。
- 同夜已核更正 CR-0001：20 只（切换新入口前已批准）。
- 迟到更正 CR-0002：21 只（保存待审，批准前一律不得用于复算）。

迁移原则：只补缺、不改写。旧报告原结论与自由文本字段原样保留，
新增的引用、订正、复算事实挂在独立字段里，回滚时旧字段仍可打开。
"""
from __future__ import annotations

from typing import Any

# 同夜行为观测：甲留下的可核原观察（18 只）。
NIGHT_OBSERVATION_ID = 8
# 同一主题的两份旧版数据分析：甲（可核）、乙（仅描述）。
JIA_ANALYSIS_ID = 7
YI_ANALYSIS_ID = 8

NIGHT_DATE = "2026-08-12"

# 已批准的同夜更正（20 只）与迟到更正（21 只，待审）。
APPROVED_CORRECTION = {
    "confirmation_no": "CR-0001",
    "observation_id": NIGHT_OBSERVATION_ID,
    "field_name": "参与个体数",
    "original_value": "18",
    "new_value": "20",
    "reason": "同夜复核红外相机底片，剔除 2 只重复计数后重新核定群规模",
    "requester": "陈小东",
    "requested_at": "2026-08-13 09:20:00",
    "reviewer": "李雪茹",
    "reviewed_at": "2026-08-13 14:05:00",
    "status": "已批准",
}

PENDING_CORRECTION = {
    "confirmation_no": "CR-0002",
    "observation_id": NIGHT_OBSERVATION_ID,
    "field_name": "参与个体数",
    "original_value": "18",
    "new_value": "21",
    "reason": "次日补点发现 3 只亚成体漏记，申请迟到订正为 21 只",
    "requester": "陈小东",
    "requested_at": "2026-08-14 08:10:00",
    "reviewer": "",
    "reviewed_at": "",
    "status": "待审核",
}


def _night_observation() -> dict[str, Any]:
    return {
        "id": NIGHT_OBSERVATION_ID,
        "status": "已审核",
        "pending": False,
        "abnormal": False,
        "观测对象": "藏羚羊#卓乃湖夜栖群",
        "行为类型": "夜栖集群行为",
        "起止时间": f"{NIGHT_DATE} 21:00-{NIGHT_DATE} 23:30",
        "参与个体数": "18",
        "环境条件": "晴夜 3°C 高寒草甸",
        "观测人": "陈小东",
        "观测日期": NIGHT_DATE,
        "备注说明": "甲报告可核原观察；原记录详情页可发起迟到订正，订正不新增独立观测",
    }


def _ensure_behavior(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not any(row.get("id") == NIGHT_OBSERVATION_ID for row in rows):
        rows.append(_night_observation())
    target = next(row for row in rows if row["id"] == NIGHT_OBSERVATION_ID)
    target.setdefault("corrections", [])
    existing = {item.get("confirmation_no") for item in target["corrections"]}
    for correction in (APPROVED_CORRECTION, PENDING_CORRECTION):
        if correction["confirmation_no"] not in existing:
            target["corrections"].append(dict(correction))
    return rows


def _jia_analysis() -> dict[str, Any]:
    return {
        "id": JIA_ANALYSIS_ID,
        "status": "已报告",
        "pending": False,
        "abnormal": False,
        "分析主题": "卓乃湖同夜藏羚羊夜栖集群规模比较（甲报告）",
        # 旧版自由文本来源描述原样保留，回滚时仍可打开。
        "数据来源": "behavior_observe 同夜行为观测描述（旧版来源文本）",
        "分析方法": "同夜观察计数比较",
        "分析结论": "原结论保持原样：同夜夜栖集群规模与前一调查夜基本持平",
        "可视化产出": "夜栖集群计数对照表",
        "分析人": "陈小东",
        "分析日期": "2026-08-13",
        "备注说明": "甲报告：留有可核原观察 18 只，原结论已对外发出，不得覆盖",
    }


def _yi_analysis() -> dict[str, Any]:
    return {
        "id": YI_ANALYSIS_ID,
        "status": "已报告",
        "pending": False,
        "abnormal": False,
        "分析主题": "卓乃湖同夜藏羚羊夜栖集群规模比较（乙报告）",
        "数据来源": "同夜行为观测文字描述（无原始观察编号，出处未明）",
        "分析方法": "描述性归纳",
        "分析结论": "原结论保持原样：夜栖集群活跃，规模未见异常波动",
        "可视化产出": "—",
        "分析人": "王国栋",
        "分析日期": "2026-08-13",
        "备注说明": "乙报告：仅有描述、无可核原观察；只能回看原材料，不能用当前观测冒充历史输入",
    }


def _ensure_analysis(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not any(row.get("id") == JIA_ANALYSIS_ID for row in rows):
        rows.append(_jia_analysis())
    if not any(row.get("id") == YI_ANALYSIS_ID for row in rows):
        rows.append(_yi_analysis())

    jia = next(row for row in rows if row["id"] == JIA_ANALYSIS_ID)
    yi = next(row for row in rows if row["id"] == YI_ANALYSIS_ID)

    # 甲：迁移为可回查的观测引用（同一次观测继续复算）。
    jia.setdefault("source_references", [])
    if not any(ref.get("observation_id") == NIGHT_OBSERVATION_ID
               for ref in jia["source_references"]):
        jia["source_references"].append({
            "ref_key": f"REF-behavior_observe-{NIGHT_OBSERVATION_ID}",
            "module": "behavior_observe",
            "observation_id": NIGHT_OBSERVATION_ID,
            "traceable": True,
            "legacy_text": "behavior_observe 同夜行为观测描述（旧版来源文本）",
            "note": "甲留有可核原观察 18 只，按同次观测继续复算",
            "migrated_at": "2026-08-13 15:00:00",
        })
    jia.setdefault("recalculations", [])
    existing_rc = {item.get("confirmation_no") for item in jia["recalculations"]}
    # 切换时两项编辑都属于这份分析：旧入口按原观测复算、新入口按同夜已核更正复算。
    seeded_recalcs = [
        {
            "confirmation_no": "RC-0001",
            "round_no": 1,
            "entry": "旧入口",
            "basis": "original",
            "observation_id": NIGHT_OBSERVATION_ID,
            "correction_confirmation_no": "",
            "adopted_value": 18,
            "baseline_value": 20,
            "delta": -2,
            "operator": "陈小东",
            "submitted_at": "2026-08-13 15:10:00",
            "status": "已提交",
            "result_credential": "复算凭据 RC-0001：采用原观测 behavior_observe#8（原口径 18 只），较前夜已核 20 只少 2 只",
            "adoption_note": "切换时旧入口编辑：按原观测复算",
            "rolled_back": False,
        },
        {
            "confirmation_no": "RC-0002",
            "round_no": 1,
            "entry": "新入口",
            "basis": "correction",
            "observation_id": NIGHT_OBSERVATION_ID,
            "correction_confirmation_no": "CR-0001",
            "adopted_value": 20,
            "baseline_value": 20,
            "delta": 0,
            "operator": "王国栋",
            "submitted_at": "2026-08-13 15:20:00",
            "status": "已提交",
            "result_credential": "复算凭据 RC-0002：采用已批准订正确认号 CR-0001（同夜已核更正 20 只），与前夜持平",
            "adoption_note": "切换时新入口编辑：按同夜已核更正复算",
            "rolled_back": False,
        },
    ]
    for recalc in seeded_recalcs:
        if recalc["confirmation_no"] not in existing_rc:
            jia["recalculations"].append(dict(recalc))
    # 同主题比较可沿用原口径，也可在订正获准后采用更正口径。
    jia.setdefault("allowed_basis", ["original", "correction"])
    jia.setdefault("published_conclusion_locked", True)
    jia.setdefault("comparison_draft", {"round_no": 1, "baseline_value": 20})

    # 乙：来源不可核，只保留原材料与出处未明说明，禁止绑定当前观测冒充历史输入。
    yi.setdefault("source_references", [])
    if not yi["source_references"]:
        yi["source_references"].append({
            "ref_key": "REF-RAW-MATERIAL-UNKNOWN",
            "module": "behavior_observe",
            "observation_id": None,
            "traceable": False,
            "legacy_text": "同夜行为观测文字描述（无原始观察编号，出处未明）",
            "raw_material": "野外记录本扫描件 /archive/2026/notes/ZNL_0812（未对应到具体观测编号）",
            "note": "乙只有描述：可回看原材料与出处未明说明，不能用当前观测冒充历史输入",
            "migrated_at": "2026-08-13 15:00:00",
        })
    yi.setdefault("recalculations", [])
    yi.setdefault("allowed_basis", ["original"])
    yi.setdefault("published_conclusion_locked", True)
    return rows


def ensure_provenance(module: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按模块做幂等迁移；已存在的引用、订正、复算事实一律不改写。"""
    if module == "behavior_observe":
        return _ensure_behavior(rows)
    if module == "data_analysis":
        return _ensure_analysis(rows)
    return rows
