#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综测工作台 API：导入、申报审核、计算告警、公示申诉与导出。"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.auth_middleware import (
    get_current_user,
    get_student_user,
    get_teacher_or_admin,
)
from app.core.logger import get_logger
from app.models.auth import TokenData, UserRole
from app.models.tortoise_models import (
    ComprehensiveScore,
    Student,
    ZcAlert,
    ZcAppeal,
    ZcDeclaration,
    ZcPublicity,
)
from app.services import zc_rules
from app.services import zc_workflow_service as svc

router = APIRouter(prefix="/zc", tags=["综测工作台"])
logger = get_logger(__name__)

MAX_IMPORT_BYTES = 15 * 1024 * 1024
CATEGORIES = {"A1", "A2", "A3", "C1", "C2", "C3", "C4"}


class DeclarationCreate(BaseModel):
    academic_year: str = svc.DEFAULT_YEAR
    semester: str = svc.DEFAULT_SEMESTER
    category: str
    rule_code: Optional[str] = None
    item_name: str = Field(..., min_length=2, max_length=255)
    params: Dict[str, Any] = Field(default_factory=dict)
    claimed_score: Optional[float] = None
    evidence: Optional[str] = None


class ReviewRequest(BaseModel):
    status: str = Field(..., description="approved / rejected")
    approved_score: Optional[float] = None
    override_score: bool = Field(default=False, description="固定规则是否使用人工核准分覆盖参数计算")
    review_comment: Optional[str] = None


class CalculateRequest(BaseModel):
    academic_year: str = svc.DEFAULT_YEAR
    semester: str = svc.DEFAULT_SEMESTER
    class_name: Optional[str] = None
    major: Optional[str] = None
    b_mode: str = "auto"
    rank_scope: str = "major"


class AlertResolveRequest(BaseModel):
    resolved: bool = True


class PublicityStartRequest(BaseModel):
    academic_year: str = svc.DEFAULT_YEAR
    semester: str = svc.DEFAULT_SEMESTER
    class_name: Optional[str] = None
    days: int = Field(default=3, ge=1, le=30)


class PublicityCloseRequest(BaseModel):
    final: bool = False


class AppealCreate(BaseModel):
    academic_year: str = svc.DEFAULT_YEAR
    semester: str = svc.DEFAULT_SEMESTER
    category: Optional[str] = None
    reason: str = Field(..., min_length=5, max_length=2000)
    expected_score: Optional[float] = None


class AppealHandleRequest(BaseModel):
    status: str
    reply: str = Field(..., min_length=2, max_length=2000)
    adjusted_score: Optional[float] = Field(default=None, description="核准的加减分增量")
    recalculate: bool = True


@router.get("/rules")
async def get_rules(current_user: TokenData = Depends(get_current_user)):
    return svc.ok(zc_rules.rules_as_dict())


@router.get("/meta")
async def get_meta(
    academic_year: str = svc.DEFAULT_YEAR,
    current_user: TokenData = Depends(get_current_user),
):
    student_ids = await ComprehensiveScore.filter(academic_year=academic_year).values_list(
        "class_name", "major"
    )
    if current_user.role == UserRole.STUDENT:
        me = await Student.filter(id=current_user.user_id).first()
        classes = [me.class_name] if me else []
        majors = [me.major] if me else []
    else:
        rows = await Student.all().values_list("class_name", "major")
        classes = sorted({r[0] for r in rows if r[0]})
        majors = sorted({r[1] for r in rows if r[1]})
        classes = sorted(set(classes) | {r[0] for r in student_ids if r[0]})
        majors = sorted(set(majors) | {r[1] for r in student_ids if r[1]})
    return svc.ok({"classes": classes, "majors": majors,
                   "default_year": svc.DEFAULT_YEAR, "default_semester": svc.DEFAULT_SEMESTER})


async def _read_upload(file: UploadFile) -> bytes:
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xlsm")):
        svc.fail(422, "仅支持 .xlsx/.xlsm 文件")
    content = await file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        svc.fail(413, "文件超过 15MB 限制")
    if not content:
        svc.fail(422, "上传文件为空")
    if not content.startswith(b"PK"):
        svc.fail(422, "文件内容不是有效的 xlsx/xlsm 工作簿")
    return content


@router.post("/import/grades")
async def import_grades(
    file: UploadFile = File(...),
    academic_year: str = Form(svc.DEFAULT_YEAR),
    semester: str = Form(svc.DEFAULT_SEMESTER),
    create_missing: bool = Form(True),
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    content = await _read_upload(file)
    try:
        batch = await svc.import_grades(
            content, file.filename, academic_year, semester,
            current_user.username, create_missing,
        )
    except ValueError as exc:
        svc.fail(422, str(exc))
    return svc.ok({"batch": await _batch_dict(batch)}, "成绩导入完成")


@router.post("/import/components")
async def import_components(
    file: UploadFile = File(...),
    academic_year: str = Form(svc.DEFAULT_YEAR),
    semester: str = Form(svc.DEFAULT_SEMESTER),
    create_missing: bool = Form(True),
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    content = await _read_upload(file)
    try:
        batch = await svc.import_components(
            content, file.filename, academic_year, semester,
            current_user.username, create_missing,
        )
    except ValueError as exc:
        svc.fail(422, str(exc))
    return svc.ok({"batch": await _batch_dict(batch)}, "综测分项导入完成")


async def _batch_dict(batch) -> Dict[str, Any]:
    return {
        "id": batch.id, "kind": batch.kind, "filename": batch.filename,
        "academic_year": batch.academic_year, "semester": batch.semester,
        "total_rows": batch.total_rows, "success_rows": batch.success_rows,
        "error_rows": batch.error_rows, "status": batch.status,
        "report": batch.report or {}, "operator": batch.operator,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
    }


@router.get("/import/batches")
async def list_import_batches(
    kind: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    return svc.ok(await svc.list_batches(kind, limit))


@router.post("/declarations")
async def create_declaration(
    payload: DeclarationCreate,
    current_user: TokenData = Depends(get_student_user),
):
    if payload.category not in CATEGORIES:
        svc.fail(422, f"类别必须为 {sorted(CATEGORIES)}")
    student = await svc.get_student_or_404(current_user.user_id)
    item_name = (payload.item_name or "").strip()
    if len(item_name) < 2:
        svc.fail(422, "申报项目名称至少 2 个字")
    params = payload.params or {}
    try:
        predicted, group = svc.score_declaration(
            payload.rule_code, payload.category, params, payload.claimed_score
        )
    except (KeyError, ValueError, TypeError) as exc:
        svc.fail(422, f"申报参数无效: {exc}")
    rule = zc_rules.RULE_ITEMS.get(payload.rule_code or "")
    if rule and rule.get("cat") != payload.category:
        svc.fail(422, "规则类别与申报类别不一致")
    if payload.rule_code in ("C1_COMPETITION", "C1_PAPER", "C1_PROJECT") and payload.category != "C1":
        svc.fail(422, "科技竞赛/论文/项目成果必须申报到 C1")
    if payload.rule_code == "APPEAL_ADJUSTMENT":
        svc.fail(422, "该代码仅用于申诉核准调整，不能直接申报")
    if payload.claimed_score is not None and payload.rule_code:
        # 学生填写的是申报值；系统预测值用于审核参考，不覆盖学生主张。
        import math
        claimed = float(payload.claimed_score)
        if not math.isfinite(claimed) or claimed < 0:
            svc.fail(422, "申报分值必须是有限非负数")
    else:
        claimed = predicted
    declaration = await ZcDeclaration.create(
        student_id=student.id, student_name=student.name, class_name=student.class_name,
        academic_year=payload.academic_year, semester=payload.semester,
        category=payload.category, rule_code=payload.rule_code,
        item_name=item_name, params=params,
        claimed_score=claimed, group=group or (rule or {}).get("group"),
        evidence=payload.evidence, status="pending",
    )
    return svc.ok(svc.declaration_to_dict(declaration), "申报已提交，等待审核")


@router.get("/declarations")
async def list_declarations(
    status: Optional[str] = None,
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    student_id: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = Query(500, ge=1, le=5000),
    current_user: TokenData = Depends(get_current_user),
):
    qs = ZcDeclaration.filter(academic_year=academic_year, semester=semester)
    if current_user.role == UserRole.STUDENT:
        qs = qs.filter(student_id=current_user.user_id)
    elif student_id:
        qs = qs.filter(student_id=student_id)
    if status:
        qs = qs.filter(status=status)
    if category:
        qs = qs.filter(category=category)
    rows = await qs.order_by("-created_at").limit(min(max(limit, 1), 5000))
    return svc.ok([svc.declaration_to_dict(d) for d in rows])


@router.delete("/declarations/{declaration_id}")
async def cancel_declaration(
    declaration_id: int,
    current_user: TokenData = Depends(get_student_user),
):
    declaration = await ZcDeclaration.filter(id=declaration_id).first()
    if not declaration:
        svc.fail(404, "申报不存在")
    if declaration.student_id != current_user.user_id:
        svc.fail(403, "不能撤销他人的申报")
    if declaration.status != "pending":
        svc.fail(409, "仅待审核申报可撤销")
    declaration.status = "rejected"
    declaration.review_comment = "学生主动撤销"
    declaration.reviewer = current_user.username
    declaration.reviewed_at = datetime.now().astimezone()
    await declaration.save()
    return svc.ok(svc.declaration_to_dict(declaration), "申报已撤销")


@router.post("/declarations/{declaration_id}/review")
async def review_declaration(
    declaration_id: int,
    payload: ReviewRequest,
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    if payload.status not in ("approved", "rejected"):
        svc.fail(422, "status 必须为 approved 或 rejected")
    declaration = await ZcDeclaration.filter(id=declaration_id).first()
    if not declaration:
        svc.fail(404, "申报不存在")
    if declaration.status != "pending":
        svc.fail(409, "该申报已审核")
    declaration.status = payload.status
    declaration.reviewer = current_user.username
    declaration.review_comment = payload.review_comment
    declaration.reviewed_at = datetime.now().astimezone()
    if payload.status == "approved":
        try:
            rule = zc_rules.RULE_ITEMS.get(declaration.rule_code or "")
            is_c1_rule = declaration.rule_code in ("C1_COMPETITION", "C1_PAPER", "C1_PROJECT")
            is_known_rule = bool(rule) or is_c1_rule
            manual_score = None
            if payload.approved_score is not None:
                manual_score = float(payload.approved_score)
                if not math.isfinite(manual_score) or manual_score < 0 or manual_score > 100:
                    svc.fail(422, "审核分值必须是 0-100 之间的有限数字")
            if not is_known_rule:
                # 自主申报项没有官方规则，必须由审核人明确核定分值
                if manual_score is None:
                    svc.fail(422, "自主申报项必须填写审核分值")
                score = manual_score
                group = declaration.group
            elif rule and "range" in rule and manual_score is not None:
                lo, hi = rule["range"]
                if not lo <= manual_score <= hi:
                    svc.fail(422, f"{rule['name']} 核准分必须在 {lo}-{hi} 之间")
                score = manual_score
                group = declaration.group or rule.get("group")
            elif payload.override_score and manual_score is not None:
                score = manual_score
                group = declaration.group or (rule or {}).get("group")
            else:
                # 固定规则与 C1 竞赛/论文/项目一律服务端按官方计分表计算，
                # 不信任客户端默认传入的 claimed/approved_score；如需人工调整须显式 override_score。
                score, group = svc.score_declaration(
                    declaration.rule_code, declaration.category,
                    declaration.params or {}, None,
                )
                if not is_known_rule:
                    group = declaration.group
        except (KeyError, ValueError, TypeError) as exc:
            svc.fail(422, f"审核计分参数无效: {exc}")
        declaration.approved_score = score
        if group:
            declaration.group = group
    else:
        declaration.approved_score = None
    await declaration.save()
    return svc.ok(svc.declaration_to_dict(declaration), "审核完成")


@router.post("/calculate")
async def calculate_scores(
    payload: CalculateRequest,
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    result = await svc.calculate_scope(
        payload.academic_year, payload.semester, payload.class_name,
        payload.major, payload.b_mode, current_user.username, payload.rank_scope,
    )
    return svc.ok(result, f"计算完成：{result['calculated']} 人参与排名")


@router.get("/results")
async def get_results(
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    class_name: Optional[str] = None,
    major: Optional[str] = None,
    student_id: Optional[str] = None,
    limit: int = Query(500, ge=1, le=10000),
    current_user: TokenData = Depends(get_current_user),
):
    if current_user.role == UserRole.STUDENT:
        student_id = current_user.user_id
    if student_id and current_user.role != UserRole.STUDENT:
        requested = await Student.filter(id=student_id).first()
        if requested and class_name and requested.class_name != class_name:
            svc.fail(400, "学号与班级筛选条件不一致")
    rows = await svc.list_results(academic_year, semester, class_name, major, student_id, limit)
    return svc.ok(rows)


@router.get("/my/overview")
async def my_overview(
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    current_user: TokenData = Depends(get_student_user),
):
    student = await svc.get_student_or_404(current_user.user_id)
    results = await svc.list_results(academic_year, semester, student_id=student.id)
    declarations = await ZcDeclaration.filter(
        student_id=student.id, academic_year=academic_year, semester=semester
    ).order_by("-created_at")
    appeals = await ZcAppeal.filter(
        student_id=student.id, academic_year=academic_year, semester=semester
    ).order_by("-created_at")
    publicity = await svc.current_publicity(academic_year, semester, student.class_name)
    if not publicity:
        publicity = await svc.current_publicity(academic_year, semester, None)
    return svc.ok({
        "student": svc.student_dict(student),
        "result": results[0] if results else None,
        "declarations": [svc.declaration_to_dict(d) for d in declarations],
        "appeals": [svc.appeal_to_dict(a) for a in appeals],
        "publicity": svc._publicity_dict(publicity) if publicity else None,
    })


@router.get("/alerts")
async def get_alerts(
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    resolved: Optional[bool] = None,
    level: Optional[str] = None,
    class_name: Optional[str] = None,
    limit: int = Query(500, ge=1, le=10000),
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    return svc.ok(await svc.list_alerts(
        academic_year, semester, resolved, level, class_name, limit
    ))


@router.post("/alerts/{alert_id}/resolve")
async def resolve_alert(
    alert_id: int,
    payload: AlertResolveRequest,
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    alert = await svc.resolve_alert(alert_id, payload.resolved)
    return svc.ok({"id": alert.id, "resolved": alert.resolved}, "告警状态已更新")


@router.post("/publicity/start")
async def start_publicity(
    payload: PublicityStartRequest,
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    publicity = await svc.start_publicity(
        payload.academic_year, payload.semester, payload.class_name,
        current_user.username, payload.days,
    )
    return svc.ok(svc._publicity_dict(publicity), f"公示已发起，公示 {payload.days} 天")


@router.get("/publicity")
async def list_publicity(
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    class_name: Optional[str] = None,
    current_user: TokenData = Depends(get_current_user),
):
    if current_user.role == UserRole.STUDENT:
        student = await Student.filter(id=current_user.user_id).first()
        own_class = student.class_name if student else class_name
        rows = await svc.list_publicities(academic_year, semester, own_class, include_global=True)
        return svc.ok(rows)
    rows = await svc.list_publicities(academic_year, semester, class_name,
                                      all_classes=current_user.role != UserRole.STUDENT)
    return svc.ok(rows)


@router.get("/publicity/current")
async def get_current_publicity(
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    class_name: Optional[str] = None,
    current_user: TokenData = Depends(get_current_user),
):
    if current_user.role == UserRole.STUDENT:
        student = await Student.filter(id=current_user.user_id).first()
        class_name = student.class_name if student else None
    row = await svc.current_publicity(academic_year, semester, class_name)
    if not row and class_name:
        row = await svc.current_publicity(academic_year, semester, None)
    return svc.ok(svc._publicity_dict(row) if row else None)


@router.get("/publicity/{publicity_id}/snapshot")
async def publicity_snapshot(
    publicity_id: int,
    current_user: TokenData = Depends(get_current_user),
):
    p = await ZcPublicity.filter(id=publicity_id).first()
    if not p:
        svc.fail(404, "公示不存在")
    snapshot = p.snapshot or []
    if current_user.role == UserRole.STUDENT:
        student = await Student.filter(id=current_user.user_id).first()
        if p.class_name and (not student or student.class_name != p.class_name):
            svc.fail(403, "不能查看其他班级的公示快照")
        # 学生视图仅返回公示所需字段与加减分说明，隐藏内部审计字段
        public_fields = (
            "id", "student_id", "student_name", "name", "class_name", "major",
            "a1", "a2", "a3", "a_total", "a_weighted", "b", "b_weighted",
            "c1", "c2", "c3", "c4", "c_total", "c_weighted", "total",
            "ranking", "status", "rank_scope", "updated_at",
        )
        sanitized = []
        for row in snapshot:
            item = {k: v for k, v in row.items() if k in public_fields}
            explanation = ((row.get("details") or {}).get("explanation") or {})
            item["details"] = {"explanation": explanation}
            sanitized.append(item)
        return svc.ok(sanitized)
    return svc.ok(snapshot)


@router.post("/publicity/{publicity_id}/close")
async def close_publicity(
    publicity_id: int,
    payload: PublicityCloseRequest,
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    p = await svc.close_publicity(publicity_id, payload.final)
    return svc.ok(svc._publicity_dict(p), "公示已结束")


@router.post("/appeals")
async def create_appeal(
    payload: AppealCreate,
    current_user: TokenData = Depends(get_student_user),
):
    student = await svc.get_student_or_404(current_user.user_id)
    if payload.category and payload.category not in CATEGORIES and payload.category not in ("A", "C"):
        svc.fail(422, "申诉类别无效")
    appeal = await svc.create_appeal(
        student, payload.academic_year, payload.semester, payload.reason,
        payload.category, payload.expected_score,
    )
    return svc.ok(svc.appeal_to_dict(appeal), "申诉已提交")


@router.get("/appeals")
async def list_appeals(
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    status: Optional[str] = None,
    current_user: TokenData = Depends(get_current_user),
):
    qs = ZcAppeal.filter(academic_year=academic_year, semester=semester)
    if current_user.role == UserRole.STUDENT:
        qs = qs.filter(student_id=current_user.user_id)
    if status:
        qs = qs.filter(status=status)
    rows = await qs.order_by("-created_at").limit(5000)
    return svc.ok([svc.appeal_to_dict(a) for a in rows])


@router.post("/appeals/{appeal_id}/handle")
async def handle_appeal(
    appeal_id: int,
    payload: AppealHandleRequest,
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    result = await svc.handle_appeal(
        appeal_id, payload.status, payload.reply, current_user.username,
        payload.adjusted_score, payload.recalculate,
    )
    return svc.ok(result, "申诉已处理" + ("并完成重算" if result.get("calculation") else ""))


@router.get("/export")
async def export_results(
    academic_year: str = svc.DEFAULT_YEAR,
    semester: str = svc.DEFAULT_SEMESTER,
    class_name: Optional[str] = None,
    major: Optional[str] = None,
    current_user: TokenData = Depends(get_teacher_or_admin),
):
    rows = await svc.list_results(academic_year, semester, class_name, major, limit=None, valid_only=True)
    if not rows:
        svc.fail(404, "没有可导出的综测结果")
    content = svc.build_export(rows, academic_year, semester)
    filename = f"综测结果_{academic_year}_{semester}_{class_name or '全部'}.xlsx"
    from urllib.parse import quote
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/health")
async def zc_health():
    return svc.ok({"module": "zc", "rules": zc_rules.RULE_VERSION})

