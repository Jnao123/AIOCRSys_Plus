#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综测工作台 API 主链路测试（独立临时数据库）。"""
from io import BytesIO
from datetime import timedelta

import openpyxl
import pytest

from app.models.tortoise_models import (
    AcademicScore, ComprehensiveScore, ZcAlert, ZcAppeal, ZcDeclaration, ZcPublicity,
)

YEAR = "2025-2026"
SEMESTER = "all"
CLASS = "240521"
PREFIX = "/api/v1/zc"


def xlsx_bytes(headers, rows, sheet="Sheet1"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(headers)
    for row in rows:
        ws.append(row)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def grades_file(rows):
    headers = ["学号", "姓名", "学院", "年级", "专业", "班级", "学分加权平均分", "总学分"]
    return xlsx_bytes(headers, rows)


def components_file(rows):
    headers = [
        "总排名", "专业", "班级", "姓名", "学号", "A1—基础分", "A2—附加分",
        "A3—扣罚分", "思想道德素质(A)总分", "思想道德素质(A)总分20%", "学习成绩",
        "学习成绩70%", "C1—科技类竞赛项目", "C2—体育竞技项目", "C3—文化类竞赛项目",
        "C4—创新创业实践项目", "素质拓展（C）总分", "素质拓展（C）总分10%",
        "综合测评总成绩",
    ]
    return xlsx_bytes(headers, rows, "综合测评计算表")


async def upload(client, headers, path, content, filename="data.xlsx", data=None):
    return await client.post(
        f"{PREFIX}{path}", headers=headers,
        files={"file": (filename, content,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data=data or {"academic_year": YEAR, "semester": SEMESTER},
    )


async def calculate(client, headers, b_mode="academic", class_name=CLASS):
    return await client.post(f"{PREFIX}/calculate", headers=headers, json={
        "academic_year": YEAR, "semester": SEMESTER,
        "class_name": class_name, "b_mode": b_mode,
    })


def body_data(response):
    payload = response.json()
    return payload.get("data", payload)


@pytest.mark.asyncio
async def test_rules_and_auth(zc_client, zc_tokens, zc_headers):
    tokens = zc_tokens()
    assert (await zc_client.get(f"{PREFIX}/rules")).status_code == 401
    response = await zc_client.get(f"{PREFIX}/rules", headers=zc_headers(tokens["student"]))
    assert response.status_code == 200
    assert body_data(response)["publicity_days"] == 3
    assert (await zc_client.get(f"{PREFIX}/alerts", headers=zc_headers(tokens["student"]))).status_code == 403


@pytest.mark.asyncio
async def test_grade_import_validation_idempotency_and_calculation(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([
        {"id": "202400502101", "name": "甲", "class_name": CLASS},
        {"id": "202400502102", "name": "乙", "class_name": CLASS},
        {"id": "202400502103", "name": "丙", "class_name": CLASS},
    ])
    content = grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
        ["202400502102", "乙", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
        ["202400502103", "丙", "计算机学院", "2024", "网络工程", CLASS, 80, 50],
        ["bad-id", "错误", "计算机学院", "2024", "网络工程", CLASS, 88, 50],
        ["202400502104", "越界", "计算机学院", "2024", "网络工程", CLASS, 101, 50],
    ])
    response = await upload(zc_client, teacher, "/import/grades", content, "grades.xlsx")
    assert response.status_code == 200, response.text
    batch = body_data(response)["batch"]
    assert batch["success_rows"] == 3
    assert batch["error_rows"] == 2
    assert len(batch["report"]["errors"]) == 2

    response = await upload(zc_client, teacher, "/import/grades", content, "grades.xlsx")
    assert response.status_code == 200
    assert await AcademicScore.filter(academic_year=YEAR, semester=SEMESTER).count() == 3

    response = await calculate(zc_client, teacher)
    assert response.status_code == 200, response.text
    result = body_data(response)
    assert result["calculated"] == 3
    assert result["class_count"] == 1
    rankings = {r["student_id"]: r["ranking"] for r in result["rows"]}
    assert rankings == {"202400502101": 1, "202400502102": 1, "202400502103": 3}
    first = next(r for r in result["rows"] if r["student_id"] == "202400502101")
    assert first["a1"] == 20 and first["b_weighted"] == 63
    assert first["total"] == 67

    response = await calculate(zc_client, teacher)
    assert response.status_code == 200
    assert await ComprehensiveScore.filter(academic_year=YEAR, semester=SEMESTER).count() == 3
    again = body_data(response)
    assert all(r["a1"] == 20 for r in again["rows"])

    # 学生只能看到自己的结果，即使传他人学号也无效。
    response = await zc_client.get(
        f"{PREFIX}/results?student_id=202400502103",
        headers=zc_headers(tokens["student"]),
    )
    assert response.status_code == 200
    rows = body_data(response)
    assert len(rows) == 1 and rows[0]["student_id"] == "202400502101"


@pytest.mark.asyncio
async def test_declaration_review_permissions_and_group_max(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    other = zc_headers(tokens["other_student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([
        {"id": "202400502101", "name": "甲", "class_name": CLASS},
        {"id": "202400502102", "name": "乙", "class_name": CLASS},
    ])
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
        ["202400502102", "乙", "计算机学院", "2024", "网络工程", CLASS, 80, 50],
    ]))
    await calculate(zc_client, teacher)

    payload = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "A2",
        "rule_code": "A2_CADRE_CLASS_MAIN", "item_name": "班长",
        "params": {}, "evidence": "任职证明",
    }
    response = await zc_client.post(f"{PREFIX}/declarations", headers=student, json=payload)
    assert response.status_code == 200, response.text
    d1 = body_data(response)
    assert d1["status"] == "pending" and d1["claimed_score"] == 5

    payload["rule_code"] = "A2_CADRE_SCHOOL_MAIN"
    payload["item_name"] = "校学生会主席"
    response = await zc_client.post(f"{PREFIX}/declarations", headers=student, json=payload)
    d2 = body_data(response)

    # 未审核不加分；其他学生不能审核。
    await calculate(zc_client, teacher)
    result = body_data(await zc_client.get(
        f"{PREFIX}/results", headers=teacher, params={"class_name": CLASS}
    ))
    assert next(r for r in result if r["student_id"] == "202400502101")["a2"] == 0
    response = await zc_client.post(
        f"{PREFIX}/declarations/{d1['id']}/review", headers=other,
        json={"status": "approved"},
    )
    assert response.status_code == 403

    for did in (d1["id"], d2["id"]):
        response = await zc_client.post(
            f"{PREFIX}/declarations/{did}/review", headers=teacher,
            json={"status": "approved", "review_comment": "材料属实"},
        )
        assert response.status_code == 200, response.text
    await calculate(zc_client, teacher)
    result = body_data(await zc_client.get(
        f"{PREFIX}/results", headers=teacher, params={"class_name": CLASS}
    ))
    mine = next(r for r in result if r["student_id"] == "202400502101")
    assert mine["a2"] == 8  # 同属 A2_CADRE，只取最高，不是 5+8

    # 非法区间分在申报时即拒绝。
    bad = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "C2",
        "rule_code": "C2_PROVINCE", "item_name": "错误分值",
        "params": {"value": 99},
    }
    response = await zc_client.post(f"{PREFIX}/declarations", headers=student, json=bad)
    assert response.status_code == 422
    assert await ZcDeclaration.filter(student_id="202400502101").count() == 2


@pytest.mark.asyncio
async def test_component_import_preserves_human_values_and_alerts(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502230", "name": "李昕轩", "class_name": "240522"}])
    row = [
        37, "网络工程", "240522", "李昕轩", "202400502230", 20, 0, 0, 20, 4,
        80.98, 56.476, 0, 0, 0, 0, 0, 0, 58.30746,
    ]
    response = await upload(
        zc_client, teacher, "/import/components",
        components_file([row]), "published.xlsx",
    )
    assert response.status_code == 200, response.text
    assert body_data(response)["batch"]["success_rows"] == 1
    score = await ComprehensiveScore.get(student_id="202400502230")
    assert score.details["raw"]["b_weighted_raw"] == 56.476

    response = await calculate(zc_client, teacher, b_mode="published", class_name="240522")
    assert response.status_code == 200, response.text
    score = await ComprehensiveScore.get(student_id="202400502230")
    assert score.b_weighted_score == pytest.approx(56.686)
    alerts = await ZcAlert.filter(student_id="202400502230", code="MISMATCH", resolved=False)
    messages = " ".join(a.message for a in alerts)
    assert "b_weighted" in messages
    assert "total" in messages

    response = await zc_client.get(
        f"{PREFIX}/alerts", headers=teacher,
        params={"academic_year": YEAR, "semester": SEMESTER, "resolved": "false"},
    )
    assert response.status_code == 200
    alert = next(a for a in body_data(response) if "b_weighted" in a["message"])
    response = await zc_client.post(
        f"{PREFIX}/alerts/{alert['id']}/resolve", headers=teacher,
        json={"resolved": True},
    )
    assert response.status_code == 200
    assert (await ZcAlert.get(id=alert["id"])).resolved is True


@pytest.mark.asyncio
async def test_publicity_appeal_recalculate_and_export(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([
        {"id": "202400502101", "name": "甲", "class_name": CLASS},
        {"id": "202400502102", "name": "乙", "class_name": CLASS},
    ])
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
        ["202400502102", "乙", "计算机学院", "2024", "网络工程", CLASS, 80, 50],
    ]))
    await calculate(zc_client, teacher)

    response = await zc_client.post(f"{PREFIX}/publicity/start", headers=teacher, json={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
    })
    assert response.status_code == 200, response.text
    p1 = body_data(response)
    start = datetime_from_iso(p1["start_at"])
    end = datetime_from_iso(p1["end_at"])
    assert end - start == timedelta(days=3) and p1["round"] == 1

    appeal_payload = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "C4",
        "reason": "大创立项分数漏计，请复核", "expected_score": 4,
    }
    response = await zc_client.post(f"{PREFIX}/appeals", headers=student, json=appeal_payload)
    assert response.status_code == 200, response.text
    appeal = body_data(response)
    assert appeal["status"] == "pending"
    assert (await zc_client.post(
        f"{PREFIX}/appeals", headers=student, json=appeal_payload
    )).status_code == 409
    assert (await zc_client.post(
        f"{PREFIX}/appeals/{appeal['id']}/handle", headers=student,
        json={"status": "accepted", "reply": "同意"},
    )).status_code == 403

    response = await zc_client.post(
        f"{PREFIX}/appeals/{appeal['id']}/handle", headers=teacher,
        json={"status": "accepted", "reply": "复核后补加 1 分",
              "adjusted_score": 1, "recalculate": True},
    )
    assert response.status_code == 200, response.text
    assert body_data(response)["calculation"]["calculated"] == 2
    score = await ComprehensiveScore.get(student_id="202400502101")
    assert score.c4_score == 1

    response = await zc_client.post(f"{PREFIX}/publicity/start", headers=teacher, json={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
    })
    assert response.status_code == 200
    assert body_data(response)["round"] == 2

    response = await zc_client.get(
        f"{PREFIX}/export", headers=teacher,
        params={"academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS},
    )
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"PK")
    wb = openpyxl.load_workbook(BytesIO(response.content), data_only=True)
    assert wb.sheetnames == ["综合测评计算表", "加减分说明"]
    ws = wb["综合测评计算表"]
    data_rows = [r for r in ws.iter_rows(min_row=4, values_only=True) if r[4]]
    assert len(data_rows) == 2
    row = next(r for r in data_rows if str(r[4]) == "202400502101")
    assert row[15] == 1  # C4
    assert row[18] == score.total_score
    assert row[0] == score.ranking
    # 官方公示模板 21 列（含“学习成绩%”）
    header_cells = [c.value for c in ws[3] if c.value is not None]
    assert len(header_cells) == 21
    assert "学习成绩%" in header_cells
    wb.close()

    # 学生不能导出或查看他人申诉。
    response = await zc_client.get(f"{PREFIX}/export", headers=student)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_import_rejects_bad_file_and_missing_columns(zc_client, zc_tokens, zc_headers):
    teacher = zc_headers(zc_tokens()["teacher"])
    response = await upload(zc_client, teacher, "/import/grades", b"not-xlsx", "bad.xlsx")
    assert response.status_code == 422
    response = await upload(
        zc_client, teacher, "/import/grades",
        xlsx_bytes(["学号", "姓名"], [["202400502101", "甲"]]),
        "missing.xlsx",
    )
    assert response.status_code == 422
    response = await upload(zc_client, teacher, "/import/grades", b"x", "bad.txt")
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_appeal_requires_active_publicity_and_expiry_is_enforced(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
    ]))
    await calculate(zc_client, teacher)
    payload = {"academic_year": YEAR, "semester": SEMESTER, "reason": "公示分数需要复核"}
    response = await zc_client.post(f"{PREFIX}/appeals", headers=student, json=payload)
    assert response.status_code == 409

    response = await zc_client.post(f"{PREFIX}/publicity/start", headers=teacher, json={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
    })
    p = body_data(response)
    # 模拟公示已到期，不能通过修改前端时间绕过。
    row = await ZcPublicity.get(id=p["id"])
    row.end_at = row.start_at
    await row.save()
    response = await zc_client.post(f"{PREFIX}/appeals", headers=student, json=payload)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_teacher_can_override_approved_score_and_student_cannot_see_others(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    other = zc_headers(tokens["other_student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([
        {"id": "202400502101", "name": "甲", "class_name": CLASS},
        {"id": "202400502102", "name": "乙", "class_name": CLASS},
    ])
    payload = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "C2",
        "rule_code": "C2_PROVINCE", "item_name": "省级体育比赛",
        "params": {"value": 12}, "claimed_score": 12,
    }
    did = body_data(await zc_client.post(
        f"{PREFIX}/declarations", headers=student, json=payload
    ))["id"]
    response = await zc_client.post(
        f"{PREFIX}/declarations/{did}/review", headers=teacher,
        json={"status": "approved", "approved_score": 10, "review_comment": "按三等奖核定"},
    )
    assert response.status_code == 200
    assert body_data(response)["approved_score"] == 10

    response = await zc_client.get(f"{PREFIX}/declarations", headers=other)
    assert response.status_code == 200
    assert body_data(response) == []
    response = await zc_client.delete(f"{PREFIX}/declarations/{did}", headers=student)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_missing_b_marks_existing_result_invalid_for_export(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
    ]))
    await calculate(zc_client, teacher)
    from app.models.tortoise_models import AcademicScore
    await AcademicScore.all().delete()
    response = await calculate(zc_client, teacher, b_mode="academic")
    assert response.status_code == 200
    assert body_data(response)["calculated"] == 0
    score = await ComprehensiveScore.get(student_id="202400502101")
    assert score.status == "needs_b" and score.ranking is None
    response = await zc_client.get(f"{PREFIX}/export", headers=teacher, params={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
    })
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_review_findings_import_dedup_activity_cap_and_invalid_params(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    # 导入已有 C4=4 的总分基线。
    await upload(zc_client, teacher, "/import/components", components_file([
        [1, "网络工程", CLASS, "甲", "202400502101", 20, 0, 0, 20, 4,
         90, 63, 0, 0, 0, 4, 4, 0.4, 67.4],
    ]))
    payload = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "C4",
        "rule_code": None, "item_name": "同一大创项目", "params": {},
        "claimed_score": 4,
    }
    did = body_data(await zc_client.post(f"{PREFIX}/declarations", headers=student, json=payload))["id"]
    await zc_client.post(f"{PREFIX}/declarations/{did}/review", headers=teacher,
                         json={"status": "approved", "approved_score": 4})
    await calculate(zc_client, teacher, b_mode="published")
    row = (await zc_client.get(f"{PREFIX}/results", headers=teacher,
                                params={"class_name": CLASS})).json()["data"][0]
    assert row["c4"] == 4  # 未标记 incremental，不与导入总分双算
    # 再次计算仍保持幂等，不能因 source_type 变为 zc_calculated 而重复叠加申报分
    await calculate(zc_client, teacher, b_mode="published")
    row = (await zc_client.get(f"{PREFIX}/results", headers=teacher,
                                params={"class_name": CLASS})).json()["data"][0]
    assert row["c4"] == 4

    # 非法负次数与 C1 错放类别必须拒绝。
    bad_count = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "A3",
        "rule_code": "A3_ABSENT_CLASS", "item_name": "旷课", "params": {"count": -2},
    }
    assert (await zc_client.post(f"{PREFIX}/declarations", headers=student, json=bad_count)).status_code == 422
    bad_c1 = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "C4",
        "rule_code": "C1_COMPETITION", "item_name": "竞赛",
        "params": {"category": "A", "level": "国家级", "award": "一等奖"},
    }
    assert (await zc_client.post(f"{PREFIX}/declarations", headers=student, json=bad_c1)).status_code == 422


@pytest.mark.asyncio
async def test_activity_cap_by_rule_and_range_review_validation(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    ids = []
    for _ in range(21):
        response = await zc_client.post(f"{PREFIX}/declarations", headers=student, json={
            "academic_year": YEAR, "semester": SEMESTER, "category": "C3",
            "rule_code": "C3_SCHOOL_ACTIVITY", "item_name": "校级活动",
            "params": {"count": 1},
        })
        assert response.status_code == 200, response.text
        ids.append(body_data(response)["id"])
    for did in ids:
        response = await zc_client.post(f"{PREFIX}/declarations/{did}/review", headers=teacher,
                                        json={"status": "approved"})
        assert response.status_code == 200
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
    ]))
    await calculate(zc_client, teacher)
    row = (await zc_client.get(f"{PREFIX}/results", headers=teacher)).json()["data"][0]
    assert row["c3"] == 10

    # 越界核准分不能通过。
    response = await zc_client.post(f"{PREFIX}/declarations", headers=student, json={
        "academic_year": YEAR, "semester": SEMESTER, "category": "C2",
        "rule_code": "C2_PROVINCE", "item_name": "省级比赛", "params": {"value": 12},
    })
    did = body_data(response)["id"]
    response = await zc_client.post(f"{PREFIX}/declarations/{did}/review", headers=teacher,
                                    json={"status": "approved", "approved_score": 99})
    assert response.status_code == 422
    assert (await ZcDeclaration.get(id=did)).status == "pending"


@pytest.mark.asyncio
async def test_multiple_mismatch_alerts_and_publicity_scope(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([
        {"id": "202400502101", "name": "甲", "class_name": CLASS},
        {"id": "202400502102", "name": "乙", "class_name": "240522"},
    ])
    row = [1, "网络工程", CLASS, "甲", "202400502101", 20, 0, 0, 20, 4,
           80.98, 56.476, 0, 0, 0, 0, 0, 0, 58.30746]
    await upload(zc_client, teacher, "/import/components", components_file([row]))
    await calculate(zc_client, teacher, b_mode="published")
    alerts = (await zc_client.get(f"{PREFIX}/alerts", headers=teacher,
                                  params={"resolved": "false", "limit": 2000})).json()["data"]
    mismatch = [a for a in alerts if a["code"] == "MISMATCH" and a["student_id"] == "202400502101"]
    assert {a["field_key"] for a in mismatch} >= {"b_weighted", "total"}
    bw = next(a for a in mismatch if a["field_key"] == "b_weighted")
    total = next(a for a in mismatch if a["field_key"] == "total")
    await zc_client.post(f"{PREFIX}/alerts/{bw['id']}/resolve", headers=teacher,
                         json={"resolved": True})
    assert (await ZcAlert.get(id=bw["id"])).resolved is True
    assert (await ZcAlert.get(id=total["id"])).resolved is False
    await calculate(zc_client, teacher, b_mode="published")
    assert (await ZcAlert.get(id=bw["id"])).resolved is False  # 重算重新打开仍存在的问题

    # 他班与全院公示：学生只能看到本班和全院。
    from datetime import datetime, timedelta
    now = datetime.now().astimezone()
    common = dict(academic_year=YEAR, semester=SEMESTER, start_at=now,
                  end_at=now + timedelta(days=3), status="active", snapshot=[])
    await ZcPublicity.create(class_name=CLASS, round=1, **common)
    await ZcPublicity.create(class_name="240522", round=1, **common)
    await ZcPublicity.create(class_name=None, round=1, **common)
    response = await zc_client.get(f"{PREFIX}/publicity", headers=student,
                                   params={"academic_year": YEAR, "semester": SEMESTER})
    assert response.status_code == 200
    visible = response.json()["data"]
    assert len(visible) == 2
    assert {p["class_name"] for p in visible} <= {CLASS, None}


@pytest.mark.asyncio
async def test_total_category_appeal_and_rank_scope_export(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
    ]))
    response = await zc_client.post(f"{PREFIX}/calculate", headers=teacher, json={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
        "b_mode": "academic", "rank_scope": "class",
    })
    assert response.status_code == 200
    score = await ComprehensiveScore.get(student_id="202400502101")
    assert score.details["calculation"]["rank_scope"] == "class"

    await zc_client.post(f"{PREFIX}/publicity/start", headers=teacher,
                         json={"academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS})
    appeal = body_data(await zc_client.post(f"{PREFIX}/appeals", headers=student, json={
        "academic_year": YEAR, "semester": SEMESTER, "category": "C",
        "reason": "C 类总分漏计，请直接加 1 分",
    }))
    response = await zc_client.post(f"{PREFIX}/appeals/{appeal['id']}/handle", headers=teacher,
                                    json={"status": "accepted", "reply": "同意加 1 分",
                                          "adjusted_score": 1, "recalculate": True})
    assert response.status_code == 200, response.text
    score = await ComprehensiveScore.get(student_id="202400502101")
    assert score.c4_score == 0 and score.c_total_score == 1
    assert score.c_weighted_score == pytest.approx(0.1)

    response = await zc_client.get(f"{PREFIX}/export", headers=teacher, params={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
    })
    wb = openpyxl.load_workbook(BytesIO(response.content), data_only=True)
    assert wb["综合测评计算表"].cell(3, 1).value == "班级总排名"
    wb.close()


@pytest.mark.asyncio
async def test_c1_review_uses_server_side_official_table(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    payload = {
        "academic_year": YEAR, "semester": SEMESTER, "category": "C1",
        "rule_code": "C1_COMPETITION", "item_name": "国家级科技竞赛一等奖",
        "params": {"category": "A", "level": "国家级", "award": "一等奖", "order": 1},
        # 学生主张分值不应影响服务端按官方表计分
        "claimed_score": 1,
    }
    did = body_data(await zc_client.post(
        f"{PREFIX}/declarations", headers=student, json=payload
    ))["id"]
    response = await zc_client.post(
        f"{PREFIX}/declarations/{did}/review", headers=teacher,
        json={"status": "approved", "approved_score": 1},
    )
    assert response.status_code == 200, response.text
    assert body_data(response)["approved_score"] == 30

    # 显式 override_score 才允许人工调整
    payload2 = dict(payload)
    payload2["item_name"] = "省级科技竞赛三等奖"
    payload2["params"] = {"category": "A", "level": "省级", "award": "三等奖", "order": 1}
    did2 = body_data(await zc_client.post(
        f"{PREFIX}/declarations", headers=student, json=payload2
    ))["id"]
    response = await zc_client.post(
        f"{PREFIX}/declarations/{did2}/review", headers=teacher,
        json={"status": "approved", "approved_score": 9, "override_score": True},
    )
    assert response.status_code == 200, response.text
    assert body_data(response)["approved_score"] == 9


@pytest.mark.asyncio
async def test_publicity_snapshot_hides_internal_fields_for_student(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
    ]))
    await calculate(zc_client, teacher)
    p = body_data(await zc_client.post(f"{PREFIX}/publicity/start", headers=teacher, json={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
    }))
    response = await zc_client.get(
        f"{PREFIX}/publicity/{p['id']}/snapshot", headers=student,
    )
    assert response.status_code == 200
    rows = body_data(response)
    assert rows and "details" in rows[0]
    details = rows[0]["details"]
    assert set(details.keys()) == {"explanation"}
    assert "calculation" not in details and "raw" not in details


@pytest.mark.asyncio
async def test_rejected_appeal_only_recalculates_student_class(
    zc_client, zc_tokens, zc_headers, zc_make_students
):
    tokens = zc_tokens()
    student = zc_headers(tokens["student"])
    teacher = zc_headers(tokens["teacher"])
    await zc_make_students([
        {"id": "202400502101", "name": "甲", "class_name": CLASS},
        {"id": "202400502102", "name": "乙", "class_name": "240522"},
    ])
    await upload(zc_client, teacher, "/import/grades", grades_file([
        ["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, 50],
        ["202400502102", "乙", "计算机学院", "2024", "网络工程", "240522", 80, 50],
    ]))
    await calculate(zc_client, teacher, class_name=None)
    await zc_client.post(f"{PREFIX}/publicity/start", headers=teacher, json={
        "academic_year": YEAR, "semester": SEMESTER, "class_name": CLASS,
    })
    appeal = body_data(await zc_client.post(f"{PREFIX}/appeals", headers=student, json={
        "academic_year": YEAR, "semester": SEMESTER, "category": "C4",
        "reason": "未调整的申诉复核测试",
    }))
    response = await zc_client.post(
        f"{PREFIX}/appeals/{appeal['id']}/handle", headers=teacher,
        json={"status": "rejected", "reply": "维持原结果", "adjusted_score": 5,
              "recalculate": True},
    )
    assert response.status_code == 200, response.text
    calc = body_data(response)["calculation"]
    # 驳回不应应用调整分，且只重算该生所在班级（1 人）而不是全量（2 人）
    assert calc["calculated"] == 1
    assert calc["rows"][0]["student_id"] == "202400502101"
    assert (await ZcAppeal.get(id=appeal["id"])).adjusted_score is None


@pytest.mark.asyncio
async def test_all_semester_prefers_annual_summary(zc_make_students):
    from app.models.tortoise_models import AcademicScore
    from app.services import zc_workflow_service as svc
    await zc_make_students([{"id": "202400502101", "name": "甲", "class_name": CLASS}])
    for semester, score in [("all", 91), ("1", 80), ("2", 82)]:
        await AcademicScore.create(
            student_id="202400502101", student_name="甲", academic_year=YEAR,
            semester=semester, weighted_average=score, total_credits=50,
        )
    value, _ = await svc._academic_b("202400502101", YEAR, "all")
    assert value == 91
    value, _ = await svc._academic_b("202400502101", YEAR, "1")
    assert value == 80


def test_openapi_contains_zc_workflow(zc_app):
    paths = zc_app.openapi()["paths"]
    expected = [
        "/api/v1/zc/import/grades", "/api/v1/zc/import/components",
        "/api/v1/zc/declarations/{declaration_id}/review", "/api/v1/zc/calculate",
        "/api/v1/zc/alerts", "/api/v1/zc/publicity/start",
        "/api/v1/zc/appeals/{appeal_id}/handle", "/api/v1/zc/export",
    ]
    for path in expected:
        assert path in paths


def test_grade_merging_uses_credits_and_falls_back_to_average():
    from app.services.zc_import_service import merge_weighted_average
    value, credits = merge_weighted_average([
        {"b": 90, "credits": 4}, {"b": 80, "credits": 2},
    ])
    assert value == pytest.approx(86.6667, abs=0.0001) and credits == 6
    value, credits = merge_weighted_average([{"b": 90}, {"b": 80}])
    assert value == 85 and credits is None


def datetime_from_iso(value):
    from datetime import datetime
    return datetime.fromisoformat(value)
