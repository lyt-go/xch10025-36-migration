#!/usr/bin/env python3
"""观测引用溯源端到端回放（仅用标准库，无需额外依赖）。

用法：
  1. 启动后端：cd backend && ./run.sh
  2. python3 -I tests/e2e_provenance.py
可通过环境变量 WORKBENCH_BASE 覆盖地址（默认 http://127.0.0.1:8000/api/provenance）。
脚本会在当前数据库上追加数据，复验干净流程前请删除 backend/runtime/workbench.sqlite3 后重启。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("WORKBENCH_BASE", "http://127.0.0.1:8000/api/provenance")
PASS = 0
FAIL = 0


def call(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return {"ok": False, "message": f"HTTP {exc.code}: {exc.read().decode()}", "data": None}


def check(label: str, cond: bool, extra: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"[PASS] {label}")
    else:
        FAIL += 1
        print(f"[FAIL] {label} {extra}")


def must_fail(label: str, result) -> None:
    check(label, result["ok"] is False, result.get("message", ""))


def main() -> int:
    facts = call("GET", "/scenario-facts")["data"]
    check("甲可核原观察=18", facts["original_observation"]["value"] == 18)
    check("同夜已核 CR-0001=20 已批准",
          facts["approved_correction"]["value"] == 20
          and facts["approved_correction"]["status"] == "已批准")
    check("迟到更正 CR-0002=21 待审核",
          facts["late_correction"]["value"] == 21
          and facts["late_correction"]["status"] == "待审核")
    check("前夜基线=20", facts["baseline_value"] == 20)

    comp = call("GET", "/analyses/7/comparison")["data"]
    seeded = {r["confirmation_no"]: r for r in comp["recalculations"]}
    check("切换时旧入口按原观测复算 RC-0001",
          seeded["RC-0001"]["entry"] == "旧入口" and seeded["RC-0001"]["basis"] == "original"
          and seeded["RC-0001"]["adopted_value"] == 18)
    check("切换时新入口按同夜已核更正复算 RC-0002",
          seeded["RC-0002"]["entry"] == "新入口" and seeded["RC-0002"]["basis"] == "correction"
          and seeded["RC-0002"]["correction_confirmation_no"] == "CR-0001"
          and seeded["RC-0002"]["adopted_value"] == 20)

    obs = call("GET", "/observations/8")["data"]
    check("甲的原观测可打开且原值仍为18", obs["参与个体数"] == "18")
    yi = call("GET", "/analyses/8/comparison")["data"]
    check("乙来源不可回查", yi["source_references"][0]["traceable"] is False)
    must_fail("乙不能用当前观测冒充历史输入", call("POST", "/analyses/8/recalculations", {
        "entry": "new", "basis": "original", "observation_id": 8,
        "operator": "王国栋", "submitted_at": "2026-08-14 09:00"}))

    must_fail("待审核订正确认号不能复算", call("POST", "/analyses/7/recalculations", {
        "entry": "new", "basis": "correction", "observation_id": 8,
        "correction_confirmation_no": "CR-0002",
        "operator": "王国栋", "submitted_at": "2026-08-14 09:00"}))
    rc1 = call("POST", "/analyses/7/recalculations", {
        "entry": "new", "basis": "original", "observation_id": 8,
        "operator": "王国栋", "submitted_at": "2026-08-14 09:05",
        "adoption_note": "新一轮比较沿用原口径"})
    check("原口径复算 18 只、delta=-2",
          rc1["ok"] and rc1["data"]["adopted_value"] == 18 and rc1["data"]["delta"] == -2)
    check("凭据指明采用原观测", "原观测" in rc1["data"]["result_credential"])

    must_fail("审核员不能是请求人本人", call("POST", "/corrections/CR-0002/review", {
        "reviewer": "陈小东", "reviewed_at": "2026-08-14 10:00", "approved": True}))
    rv = call("POST", "/corrections/CR-0002/review", {
        "reviewer": "李雪茹", "reviewed_at": "2026-08-14 10:10",
        "approved": True, "review_note": "底片复核无误"})
    check("独立审核批准 CR-0002", rv["ok"] and rv["data"]["status"] == "已批准"
          and rv["data"]["original_value"] == "18" and rv["data"]["new_value"] == "21")
    obs2 = call("GET", "/observations/8")["data"]
    check("订正不新增独立观测且原值保留",
          len(call("GET", "/observations")["data"]) == 8 and obs2["参与个体数"] == "18")

    rc2 = call("POST", "/analyses/7/recalculations", {
        "entry": "new", "basis": "correction", "observation_id": 8,
        "correction_confirmation_no": "CR-0002",
        "operator": "王国栋", "submitted_at": "2026-08-14 10:30",
        "adoption_note": "采用已批准迟到订正"})
    check("更正口径复算 21 只、delta=+1",
          rc2["ok"] and rc2["data"]["adopted_value"] == 21 and rc2["data"]["delta"] == 1)
    check("凭据指明采用订正确认号",
          "CR-0002" in rc2["data"]["result_credential"]
          and "更正口径" in rc2["data"]["result_credential"])
    rc3 = call("POST", "/analyses/7/recalculations", {
        "entry": "new", "basis": "original", "observation_id": 8,
        "operator": "王国栋", "submitted_at": "2026-08-14 10:35"})
    check("批准后原观测仍可按旧口径复算",
          rc3["ok"] and rc3["data"]["adopted_value"] == 18 and rc3["data"]["delta"] == -2)
    check("已对外原结论未被覆盖",
          call("GET", "/analyses/7")["data"]["分析结论"].startswith("原结论保持原样"))

    es = call("PUT", "/entry-status", {"new_entry_enabled": False, "operator": "负责人张凤龙"})
    check("回滚为旧入口", es["ok"] and es["data"]["new_entry_enabled"] is False)
    must_fail("回滚期间新入口登记被拒", call("POST", "/analyses/7/recalculations", {
        "entry": "new", "basis": "original", "observation_id": 8,
        "operator": "王国栋", "submitted_at": "2026-08-14 11:00"}))
    rc4 = call("POST", "/analyses/7/recalculations", {
        "entry": "legacy", "basis": "original", "observation_id": 8,
        "operator": "陈小东", "submitted_at": "2026-08-14 11:10",
        "adoption_note": "回滚期间旧入口复算确认"})
    check("回滚期旧入口可登记且留办理人",
          rc4["ok"] and rc4["data"]["entry"] == "旧入口" and rc4["data"]["operator"] == "陈小东"
          and rc4["data"]["rolled_back"] is True)

    es2 = call("PUT", "/entry-status", {"new_entry_enabled": True, "operator": "负责人张凤龙"})
    check("恢复新入口", es2["ok"] and es2["data"]["new_entry_enabled"] is True)
    all_rc = call("GET", "/analyses/7/comparison")["data"]["recalculations"]
    check("恢复后找得到全部复算事实",
          len(all_rc) >= 6 and all(r["status"] == "已提交" for r in all_rc))
    check("回滚期旧入口那笔仍然有效",
          any(r["confirmation_no"] == rc4["data"]["confirmation_no"]
              and r["status"] == "已提交" for r in all_rc))
    must_fail("恢复后旧入口不能再登记", call("POST", "/analyses/7/recalculations", {
        "entry": "legacy", "basis": "original", "observation_id": 8,
        "operator": "陈小东", "submitted_at": "2026-08-14 12:00"}))
    ref = call("GET", "/analyses/7/comparison")["data"]["source_references"][0]
    check("比较视图显示来源已一起采用", ref["adopted"] is True)
    events = call("GET", "/entry-status")["data"]["events"]
    check("两次入口切换均有办理留痕",
          [e["event"] for e in events] == ["回滚为旧入口", "启用新入口"]
          and all(e["operator"] == "负责人张凤龙" for e in events))

    cc = call("POST", "/observations/8/corrections", {
        "field_name": "参与个体数", "new_value": "22", "reason": "再次补点",
        "requester": "陈小东", "requested_at": "2026-08-14 13:00"})
    check("新订正只保存为待审核", cc["ok"] and cc["data"]["status"] == "待审核")
    must_fail("只保存未审的确认号不能复算", call("POST", "/analyses/7/recalculations", {
        "entry": "new", "basis": "correction", "observation_id": 8,
        "correction_confirmation_no": cc["data"]["confirmation_no"],
        "operator": "王国栋", "submitted_at": "2026-08-14 13:10"}))
    rv2 = call("POST", f"/corrections/{cc['data']['confirmation_no']}/review", {
        "reviewer": "李雪茹", "reviewed_at": "2026-08-14 13:30", "approved": True})
    check("审核员核实后批准同一编号",
          rv2["ok"] and rv2["data"]["confirmation_no"] == cc["data"]["confirmation_no"])
    rc5 = call("POST", "/analyses/7/recalculations", {
        "entry": "new", "basis": "correction", "observation_id": 8,
        "correction_confirmation_no": cc["data"]["confirmation_no"],
        "operator": "王国栋", "submitted_at": "2026-08-14 13:40"})
    check("核实后用同一编号继续复算",
          rc5["ok"] and rc5["data"]["correction_confirmation_no"] == cc["data"]["confirmation_no"]
          and rc5["data"]["adopted_value"] == 22)

    print(f"\n==== 通过 {PASS} 项，失败 {FAIL} 项 ====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
