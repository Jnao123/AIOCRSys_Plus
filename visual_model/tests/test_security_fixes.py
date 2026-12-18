#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全与边界修复回归测试。"""
from io import BytesIO

import openpyxl
import pytest

from app.core.security import create_access_token
from app.models.tortoise_models import User
from app.services import zc_import_service as importer

PREFIX = "/api/v1"
YEAR = "2025-2026"
SEMESTER = "all"
CLASS = "240521"


def _xlsx(headers, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


@pytest.mark.asyncio
async def test_self_registration_cannot_escalate_role(zc_client):
    response = await zc_client.post(f"{PREFIX}/auth/register", json={
        "username": "evil_admin", "password": "Test@123456",
        "role": "admin", "real_name": "越权注册",
    })
    assert response.status_code == 403
    assert await User.filter(username="evil_admin").exists() is False


@pytest.mark.asyncio
async def test_self_registration_student_binding_checks_record(
    zc_client, zc_make_students
):
    await zc_make_students([{"id": "202400502199", "name": "甲", "class_name": CLASS}])
    # 姓名与档案不一致 -> 拒绝
    response = await zc_client.post(f"{PREFIX}/auth/register", json={
        "username": "spoof_user", "password": "Test@123456", "role": "student",
        "student_id": "202400502199", "real_name": "冒充者",
    })
    assert response.status_code == 400
    # 不存在的学号 -> 拒绝
    response = await zc_client.post(f"{PREFIX}/auth/register", json={
        "username": "ghost_user", "password": "Test@123456", "role": "student",
        "student_id": "202499999999", "real_name": "甲",
    })
    assert response.status_code == 400
    # 学号姓名匹配 -> 允许
    response = await zc_client.post(f"{PREFIX}/auth/register", json={
        "username": "real_student", "password": "Test@123456", "role": "student",
        "student_id": "202400502199", "real_name": "甲",
    })
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_disabled_user_token_is_rejected(zc_client, zc_tokens, zc_headers):
    tokens = zc_tokens()
    user = await User.get(username="student")
    user.is_active = False
    await user.save()
    response = await zc_client.get(f"{PREFIX}/zc/rules", headers=zc_headers(tokens["student"]))
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_token_for_missing_user_is_rejected(zc_client, zc_headers):
    token = create_access_token({"user_id": "999", "username": "ghost", "role": "admin"})
    response = await zc_client.get(f"{PREFIX}/zc/rules", headers=zc_headers(token))
    assert response.status_code == 401
    assert "detail" in response.json()


@pytest.mark.asyncio
async def test_legacy_comprehensive_endpoints_require_auth(zc_client, zc_tokens, zc_headers):
    assert (await zc_client.get(f"{PREFIX}/comprehensive-score/classes")).status_code == 401
    student = zc_headers(zc_tokens()["student"])
    # 学生可以读取列表，但不能调用旧计算写接口
    assert (await zc_client.get(
        f"{PREFIX}/comprehensive-score/classes", headers=student
    )).status_code == 200
    response = await zc_client.post(
        f"{PREFIX}/comprehensive-score/calculate/student/202400502101",
        params={"academic_year": YEAR, "semester": SEMESTER}, headers=student,
    )
    assert response.status_code == 403


def test_import_rejects_negative_credits_and_invalid_rank():
    content = _xlsx(
        ["学号", "姓名", "学院", "年级", "专业", "班级", "学分加权平均分", "总学分"],
        [["202400502101", "甲", "计算机学院", "2024", "网络工程", CLASS, 90, -1]],
    )
    parsed = importer.parse_grades(content)
    assert len(parsed["records"]) == 0
    assert any("总学分" in e["message"] for e in parsed["errors"])

    content = _xlsx(
        ["总排名", "专业", "班级", "姓名", "学号", "A1—基础分", "A2—附加分",
         "A3—扣罚分", "思想道德素质(A)总分", "思想道德素质(A)总分20%", "学习成绩",
         "学习成绩70%", "C1—科技类竞赛项目", "C2—体育竞技项目", "C3—文化类竞赛项目",
         "C4—创新创业实践项目", "素质拓展（C）总分", "素质拓展（C）总分10%",
         "综合测评总成绩"],
        [[0, "网络工程", CLASS, "甲", "202400502101", 20, 0, 0, 20, 4,
          90, 63, 0, 0, 0, 0, 0, 0, 67]],
    )
    parsed = importer.parse_components(content)
    assert len(parsed["records"]) == 0
    assert any("总排名" in e["message"] for e in parsed["errors"])
