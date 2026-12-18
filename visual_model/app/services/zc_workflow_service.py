#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综测主链路数据库服务：导入、申报汇总、计算、告警、公示与导出。"""
from __future__ import annotations

from collections import defaultdict
import math
from datetime import datetime, timedelta
from io import BytesIO
from typing import Any, Dict, Iterable, List, Optional, Tuple

import openpyxl
from fastapi import HTTPException
from tortoise.transactions import in_transaction
from tortoise.expressions import Q

from app.models.tortoise_models import (
    AcademicScore,
    ComprehensiveScore,
    ImportBatch,
    Student,
    ZcAlert,
    ZcAppeal,
    ZcDeclaration,
    ZcPublicity,
)
from app.services import zc_import_service as importer
from app.services import zc_rules


def _now() -> datetime:
    """返回带本地时区的当前时间，与 Tortoise 读出的时间保持可比较。"""
    return datetime.now().astimezone()


DEFAULT_YEAR = "2025-2026"
DEFAULT_SEMESTER = "all"
RESULT_FIELDS = ("a1", "a2", "a3", "b", "c1", "c2", "c3", "c4")


def ok(data: Any = None, message: str = "操作成功") -> Dict[str, Any]:
    return {"success": True, "message": message, "data": data}


def fail(status: int, message: str) -> None:
    raise HTTPException(status_code=status, detail=message)


def semester_filter(queryset, semester: Optional[str]):
    if semester and semester != "all":
        return queryset.filter(semester=semester)
    return queryset


async def get_student_or_404(student_id: str) -> Student:
    student = await Student.filter(id=student_id).first()
    if not student:
        fail(404, f"学生档案不存在: {student_id}")
    return student


def student_dict(student: Optional[Student]) -> Dict[str, Any]:
    if not student:
        return {}
    return {
        "student_id": student.id, "name": student.name,
        "class_name": student.class_name, "major": student.major,
        "college": student.college, "grade": student.grade,
    }


async def upsert_student(record: Dict[str, Any]) -> Tuple[Student, bool]:
    sid = record["student_id"]
    student = await Student.filter(id=sid).first()
    created = False
    values = {
        "name": record.get("name") or sid,
        "class_name": record.get("class_name") or "未分班",
        "major": record.get("major") or "未指定专业",
        "college": record.get("college") or "计算机学院",
        "grade": record.get("grade") or (sid[:4] if sid[:4].isdigit() else "未知"),
    }
    if student is None:
        student = await Student.create(id=sid, **values)
        created = True
    else:
        changed = False
        for key, value in values.items():
            if record.get(key) and getattr(student, key) != value:
                setattr(student, key, value)
                changed = True
        if changed:
            await student.save()
    return student, created


async def save_batch(kind: str, year: str, semester: str, filename: str,
                     operator: str, report: Dict[str, Any], total: int,
                     success: int, errors: List[Dict[str, Any]]) -> ImportBatch:
    return await ImportBatch.create(
        kind=kind, academic_year=year, semester=semester, filename=filename,
        operator=operator, total_rows=total, success_rows=success,
        error_rows=len(errors), report=report,
        status="done" if not errors else "done_with_errors",
    )


async def import_grades(content: bytes, filename: str, year: str, semester: str,
                         operator: str, create_missing: bool = True) -> ImportBatch:
    parsed = importer.parse_grades(content)
    records: List[Dict[str, Any]] = []
    errors = list(parsed["errors"])
    warnings: List[Dict[str, Any]] = []
    unknown: List[Dict[str, Any]] = []

    for record in parsed["records"]:
        exists = await Student.filter(id=record["student_id"]).exists()
        if not exists and not create_missing:
            errors.append({"row": record["row"], "student_id": record["student_id"],
                           "name": record["name"], "message": "学生档案不存在"})
            continue
        if not exists:
            unknown.append(record["student_id"])
            warnings.append({"row": record["row"], "student_id": record["student_id"],
                             "message": "学生档案不存在，已按成绩表建立"})
        records.append(record)

    async with in_transaction():
        for record in records:
            student, _ = await upsert_student(record)
            score = await AcademicScore.filter(
                student_id=student.id, academic_year=year, semester=semester
            ).first()
            values = {
                "student_name": student.name,
                "college": student.college,
                "grade": student.grade,
                "major": student.major,
                "class_name": student.class_name,
                "weighted_average": record["b"],
                "source_file": filename,
                "source_type": "zc_grade_import",
                "remarks": f"来源行 {record['row']}；{record.get('semester_label', '')}".strip(),
            }
            if record.get("credits") is not None:
                values["total_credits"] = record["credits"]
            if score:
                for key, value in values.items():
                    setattr(score, key, value)
                await score.save()
            else:
                values.setdefault("total_credits", 0)
                await AcademicScore.create(
                    student_id=student.id, academic_year=year,
                    semester=semester, **values
                )

    report = {
        "errors": errors, "warnings": warnings, "columns": parsed["columns"],
        "header_row": parsed["header_row"], "created_students": unknown,
        "academic_year": year, "semester": semester,
    }
    return await save_batch("grades", year, semester, filename, operator, report,
                            len(parsed["records"]) + len(parsed["errors"]),
                            len(records), errors)


def _component_values(record: Dict[str, Any]) -> Dict[str, float]:
    v = record["values"]
    values = {key: v.get(key) for key in RESULT_FIELDS}
    if v.get("second_classroom") is not None:
        values["second_classroom"] = v.get("second_classroom")
    return values


async def import_components(content: bytes, filename: str, year: str, semester: str,
                            operator: str, create_missing: bool = True) -> ImportBatch:
    parsed = importer.parse_components(content)
    records: List[Dict[str, Any]] = []
    errors = list(parsed["errors"])
    warnings: List[Dict[str, Any]] = []
    for record in parsed["records"]:
        exists = await Student.filter(id=record["student_id"]).exists()
        if not exists and not create_missing:
            errors.append({"row": record["row"], "student_id": record["student_id"],
                           "name": record["name"], "message": "学生档案不存在"})
            continue
        if not exists:
            warnings.append({"row": record["row"], "student_id": record["student_id"],
                             "message": "学生档案不存在，将按综测表建立"})
        records.append(record)

    async with in_transaction():
        for record in records:
            sid = record["student_id"]
            student, _ = await upsert_student({
                "student_id": sid, "name": record["name"],
                "class_name": record["class_name"], "major": record["major"],
                "college": "计算机学院", "grade": sid[:4] if sid[:4].isdigit() else "",
            })
            values = record["values"]
            computed = importer.component_computed(values)
            row = await ComprehensiveScore.filter(
                student_id=sid, academic_year=year, semester=semester
            ).first()
            details = {
                "raw": record["raw"], "explanation": record.get("explanation", {}),
                "import_row": record["row"], "import_filename": filename,
                "base": _component_values(record), "b_source": "component_import",
            }
            fields = {
                "student_name": student.name, "class_name": student.class_name,
                "major": student.major,
                "a_total_score": computed["a_total"], "a1_score": computed["a1"],
                "a2_score": computed["a2"], "a3_score": computed["a3"],
                "a_weighted_score": computed["a_weighted"],
                "b_raw_score": computed["b"], "b_weighted_score": computed["b_weighted"],
                "c_total_score": computed["c_total"], "c1_score": computed["c1"],
                "c2_score": computed["c2"], "c3_score": computed["c3"],
                "c4_score": computed["c4"], "c_weighted_score": computed["c_weighted"],
                "total_score": computed["total"], "source_file": filename,
                "source_type": "zc_component_import", "details": details,
                "status": "imported", "ranking": None,
            }
            if row:
                for key, value in fields.items():
                    setattr(row, key, value)
                await row.save()
            else:
                await ComprehensiveScore.create(
                    student_id=sid, academic_year=year, semester=semester, **fields
                )
    report = {
        "errors": errors, "warnings": warnings, "columns": parsed["columns"],
        "header_row": parsed["header_row"], "academic_year": year, "semester": semester,
    }
    return await save_batch("components", year, semester, filename, operator, report,
                            len(parsed["records"]) + len(parsed["errors"]),
                            len(records), errors)


async def list_batches(kind: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
    qs = ImportBatch.all().order_by("-created_at").limit(min(max(limit, 1), 200))
    if kind:
        qs = qs.filter(kind=kind)
    rows = await qs
    return [{
        "id": b.id, "kind": b.kind, "academic_year": b.academic_year,
        "semester": b.semester, "filename": b.filename, "operator": b.operator,
        "total_rows": b.total_rows, "success_rows": b.success_rows,
        "error_rows": b.error_rows, "status": b.status, "report": b.report,
        "created_at": b.created_at.isoformat() if b.created_at else None,
    } for b in rows]


def score_declaration(rule_code: Optional[str], category: str,
                      params: Dict[str, Any], claimed: Optional[float] = None) -> Tuple[float, Optional[str]]:
    """返回 (approved_score, group)。C1 支持竞赛/论文/项目专用参数。"""
    params = params or {}
    if rule_code in zc_rules.RULE_ITEMS:
        rule = zc_rules.RULE_ITEMS[rule_code]
        score = zc_rules.score_rule_item(
            rule_code, value=params.get("value"), count=params.get("count"),
            award=params.get("award"), rank=params.get("rank"),
        )
        return score, rule.get("group")
    if rule_code == "C1_COMPETITION":
        score = zc_rules.c1_competition_score(
            params["category"], params["level"], params["award"], params.get("order")
        )
        return score, None
    if rule_code == "C1_PAPER":
        return zc_rules.c1_paper_score(params["kind"], params.get("order")), None
    if rule_code == "C1_PROJECT":
        return zc_rules.c1_project_score(params["level"], params.get("order")), None
    if rule_code:
        raise ValueError(f"未知或不可申报的细则代码: {rule_code}")
    if claimed is not None:
        value = float(claimed)
        if not math.isfinite(value) or value < 0:
            fail(422, "自主申报分值必须是有限非负数")
        return round(value, 4), params.get("group")
    fail(422, "无法根据细则计算分值，请选择有效规则或填写审核分值")
    raise AssertionError("unreachable")


def declaration_to_dict(d: ZcDeclaration) -> Dict[str, Any]:
    return {
        "id": d.id, "student_id": d.student_id, "student_name": d.student_name,
        "class_name": d.class_name, "academic_year": d.academic_year,
        "semester": d.semester, "category": d.category, "rule_code": d.rule_code,
        "item_name": d.item_name, "params": d.params or {},
        "claimed_score": d.claimed_score, "approved_score": d.approved_score,
        "group": d.group, "evidence": d.evidence, "status": d.status,
        "reviewer": d.reviewer, "review_comment": d.review_comment,
        "reviewed_at": d.reviewed_at.isoformat() if d.reviewed_at else None,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


def _appeal_target(category: str) -> Optional[Tuple[str, str]]:
    """返回申诉调整落点：('component', 'a2') 或 ('total', 'a')。"""
    cat = (category or "").strip().upper()
    if cat in ("A1", "A2", "A3", "C1", "C2", "C3", "C4"):
        return "component", cat.lower()
    if cat in ("A", "C"):
        return "total", cat.lower()
    return None


async def _academic_b(student_id: str, year: str, semester: str) -> Tuple[Optional[float], Optional[float]]:
    qs = AcademicScore.filter(student_id=student_id, academic_year=year)
    if semester and semester != "all":
        qs = qs.filter(semester=semester)
    scores = await qs.order_by("semester")
    if semester == "all":
        # 年度汇总(all)已包含各学期，优先使用，避免重复加权。
        annual = next((s for s in scores if s.semester == "all" and s.weighted_average is not None), None)
        if annual:
            return float(annual.weighted_average), annual.total_credits or annual.earned_credits
        scores = [s for s in scores if s.semester != "all"]
    items = [{"b": s.weighted_average, "credits": s.total_credits or s.earned_credits}
             for s in scores if s.weighted_average is not None]
    if not items:
        return None, None
    return importer.merge_weighted_average(items)


async def calculate_scope(year: str = DEFAULT_YEAR, semester: str = DEFAULT_SEMESTER,
                          class_name: Optional[str] = None, major: Optional[str] = None,
                          b_mode: str = "auto", operator: str = "system",
                          rank_scope: str = "major") -> Dict[str, Any]:
    """计算指定范围。b_mode: auto / academic / published；rank_scope: major/class。"""
    if b_mode not in ("auto", "academic", "published"):
        fail(422, "b_mode 必须为 auto、academic 或 published")
    if rank_scope not in ("major", "class"):
        fail(422, "rank_scope 必须为 major 或 class")

    student_qs = Student.all()
    if class_name:
        student_qs = student_qs.filter(class_name=class_name)
    if major:
        student_qs = student_qs.filter(major=major)
    students = await student_qs.order_by("class_name", "id")
    if not class_name and not major:
        # 全量计算只纳入本学年有成绩或综测记录的学生，避免给无关档案制造缺 B 告警。
        comp_ids = await ComprehensiveScore.filter(
            academic_year=year, semester=semester
        ).values_list("student_id", flat=True)
        score_ids = await AcademicScore.filter(academic_year=year).values_list("student_id", flat=True)
        relevant = set(comp_ids) | set(score_ids)
        students = [s for s in students if s.id in relevant]

    declarations = await ZcDeclaration.filter(
        academic_year=year, semester=semester, status="approved"
    )
    by_student: Dict[str, List[ZcDeclaration]] = defaultdict(list)
    for d in declarations:
        by_student[d.student_id].append(d)

    rows: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    alert_count = 0
    for student in students:
        comp = await ComprehensiveScore.filter(
            student_id=student.id, academic_year=year, semester=semester
        ).first()
        details = dict(comp.details or {}) if comp and comp.details else {}
        base = details.get("base") if isinstance(details.get("base"), dict) else {}
        if not base and comp and comp.source_type == "zc_component_import":
            base = {
                "a1": comp.a1_score, "a2": comp.a2_score, "a3": comp.a3_score,
                "c1": comp.c1_score, "c2": comp.c2_score,
                "c3": comp.c3_score, "c4": comp.c4_score,
                "b": comp.b_raw_score,
            }

        academic_b, used_credits = await _academic_b(student.id, year, semester)
        published_b = base.get("b")
        if b_mode == "academic":
            b = academic_b
        elif b_mode == "published":
            b = published_b
        else:
            b = academic_b if academic_b is not None else published_b

        if b is None:
            skipped.append({"student_id": student.id, "name": student.name,
                             "message": "缺少学习成绩 B，未参与计算与排名"})
            if comp:
                comp.status = "needs_b"
                comp.ranking = None
                comp.b_raw_score = 0
                comp.b_weighted_score = 0
                comp.total_score = 0
                comp.a_weighted_score = 0
                comp.c_weighted_score = 0
                await comp.save()
            await Student.filter(id=student.id).update(total_score=0)
            await _replace_alerts(student, year, semester, [{
                "level": "error", "code": "B_MISSING",
                "message": "缺少学分加权平均分/公示学习成绩，未参与排名",
            }])
            alert_count += 1
            continue

        declared: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        incremental: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        declaration_ids = []
        seen_project_keys = set()
        for d in by_student.get(student.id, []):
            rule = zc_rules.RULE_ITEMS.get(d.rule_code or "", {})
            score = d.approved_score if d.approved_score is not None else d.claimed_score
            if score is None or not math.isfinite(float(score)) or float(score) < 0:
                fail(422, f"申报 {d.id} 的核准分必须是有限非负数")
            if d.rule_code == "APPEAL_ADJUSTMENT":
                continue
            if d.category not in zc_rules.CATEGORIES:
                fail(422, f"申报 {d.id} 的类别 {d.category} 无效")
            dedup = (d.params or {}).get("dedup_key")
            if dedup:
                # 仅在显式提供 dedup_key 时去重；相同规则代码的多次活动/竞赛是不同记录。
                project_key = f"{d.category}|{d.rule_code or d.item_name}|{dedup}"
                if project_key in seen_project_keys:
                    continue
                seen_project_keys.add(project_key)
            item = {
                "rule_code": d.rule_code,
                "score": float(score),
                "group": d.group or rule.get("group"),
                "sub_cap": rule.get("sub_cap"),
                "accumulate": False,
            }
            target = incremental if (d.params or {}).get("incremental") else declared
            target[d.category].append(item)
            declaration_ids.append(d.id)

        values: Dict[str, float] = {}
        component_deltas: Dict[str, float] = defaultdict(float)
        total_deltas: Dict[str, float] = defaultdict(float)
        for d in by_student.get(student.id, []):
            if d.rule_code != "APPEAL_ADJUSTMENT":
                continue
            target = _appeal_target(d.category)
            if target is None:
                fail(422, f"申诉调整 {d.id} 的类别 {d.category} 无法映射")
            kind, key = target
            if kind == "component":
                component_deltas[key] += float(d.approved_score or 0)
            else:
                total_deltas[key] += float(d.approved_score or 0)

        # 导入基线标记需跨重算持久化，否则首次计算后 source_type 变为 zc_calculated，
        # 第二次计算会把已审核申报再次叠加到导入分上导致重复计分。
        base_source = details.get("base_source")
        imported_flag = bool(
            (comp and comp.source_type == "zc_component_import")
            or base_source == "component_import"
        )
        persisted_imported = details.get("imported_categories")
        imported_categories = set()
        if imported_flag:
            if isinstance(persisted_imported, list) and persisted_imported:
                imported_categories = {c for c in persisted_imported if c in RESULT_FIELDS}
            else:
                imported_categories = {c for c in RESULT_FIELDS if base.get(c) is not None}
        for cat in ("a1", "a2", "a3", "c1", "c2", "c3", "c4"):
            if cat in imported_categories:
                # 导入总分已包含公示前材料；普通申报不重复累加，只有明确标记 incremental 的新增项才追加。
                extra = zc_rules.aggregate_category(incremental.get(cat.upper(), []))
                if declared.get(cat.upper()):
                    warnings = details.get("warnings")
                    if not isinstance(warnings, list):
                        warnings = []
                    warning_text = f"{cat.upper()} 已有导入总分，未标记“导入后新增”的申报未重复累加。"
                    if warning_text not in warnings:
                        warnings.append(warning_text)
                    details["warnings"] = warnings
            else:
                extra = zc_rules.aggregate_category(declared.get(cat.upper(), []) + incremental.get(cat.upper(), []))
            if cat == "a1" and base.get(cat) is None and not imported_flag:
                second_classroom = base.get("second_classroom")
                imported = (
                    zc_rules.second_classroom_base(second_classroom)
                    if second_classroom is not None else zc_rules.A1_BASE
                )
            else:
                imported = float(base.get(cat) or 0)
            values[cat] = round(imported + extra + component_deltas.get(cat, 0), 6)
        values["b"] = float(b)
        computed = zc_rules.compute_student(
            values["a1"], values["a2"], values["a3"], values["b"],
            values["c1"], values["c2"], values["c3"], values["c4"],
        )
        # A/C 合计类申诉直接调整合计（不虚构到某个分项），仍受 A 下限/上限和 C 上限约束。
        if total_deltas.get("a"):
            computed["a_total"] = min(
                100.0, max(0.0, round(computed["a_total"] + total_deltas["a"], 6))
            )
            computed["a_weighted"] = round(computed["a_total"] * zc_rules.WEIGHTS["A"], 10)
        if total_deltas.get("c"):
            computed["c_total"] = max(0.0, min(
                sum(computed[k] for k in ("c1", "c2", "c3", "c4")) + total_deltas["c"],
                sum(zc_rules.CAPS[k] for k in ("C1", "C2", "C3", "C4")),
            ))
            computed["c_weighted"] = round(computed["c_total"] * zc_rules.WEIGHTS["C"], 10)
        computed["total"] = round(
            computed["a_weighted"] + computed["b_weighted"] + computed["c_weighted"], 10
        )

        raw = dict(details.get("raw") or {})
        # 导入器保存的是 *_raw 列名；校验器使用计算字段名。
        for raw_key, check_key in (
            ("a_total_raw", "a_total"), ("a_weighted_raw", "a_weighted"),
            ("b_weighted_raw", "b_weighted"), ("c_total_raw", "c_total"),
            ("c_weighted_raw", "c_weighted"), ("total_raw", "total"),
        ):
            if raw.get(raw_key) is not None:
                raw[check_key] = raw[raw_key]
        raw.update({k: base.get(k) for k in RESULT_FIELDS if base.get(k) is not None})
        raw["b"] = published_b if published_b is not None else b
        alerts = zc_rules.validate_result(raw, computed)
        if component_deltas or total_deltas:
            # 申诉核准调整后，人工原值与调整后的系统值必然不同，不应持续误报 MISMATCH
            alerts = [a for a in alerts if a.get("code") != "MISMATCH"]
        if academic_b is not None and published_b is not None and abs(academic_b - published_b) > 0.01:
            alerts.append({
                "level": "warning", "code": "B_SOURCE_DIFF",
                "message": f"学业成绩 {academic_b} 与公示学习成绩 {published_b} 相差 "
                           f"{abs(academic_b - published_b):.2f}；本次使用 "
                           f"{'学业成绩' if b == academic_b else '公示原值'}",
            })
        if academic_b is None and published_b is not None and b_mode == "auto":
            alerts.append({"level": "info", "code": "B_FALLBACK",
                           "message": "未找到学年学业成绩，本次使用综测表中的学习成绩"})

        await _replace_alerts(student, year, semester, alerts)
        alert_count += len(alerts)

        calc_detail = {
            "b_mode": b_mode, "b_source": "academic" if b == academic_b and academic_b is not None else "published",
            "academic_b": academic_b, "published_b": published_b,
            "used_credits": used_credits, "declaration_ids": declaration_ids,
            "calculated_at": datetime.now().isoformat(timespec="seconds"),
            "operator": operator, "rank_scope": rank_scope,
        }
        details["base"] = {k: base.get(k) for k in RESULT_FIELDS}
        if base.get("second_classroom") is not None:
            details["base"]["second_classroom"] = base.get("second_classroom")
        details["base_source"] = "component_import" if imported_flag else "default"
        details["imported_categories"] = sorted(imported_categories)
        details["calculation"] = calc_detail
        fields = {
            "student_name": student.name, "class_name": student.class_name, "major": student.major,
            "a_total_score": computed["a_total"], "a1_score": computed["a1"],
            "a2_score": computed["a2"], "a3_score": computed["a3"],
            "a_weighted_score": computed["a_weighted"], "b_raw_score": computed["b"],
            "b_weighted_score": computed["b_weighted"], "c_total_score": computed["c_total"],
            "c1_score": computed["c1"], "c2_score": computed["c2"],
            "c3_score": computed["c3"], "c4_score": computed["c4"],
            "c_weighted_score": computed["c_weighted"], "total_score": computed["total"],
            "source_type": "zc_calculated", "details": details,
            "status": "calculated", "ranking": None,
        }
        if comp is None:
            comp = await ComprehensiveScore.create(
                student_id=student.id, academic_year=year, semester=semester, **fields
            )
        else:
            for key, value in fields.items():
                setattr(comp, key, value)
            await comp.save()
        rows.append({
            "id": comp.id, "student_id": student.id, "name": student.name,
            "class_name": student.class_name, "major": student.major,
            **computed, "ranking": None, "details": details,
        })

    # 排名范围：专业总排名（与公示表一致）或行政班级排名。
    # 单班重算时也加载同专业其他已计算结果，避免覆盖原专业排名。
    rank_candidates = list(rows)
    if rank_scope == "major" and (class_name or major):
        target_majors = {r["major"] for r in rows if r["major"]}
        qs = ComprehensiveScore.filter(academic_year=year, semester=semester)
        if target_majors:
            qs = qs.filter(major__in=list(target_majors))
        qs = qs.exclude(status="needs_b")
        existing = await qs
        known = {r["student_id"] for r in rows}
        for comp in existing:
            if comp.student_id in known or comp.ranking is None:
                continue
            rank_candidates.append({
                "id": comp.id, "student_id": comp.student_id, "name": comp.student_name,
                "class_name": comp.class_name, "major": comp.major,
                "total": comp.total_score, "b": comp.b_raw_score, "ranking": None,
            })

    def rank_key(row):
        return (row.get("major") or "未分专业") if rank_scope == "major" else (row.get("class_name") or "未分班")

    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rank_candidates:
        grouped[rank_key(row)].append(row)
    ranked: List[Dict[str, Any]] = []
    for group_rows in grouped.values():
        ranked.extend(zc_rules.rank_students(group_rows))
    for row in ranked:
        await ComprehensiveScore.filter(id=row["id"]).update(ranking=row["ranking"])
        if row["student_id"] in {r["student_id"] for r in rows}:
            await Student.filter(id=row["student_id"]).update(total_score=row["total"])

    return {
        "academic_year": year, "semester": semester, "b_mode": b_mode,
        "rank_scope": rank_scope, "total_students": len(students), "calculated": len(rows),
        "skipped": skipped, "alerts_generated": alert_count,
        "class_count": len({r["class_name"] for r in rows}),
        "ranked_count": len(ranked), "rows": rows,
    }


async def _replace_alerts(student: Student, year: str, semester: str,
                          alerts: List[Dict[str, str]]) -> None:
    """按 code 更新本轮告警；已消失的旧告警标记解决，保留审计记录。"""
    existing = await ZcAlert.filter(
        student_id=student.id, academic_year=year, semester=semester
    )
    by_key = {(a.code, a.field_key or a.code): a for a in existing}
    active_keys = set()
    for alert in alerts:
        field_key = alert.get("field_key") or alert["code"]
        identity = (alert["code"], field_key)
        active_keys.add(identity)
        row = by_key.get(identity)
        if row:
            row.level = alert["level"]
            row.message = alert["message"]
            row.resolved = False
            await row.save()
        else:
            await ZcAlert.create(
                student_id=student.id, student_name=student.name,
                academic_year=year, semester=semester, level=alert["level"],
                code=alert["code"], field_key=field_key, message=alert["message"],
            )
    for row in existing:
        identity = (row.code, row.field_key or row.code)
        if identity not in active_keys and not row.resolved:
            row.resolved = True
            await row.save()


async def list_results(year: str, semester: str, class_name: Optional[str] = None,
                       major: Optional[str] = None, student_id: Optional[str] = None,
                       limit: Optional[int] = 500, valid_only: bool = False) -> List[Dict[str, Any]]:
    qs = ComprehensiveScore.filter(academic_year=year, semester=semester).exclude(status="needs_b")
    if valid_only:
        qs = qs.filter(ranking__not_isnull=True)
    if class_name:
        qs = qs.filter(class_name=class_name)
    if major:
        qs = qs.filter(major=major)
    if student_id:
        qs = qs.filter(student_id=student_id)
    ordered = qs.order_by("class_name", "ranking", "-total_score")
    if limit is not None:
        ordered = ordered.limit(min(max(int(limit), 1), 20000))
    rows = await ordered
    declarations = await ZcDeclaration.filter(
        academic_year=year, semester=semester, status="approved"
    ).order_by("id")
    declaration_map: Dict[str, List[ZcDeclaration]] = defaultdict(list)
    for d in declarations:
        declaration_map[d.student_id].append(d)
    result = []
    for r in rows:
        details = dict(r.details or {})
        explanation = dict(details.get("explanation") or {})
        generated: Dict[str, List[str]] = defaultdict(list)
        for d in declaration_map.get(r.student_id, []):
            target = _appeal_target(d.category) if d.rule_code == "APPEAL_ADJUSTMENT" else None
            if target and target[0] == "total":
                cat = "c4" if target[1] == "c" else "a2"
            else:
                cat = (d.category or "").lower()
            if cat not in ("a1", "a2", "a3", "c1", "c2", "c3", "c4"):
                continue
            score = d.approved_score if d.approved_score is not None else d.claimed_score
            generated[cat].append(f"{d.item_name}{score:+g}")
        for cat, parts in generated.items():
            old = explanation.get(cat, "")
            explanation[cat] = "；".join([p for p in [old, "，".join(parts)] if p])
        if explanation:
            details["explanation"] = explanation
        result.append({
            "id": r.id, "student_id": r.student_id, "student_name": r.student_name,
            "class_name": r.class_name, "major": r.major,
            "a1": r.a1_score, "a2": r.a2_score, "a3": r.a3_score,
            "a_total": r.a_total_score, "a_weighted": r.a_weighted_score,
            "b": r.b_raw_score, "b_weighted": r.b_weighted_score,
            "c1": r.c1_score, "c2": r.c2_score, "c3": r.c3_score, "c4": r.c4_score,
            "c_total": r.c_total_score, "c_weighted": r.c_weighted_score,
            "total": r.total_score, "ranking": r.ranking, "status": r.status,
            "rank_scope": (details.get("calculation") or {}).get("rank_scope"),
            "details": details, "source_file": r.source_file,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        })
    return result


async def list_alerts(year: str, semester: str, resolved: Optional[bool] = None,
                      level: Optional[str] = None, class_name: Optional[str] = None,
                      limit: int = 500) -> List[Dict[str, Any]]:
    qs = ZcAlert.filter(academic_year=year, semester=semester)
    if resolved is not None:
        qs = qs.filter(resolved=resolved)
    if level:
        qs = qs.filter(level=level)
    if class_name:
        student_ids = await Student.filter(class_name=class_name).values_list("id", flat=True)
        qs = qs.filter(student_id__in=list(student_ids))
    rows = await qs.order_by("-created_at").limit(min(max(limit, 1), 2000))
    return [{
        "id": a.id, "student_id": a.student_id, "student_name": a.student_name,
        "academic_year": a.academic_year, "semester": a.semester,
        "level": a.level, "code": a.code, "field_key": a.field_key, "message": a.message,
        "resolved": a.resolved, "created_at": a.created_at.isoformat() if a.created_at else None,
    } for a in rows]


async def resolve_alert(alert_id: int, resolved: bool = True) -> ZcAlert:
    alert = await ZcAlert.filter(id=alert_id).first()
    if not alert:
        fail(404, "告警不存在")
    alert.resolved = resolved
    await alert.save()
    return alert


def _publicity_dict(p: ZcPublicity) -> Dict[str, Any]:
    return {
        "id": p.id, "academic_year": p.academic_year, "semester": p.semester,
        "class_name": p.class_name, "round": p.round,
        "start_at": p.start_at.isoformat() if p.start_at else None,
        "end_at": p.end_at.isoformat() if p.end_at else None,
        "status": p.status, "operator": p.operator,
        "snapshot_count": len(p.snapshot or []),
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


async def start_publicity(year: str, semester: str, class_name: Optional[str],
                          operator: str, days: int = zc_rules.PUBLICITY_DAYS) -> ZcPublicity:
    scope = {"academic_year": year, "semester": semester, "class_name": class_name or None}
    qs = ZcPublicity.filter(academic_year=year, semester=semester)
    qs = qs.filter(class_name=class_name) if class_name else qs.filter(class_name__isnull=True)
    last = await qs.order_by("-round").first()
    round_no = (last.round + 1) if last else 1
    results = await list_results(year, semester, class_name=class_name, limit=None, valid_only=True)
    if not results:
        fail(409, "当前范围还没有可公示的有效计算结果，请先计算并处理缺少 B 的学生")
    await qs.filter(status="active").update(status="closed")
    now = _now()
    return await ZcPublicity.create(
        **scope, round=round_no, start_at=now,
        end_at=now + timedelta(days=max(1, days)), status="active",
        operator=operator, snapshot=results,
    )


async def current_publicity(year: str, semester: str, class_name: Optional[str] = None) -> Optional[ZcPublicity]:
    qs = ZcPublicity.filter(academic_year=year, semester=semester)
    qs = qs.filter(class_name=class_name) if class_name else qs.filter(class_name__isnull=True)
    row = await qs.order_by("-round").first()
    if row and row.status == "active" and row.end_at and row.end_at <= _now():
        row.status = "closed"
        await row.save()
    return row


async def list_publicities(year: str, semester: str, class_name: Optional[str] = None,
                           include_global: bool = False, all_classes: bool = False) -> List[Dict[str, Any]]:
    qs = ZcPublicity.filter(academic_year=year, semester=semester)
    if class_name:
        if include_global:
            qs = qs.filter(Q(class_name=class_name) | Q(class_name__isnull=True))
        else:
            qs = qs.filter(class_name=class_name)
    elif not all_classes:
        qs = qs.filter(class_name__isnull=True)
    rows = await qs.order_by("-created_at").limit(100)
    # 读取列表时顺手关闭已到期公示。
    for p in rows:
        if p.status == "active" and p.end_at and p.end_at <= _now():
            p.status = "closed"
            await p.save()
    return [_publicity_dict(p) for p in rows]


async def close_publicity(publicity_id: int, final: bool = False) -> ZcPublicity:
    p = await ZcPublicity.filter(id=publicity_id).first()
    if not p:
        fail(404, "公示不存在")
    p.status = "final" if final else "closed"
    await p.save()
    return p


async def create_appeal(student: Student, year: str, semester: str,
                        reason: str, category: Optional[str], expected_score: Optional[float]) -> ZcAppeal:
    if not reason or len(reason.strip()) < 5:
        fail(422, "申诉理由至少 5 个字")
    if expected_score is not None:
        try:
            expected_value = float(expected_score)
        except (TypeError, ValueError):
            fail(422, "期望分值必须是数字")
        if not math.isfinite(expected_value) or expected_value < 0:
            fail(422, "期望分值必须是有限非负数")
    p = await current_publicity(year, semester, student.class_name)
    if not p or p.status != "active":
        global_p = await current_publicity(year, semester, None)
        if global_p and global_p.status == "active":
            p = global_p
    if not p or p.status != "active":
        fail(409, "当前没有进行中的公示，不能申诉")
    if p.end_at <= _now():
        fail(409, "公示期已结束")
    duplicate = await ZcAppeal.filter(publicity_id=p.id, student_id=student.id).exists()
    if duplicate:
        fail(409, "本轮公示已提交过申诉，请勿重复提交")
    return await ZcAppeal.create(
        publicity_id=p.id, student_id=student.id, student_name=student.name,
        academic_year=year, semester=semester, category=category,
        reason=reason.strip(), expected_score=expected_score, status="pending",
    )


def appeal_to_dict(a: ZcAppeal) -> Dict[str, Any]:
    return {
        "id": a.id, "publicity_id": a.publicity_id, "student_id": a.student_id,
        "student_name": a.student_name, "academic_year": a.academic_year,
        "semester": a.semester, "category": a.category, "reason": a.reason,
        "expected_score": a.expected_score, "status": a.status,
        "handler": a.handler, "reply": a.reply, "adjusted_score": a.adjusted_score,
        "handled_at": a.handled_at.isoformat() if a.handled_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


async def handle_appeal(appeal_id: int, status: str, reply: str, handler: str,
                        adjusted_score: Optional[float] = None,
                        recalculate: bool = True) -> Dict[str, Any]:
    if status not in ("accepted", "rejected"):
        fail(422, "处理状态必须为 accepted 或 rejected")
    validated_adjusted: Optional[float] = None
    if status == "accepted" and adjusted_score is not None:
        try:
            validated_adjusted = float(adjusted_score)
        except (TypeError, ValueError):
            fail(422, "调整分值必须是数字")
        if not math.isfinite(validated_adjusted) or abs(validated_adjusted) > 100:
            fail(422, "调整分值必须是 -100 至 100 之间的有限数字")

    async with in_transaction():
        appeal = await ZcAppeal.filter(id=appeal_id).first()
        if not appeal:
            fail(404, "申诉不存在")
        if appeal.status != "pending":
            fail(409, "该申诉已处理")
        student = await Student.filter(id=appeal.student_id).first()

        if status == "accepted" and validated_adjusted is not None and abs(validated_adjusted) > 1e-9:
            if _appeal_target(appeal.category or "") is None:
                fail(422, "该申诉未填写有效类别，无法应用分数调整")
            await ZcDeclaration.create(
                student_id=appeal.student_id, student_name=appeal.student_name,
                class_name=student.class_name if student else None,
                academic_year=appeal.academic_year, semester=appeal.semester,
                category=appeal.category, rule_code="APPEAL_ADJUSTMENT",
                item_name=f"申诉核准调整：{appeal.category}",
                params={"delta": validated_adjusted, "appeal_id": appeal.id},
                claimed_score=validated_adjusted, approved_score=validated_adjusted,
                status="approved", reviewer=handler, review_comment=reply,
                reviewed_at=_now(),
            )

        appeal.status = status
        appeal.handler = handler
        appeal.reply = reply
        appeal.adjusted_score = validated_adjusted if status == "accepted" else None
        appeal.handled_at = _now()
        await appeal.save()

        calc = None
        if recalculate:
            # 沿用该生已有结果的 B 来源与排名范围，避免申诉重算改变用户原设置。
            previous = await ComprehensiveScore.filter(
                student_id=appeal.student_id, academic_year=appeal.academic_year,
                semester=appeal.semester,
            ).first()
            previous_calc = ((previous.details or {}).get("calculation") or {}) if previous else {}
            # 仅重算该生所在班级，避免无调整/驳回时触发全量重算
            calc = await calculate_scope(
                appeal.academic_year, appeal.semester,
                class_name=student.class_name if student else None,
                b_mode=previous_calc.get("b_mode", "auto"),
                rank_scope=previous_calc.get("rank_scope", "major"), operator=handler,
            )
    return {"appeal": appeal_to_dict(appeal), "calculation": calc}


def build_export(results: List[Dict[str, Any]], year: str, semester: str) -> bytes:
    rank_scope = results[0].get("rank_scope") or "major"
    rank_label = "专业总排名" if rank_scope == "major" else "班级总排名"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "综合测评计算表"
    headers = [
        rank_label, "专业", "班级", "姓名", "学号", "A1—基础分", "A2—附加分",
        "A3—扣罚分", "思想道德素质(A)总分", "思想道德素质(A)总分20%", "学习成绩",
        "学习成绩70%", "C1—科技类竞赛项目", "C2—体育竞技项目", "C3—文化类竞赛项目",
        "C4—创新创业实践项目", "素质拓展（C）总分", "素质拓展（C）总分10%",
        "综合测评总成绩", "学习成绩%", "学生签字",
    ]
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    ws.cell(1, 1, f"计算机学院 {year} 学年综合测评计算表（{semester}，{rank_label}）")
    ws.append([])
    ws.append(headers)
    for r in results:
        ws.append([
            r["ranking"], r["major"], r["class_name"], r["student_name"], r["student_id"],
            r["a1"], r["a2"], r["a3"], r["a_total"], r["a_weighted"], r["b"],
            r["b_weighted"], r["c1"], r["c2"], r["c3"], r["c4"], r["c_total"],
            r["c_weighted"], r["total"], round(float(r["b"] or 0), 2), None,
        ])
    ws.freeze_panes = "A4"
    widths = [8, 14, 11, 12, 17, 11, 11, 11, 15, 16, 11, 12, 16, 15, 16, 17, 15, 16, 15, 14, 12]
    for idx, width in enumerate(widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = width

    ex = wb.create_sheet("加减分说明")
    ex_headers = [rank_label, "专业", "班级", "姓名", "A1—基础分", "A2—附加分", "A3—扣罚分",
                  "C1—科技类竞赛项目", "C2—体育竞技项目", "C3—文化类竞赛项目", "C4—创新创业实践项目"]
    ex.append([f"{year} 学年加减分说明"])
    ex.append([])
    ex.append(ex_headers)
    for r in results:
        explanation = (r.get("details") or {}).get("explanation") or {}
        ex.append([
            r["ranking"], r["major"], r["class_name"], r["student_name"],
            explanation.get("a1", ""), explanation.get("a2", ""), explanation.get("a3", ""),
            explanation.get("c1", ""), explanation.get("c2", ""),
            explanation.get("c3", ""), explanation.get("c4", ""),
        ])
    ex.freeze_panes = "A4"
    for idx, width in enumerate([8, 14, 11, 12, 24, 36, 24, 60, 50, 60, 40], 1):
        ex.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = width
    out = BytesIO()
    wb.save(out)
    wb.close()
    return out.getvalue()

