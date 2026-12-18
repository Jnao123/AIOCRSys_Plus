#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实样本端到端回归。

样本含学生信息，不强制复制进仓库。设置环境变量后运行：
  ZC_REAL_GRADES=/path/grades.xlsx
  ZC_REAL_PUBLISHED=/path/published.xlsx
  ZC_REAL_REPORT=/optional/report.json

未提供样本时显式 skip，不伪造通过。
"""
import json
import os
from pathlib import Path

import pytest

YEAR = "2025-2026"
SEMESTER = "all"
PREFIX = "/api/v1/zc"


@pytest.mark.asyncio
async def test_real_grade_and_published_workbook_e2e(
    zc_client, zc_tokens, zc_headers, tmp_path
):
    grades_path = os.getenv("ZC_REAL_GRADES")
    published_path = os.getenv("ZC_REAL_PUBLISHED")
    if not grades_path or not published_path:
        pytest.skip("未设置 ZC_REAL_GRADES / ZC_REAL_PUBLISHED 真实样本路径")
    grades_path, published_path = Path(grades_path), Path(published_path)
    if not grades_path.exists() or not published_path.exists():
        pytest.skip("真实样本文件不存在")

    headers = zc_headers(zc_tokens()["teacher"])

    async def upload(path, kind):
        with path.open("rb") as f:
            response = await zc_client.post(
                f"{PREFIX}/import/{kind}", headers=headers,
                files={"file": (path.name, f.read(),
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                data={"academic_year": YEAR, "semester": SEMESTER},
            )
        assert response.status_code == 200, response.text
        payload = response.json()
        return payload["data"]["batch"]

    grade_batch = await upload(grades_path, "grades")
    assert grade_batch["success_rows"] == 64
    assert grade_batch["error_rows"] == 0
    component_batch = await upload(published_path, "components")
    assert component_batch["success_rows"] == 62
    assert component_batch["error_rows"] == 0

    response = await zc_client.post(f"{PREFIX}/calculate", headers=headers, json={
        "academic_year": YEAR, "semester": SEMESTER,
        "b_mode": "published", "rank_scope": "major",
    })
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["calculated"] == 62
    assert {r["student_id"] for r in result["skipped"]} == {
        "202300502225", "202205A327"
    }

    response = await zc_client.get(f"{PREFIX}/results", headers=headers, params={
        "academic_year": YEAR, "semester": SEMESTER, "limit": 2000,
    })
    assert response.status_code == 200
    rows = response.json()["data"]
    by_id = {r["student_id"]: r for r in rows}
    assert len(rows) == 62

    mismatches = []
    for row in rows:
        raw = (row.get("details") or {}).get("raw") or {}
        published_total = raw.get("total_raw")
        published_rank = raw.get("ranking")
        total_delta = round(row["total"] - float(published_total or 0), 6)
        if abs(total_delta) > 0.005 or row["ranking"] != published_rank:
            mismatches.append({
                "student_id": row["student_id"], "name": row["student_name"],
                "class_name": row["class_name"],
                "system_total": row["total"], "published_total": published_total,
                "total_delta": total_delta,
                "system_rank": row["ranking"], "published_rank": published_rank,
            })

    li = by_id["202400502230"]
    assert li["b_weighted"] == pytest.approx(56.686)
    assert li["total"] == pytest.approx(58.51746)
    li_diffs = [m for m in mismatches if m["student_id"] == "202400502230"]
    assert len(li_diffs) == 1 and li_diffs[0]["total_delta"] == pytest.approx(0.21)
    # 马泽宇总分一致，仅因李昕轩原表错误产生名次连带变化。
    ma = by_id["202400502214"]
    assert abs(ma["total"] - 58.3965744444) < 0.0001
    assert {m["student_id"] for m in mismatches} <= {"202400502230", "202400502214"}

    response = await zc_client.get(f"{PREFIX}/alerts", headers=headers, params={
        "academic_year": YEAR, "semester": SEMESTER, "resolved": "false", "limit": 2000,
    })
    alerts = response.json()["data"]
    li_alerts = [a for a in alerts if a["student_id"] == "202400502230"]
    assert any(a["code"] == "MISMATCH" and "b_weighted" in a["message"] for a in li_alerts)
    assert any(a["code"] == "MISMATCH" and "total" in a["message"] for a in li_alerts)

    report = {
        "academic_year": YEAR, "semester": SEMESTER,
        "grades": {"file": grades_path.name, "success": grade_batch["success_rows"]},
        "components": {"file": published_path.name, "success": component_batch["success_rows"]},
        "calculated": result["calculated"], "skipped": result["skipped"],
        "mismatches": mismatches,
        "conclusion": "除李昕轩 b_weighted/total 原表错误及其导致的马泽宇名次变化外，其余总分一致。",
        "alert_codes": sorted({a["code"] for a in alerts}),
    }
    report_path = os.getenv("ZC_REAL_REPORT")
    if report_path:
        Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
