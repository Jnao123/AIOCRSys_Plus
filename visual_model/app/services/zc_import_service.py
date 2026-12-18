#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综测 Excel 解析与导入服务。

只负责读取/校验/规范化，不处理 FastAPI 上传，便于 pytest 直接测试。
"""
from __future__ import annotations

import math
import re
from io import BytesIO
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

from app.services import zc_rules

SID_RE = re.compile(r"^[A-Za-z0-9]{6,30}$")


class ZcImportError(ValueError):
    """文件结构或内容不适合导入。"""


def _text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _norm(v: Any) -> str:
    s = _text(v).lower()
    return re.sub(r"[\s\-—–_（）()\[\]【】:：.。%％]+", "", s)


def _num(v: Any) -> Optional[float]:
    if v is None or _text(v) == "":
        return None
    if isinstance(v, str):
        v = v.strip().replace("%", "")
        if not v:
            return None
    try:
        number = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"不是数字: {v}")
    if not math.isfinite(number):
        raise ValueError(f"不是有限数字: {v}")
    return number


def _sheet(wb) -> Any:
    # 综合测评工作簿优先使用计算表；成绩表使用第一个有效 sheet。
    for name in ("综合测评计算表", "成绩单", "学生成绩表", "sheet1"):
        if name in wb.sheetnames:
            return wb[name]
    return wb.worksheets[0]


def _header_map(ws, aliases: Dict[str, List[str]], max_scan: int = 15) -> Tuple[int, Dict[str, int]]:
    """在前若干行寻找命中别名最多的表头，返回 (zero_based_row, field->col)。"""
    best_row, best_map, best_score = -1, {}, 0
    for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, max_scan), values_only=True)):
        normalized = {idx: _norm(value) for idx, value in enumerate(row) if _text(value)}
        mapping: Dict[str, int] = {}
        for field, names in aliases.items():
            wanted = {_norm(n) for n in names}
            for col, value in normalized.items():
                if value in wanted:
                    mapping[field] = col
                    break
        score = len(mapping)
        if score > best_score:
            best_row, best_map, best_score = row_idx, mapping, score
    if best_row < 0 or best_score < 3:
        raise ZcImportError("未识别到有效表头，请确认文件包含学号、姓名和成绩/综测列")
    return best_row, best_map


GRADE_ALIASES = {
    "student_id": ["学号", "学生学号"],
    "name": ["姓名", "学生姓名"],
    "b": ["学分加权平均分", "学分加权平均成绩", "加权平均分"],
    "class_name": ["班级", "行政班级"],
    "major": ["专业"],
    "grade": ["年级"],
    "college": ["学院"],
    "credits": ["总学分", "获得学分", "有效学分"],
    "semester": ["学期", "开课学期"],
    "second_classroom": ["第二课堂成绩", "第二课堂平均分"],
}

COMPONENT_ALIASES = {
    "ranking": ["总排名", "专业总排名", "班级总排名", "排名"],
    "major": ["专业"],
    "class_name": ["班级"],
    "name": ["姓名"],
    "student_id": ["学号"],
    "a1": ["A1—基础分", "A1基础分", "A1"],
    "a2": ["A2—附加分", "A2附加分", "A2"],
    "a3": ["A3—扣罚分", "A3—扣分项", "A3扣罚分", "A3扣分项", "A3"],
    "a_total_raw": ["思想道德素质(A)总分", "A总分"],
    "a_weighted_raw": ["思想道德素质(A)总分20%", "A总分20%", "A加权"],
    "b": ["学习成绩"],
    "b_weighted_raw": ["学习成绩70%", "学习成绩×70%", "B加权"],
    "c1": ["C1—科技类竞赛项目", "C1科技类竞赛项目", "C1—科技竞赛项目", "C1"],
    "c2": ["C2—体育竞技项目", "C2体育竞技项目", "C2"],
    "c3": ["C3—文化类竞赛项目", "C3—文化竞赛项目", "C3文化类竞赛项目", "C3"],
    "c4": ["C4—创新创业实践项目", "C4创新创业实践项目", "C4"],
    "c_total_raw": ["素质拓展（C）总分", "素质拓展C总分", "C总分"],
    "c_weighted_raw": ["素质拓展（C）总分10%", "素质拓展C总分10%", "C总分10%", "C加权"],
    "total_raw": ["综合测评总成绩", "综测总成绩", "总分"],
    "second_classroom": ["第二课堂成绩", "第二课堂平均分"],
}


def parse_grades(content: bytes) -> Dict[str, Any]:
    try:
        wb = openpyxl.load_workbook(BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:
        raise ZcImportError(f"无法读取 xlsx 文件: {exc}") from exc
    ws = _sheet(wb)
    header_row, cols = _header_map(ws, GRADE_ALIASES)
    missing = [k for k in ("student_id", "name", "b") if k not in cols]
    if missing:
        raise ZcImportError(f"成绩表缺少必填列: {', '.join(missing)}")

    records: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    seen: Dict[str, int] = {}
    for excel_row, row in enumerate(
        ws.iter_rows(min_row=header_row + 2, values_only=True), start=header_row + 2
    ):
        if not row or not any(_text(v) for v in row):
            continue
        sid = _text(row[cols["student_id"]])
        name = _text(row[cols["name"]]) if "name" in cols else ""
        if not sid and not name:
            continue
        try:
            if not sid:
                raise ValueError("学号为空")
            if not SID_RE.match(sid):
                raise ValueError(f"学号格式异常: {sid}")
            if not name:
                raise ValueError("姓名为空")
            if sid in seen:
                raise ValueError(f"文件内学号重复（首次出现于第 {seen[sid]} 行）")
            b = _num(row[cols["b"]])
            if b is None:
                raise ValueError("学分加权平均分为空")
            if not 0 <= b <= 100:
                raise ValueError(f"成绩 {b} 不在 0-100")
            credits = _num(row[cols["credits"]]) if "credits" in cols else None
            if credits is not None and credits < 0:
                raise ValueError(f"总学分 {credits} 不能为负数")
            seen[sid] = excel_row
            records.append({
                "row": excel_row,
                "student_id": sid,
                "name": name,
                "b": round(b, 4),
                "credits": credits,
                "second_classroom": _num(row[cols["second_classroom"]]) if "second_classroom" in cols else None,
                "semester_label": _text(row[cols["semester"]]) if "semester" in cols else "",
                "class_name": _text(row[cols["class_name"]]) if "class_name" in cols else "",
                "major": _text(row[cols["major"]]) if "major" in cols else "",
                "grade": _text(row[cols["grade"]]) if "grade" in cols else "",
                "college": _text(row[cols["college"]]) if "college" in cols else "",
            })
        except ValueError as exc:
            errors.append({"row": excel_row, "student_id": sid, "name": name, "message": str(exc)})
    wb.close()
    return {
        "records": records,
        "errors": errors,
        "header_row": header_row + 1,
        "columns": {k: v + 1 for k, v in cols.items()},
    }


def parse_components(content: bytes) -> Dict[str, Any]:
    try:
        wb = openpyxl.load_workbook(BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:
        raise ZcImportError(f"无法读取 xlsx 文件: {exc}") from exc
    ws = wb["综合测评计算表"] if "综合测评计算表" in wb.sheetnames else wb.worksheets[0]
    header_row, cols = _header_map(ws, COMPONENT_ALIASES)
    if "student_id" not in cols or "name" not in cols:
        raise ZcImportError("综测表缺少学号或姓名列")

    records, errors = [], []
    seen = set()
    numeric_fields = [
        "ranking", "a1", "a2", "a3", "a_total_raw", "a_weighted_raw", "b",
        "b_weighted_raw", "c1", "c2", "c3", "c4", "c_total_raw",
        "c_weighted_raw", "total_raw", "second_classroom",
    ]
    for excel_row, row in enumerate(
        ws.iter_rows(min_row=header_row + 2, values_only=True), start=header_row + 2
    ):
        sid = _text(row[cols["student_id"]]) if cols["student_id"] < len(row) else ""
        name = _text(row[cols["name"]]) if cols["name"] < len(row) else ""
        if not sid and not name:
            continue
        try:
            if not sid:
                raise ValueError("学号为空")
            if not SID_RE.match(sid):
                raise ValueError(f"学号格式异常: {sid}")
            if sid in seen:
                raise ValueError("文件内学号重复")
            values: Dict[str, Any] = {}
            for field in numeric_fields:
                if field in cols and cols[field] < len(row):
                    values[field] = _num(row[cols[field]])
                else:
                    values[field] = None
            if values.get("b") is None:
                raise ValueError("学习成绩为空")
            if not 0 <= float(values["b"]) <= 100:
                raise ValueError(f"学习成绩 {values['b']} 不在 0-100")
            for cat in ("a1", "a2", "a3", "c1", "c2", "c3", "c4"):
                if values.get(cat) is not None and values[cat] < 0:
                    raise ValueError(f"{cat.upper()} 不能为负数")
            ranking = values.get("ranking")
            if ranking is not None:
                if ranking < 1 or int(ranking) != ranking:
                    raise ValueError(f"总排名 {ranking} 必须是从 1 开始的正整数")
            sc = values.get("second_classroom")
            if sc is not None and sc < 0:
                raise ValueError("第二课堂成绩不能为负数")
            seen.add(sid)
            records.append({
                "row": excel_row,
                "student_id": sid,
                "name": name,
                "major": _text(row[cols["major"]]) if "major" in cols else "",
                "class_name": _text(row[cols["class_name"]]) if "class_name" in cols else "",
                "values": values,
                "raw": {k: values.get(k) for k in numeric_fields},
            })
        except ValueError as exc:
            errors.append({"row": excel_row, "student_id": sid, "name": name, "message": str(exc)})

    explanations: Dict[str, Dict[str, str]] = {}
    if "加减分说明" in wb.sheetnames:
        explanation_ws = wb["加减分说明"]
        for row in explanation_ws.iter_rows(min_row=4, values_only=True):
            # 说明表没有学号，按姓名+班级关联；保留原文供导出。
            if len(row) < 11 or not row[3]:
                continue
            key = f"{_text(row[3])}|{_text(row[2])}"
            explanations[key] = {
                "a1": _text(row[4]), "a2": _text(row[5]), "a3": _text(row[6]),
                "c1": _text(row[7]), "c2": _text(row[8]),
                "c3": _text(row[9]), "c4": _text(row[10]),
            }
    wb.close()
    for record in records:
        record["explanation"] = explanations.get(
            f"{record['name']}|{record['class_name']}", {}
        )
        # 第二课堂成绩用于 A1 基础分，不进入普通分项值避免误当分项累加
        second_classroom = record["values"].get("second_classroom")
        record["values"] = {k: v for k, v in record["values"].items() if k != "second_classroom"}
        if second_classroom is not None:
            record["values"]["second_classroom"] = second_classroom
    return {
        "records": records,
        "errors": errors,
        "header_row": header_row + 1,
        "columns": {k: v + 1 for k, v in cols.items()},
    }


def merge_weighted_average(items: List[Dict[str, Any]]) -> Tuple[float, Optional[float]]:
    """按学分加权合并同一学生的多个学期/小学期成绩。

    无有效学分时退化为算术平均，并返回 used_credits=None。
    """
    if not items:
        raise ValueError("没有可合并的成绩")
    credits = [float(i["credits"]) for i in items if i.get("credits") and float(i["credits"]) > 0]
    if len(credits) == len(items) and sum(credits) > 0:
        value = sum(float(i["b"]) * float(i["credits"]) for i in items) / sum(credits)
        return round(value, 4), round(sum(credits), 4)
    return round(sum(float(i["b"]) for i in items) / len(items), 4), None


def component_computed(values: Dict[str, Any]) -> Dict[str, float]:
    """用系统公式重算一份导入分项，仅供预览/校验。"""
    return zc_rules.compute_student(
        values.get("a1") or 0, values.get("a2") or 0, values.get("a3") or 0,
        values.get("b") or 0, values.get("c1") or 0, values.get("c2") or 0,
        values.get("c3") or 0, values.get("c4") or 0,
    )
