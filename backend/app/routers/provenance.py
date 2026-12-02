"""观测引用溯源路由：迟到订正、独立审核、复算登记与入口回滚。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.provenance import (
    ENTRY_LABELS,
    ProvenanceError,
    provenance_service,
)

router = APIRouter(prefix="/api/provenance", tags=["观测引用溯源"])


class Result(BaseModel):
    ok: bool
    message: str
    data: dict[str, Any] | list[Any] | None = None


def _ok(message: str, data: Any = None) -> Result:
    return Result(ok=True, message=message, data=data)


def _fail(message: str) -> Result:
    return Result(ok=False, message=message, data=None)


class CorrectionPayload(BaseModel):
    # observation_id 以路径参数为准，请求体不再强制要求。
    observation_id: int | None = None
    field_name: str = "参与个体数"
    new_value: str
    reason: str
    requester: str
    requested_at: str


class ReviewPayload(BaseModel):
    reviewer: str
    reviewed_at: str
    approved: bool = True
    review_note: str = ""


class RecalcPayload(BaseModel):
    entry: str = Field(description="legacy=旧入口，new=新入口")
    basis: str = Field(description="original=原口径，correction=更正口径")
    observation_id: int | None = None
    correction_confirmation_no: str = ""
    operator: str
    submitted_at: str
    round_no: int | None = None
    adoption_note: str = ""


class EntryStatusPayload(BaseModel):
    new_entry_enabled: bool
    operator: str


@router.get("/entry-status", response_model=Result)
def get_entry_status() -> Result:
    return _ok("入口状态读取成功", {
        **provenance_service.entry_status(),
        "events": provenance_service.entry_events(),
    })


@router.put("/entry-status", response_model=Result)
def update_entry_status(payload: EntryStatusPayload) -> Result:
    status = provenance_service.set_entry_status(
        payload.new_entry_enabled, payload.operator)
    return _ok("入口状态已切换", status)


@router.get("/observations", response_model=Result)
def observations() -> Result:
    return _ok("观测列表读取成功", provenance_service.list_observations())


@router.get("/observations/{observation_id}", response_model=Result)
def observation_detail(observation_id: int) -> Result:
    try:
        return _ok("观测详情读取成功", provenance_service.get_observation(observation_id))
    except ProvenanceError as exc:
        return _fail(str(exc))


@router.get("/corrections", response_model=Result)
def corrections(status: str | None = None) -> Result:
    return _ok("订正列表读取成功", provenance_service.list_corrections(status))


@router.post("/observations/{observation_id}/corrections", response_model=Result)
def submit_correction(observation_id: int, payload: CorrectionPayload) -> Result:
    try:
        correction = provenance_service.submit_correction(
            observation_id,
            field_name=payload.field_name,
            new_value=payload.new_value,
            reason=payload.reason,
            requester=payload.requester,
            requested_at=payload.requested_at,
        )
    except ProvenanceError as exc:
        return _fail(str(exc))
    return _ok("迟到订正请求已保存，等待另一位审核员独立审核", correction)


@router.post("/corrections/{confirmation_no}/review", response_model=Result)
def review_correction(confirmation_no: str, payload: ReviewPayload) -> Result:
    try:
        correction = provenance_service.review_correction(
            confirmation_no,
            reviewer=payload.reviewer,
            reviewed_at=payload.reviewed_at,
            approved=payload.approved,
            review_note=payload.review_note,
        )
    except ProvenanceError as exc:
        return _fail(str(exc))
    verb = "批准" if payload.approved else "退回"
    return _ok(
        f"订正确认号 {confirmation_no} 已{verb}，原值 {correction['original_value']} / 新值 {correction['new_value']} 可回查",
        correction,
    )


@router.get("/analyses", response_model=Result)
def analyses() -> Result:
    return _ok("分析列表读取成功", provenance_service.list_analyses())


@router.get("/analyses/{analysis_id}", response_model=Result)
def analysis_detail(analysis_id: int) -> Result:
    try:
        return _ok("分析详情读取成功", provenance_service.get_analysis(analysis_id))
    except ProvenanceError as exc:
        return _fail(str(exc))


@router.get("/analyses/{analysis_id}/comparison", response_model=Result)
def comparison(analysis_id: int) -> Result:
    try:
        return _ok("比较视图读取成功", provenance_service.comparison_overview(analysis_id))
    except ProvenanceError as exc:
        return _fail(str(exc))


@router.post("/analyses/{analysis_id}/recalculations", response_model=Result)
def register_recalculation(analysis_id: int, payload: RecalcPayload) -> Result:
    if payload.entry not in ENTRY_LABELS:
        return _fail("entry 只能是 legacy（旧入口）或 new（新入口）")
    try:
        record = provenance_service.register_recalculation(
            analysis_id,
            entry=payload.entry,
            basis=payload.basis,
            observation_id=payload.observation_id,
            correction_no=payload.correction_confirmation_no,
            operator=payload.operator,
            submitted_at=payload.submitted_at,
            round_no=payload.round_no,
            adoption_note=payload.adoption_note,
        )
    except ProvenanceError as exc:
        return _fail(str(exc))
    return _ok("复算确认已登记", record)


@router.get("/scenario-facts", response_model=Result)
def scenario_facts() -> Result:
    return _ok("场景事实读取成功", provenance_service.scenario_facts())
