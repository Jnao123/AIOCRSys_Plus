#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综测细则纯函数测试：不依赖数据库、OCR 或网络。"""
import pytest

from app.services import zc_rules as z


def test_weights_and_formula():
    result = z.compute_student(20, 5, 0, 90, 10, 5, 6, 4)
    assert result["a_total"] == 25
    assert result["a_weighted"] == 5.0
    assert result["b"] == 90
    assert result["b_weighted"] == 63.0
    assert result["c_total"] == 25
    assert result["c_weighted"] == 2.5
    assert result["total"] == 70.5


@pytest.mark.parametrize("cat,value,expected", [
    ("A1", 40, 30), ("A2", 90, 70),
    ("C1", 55, 40), ("C2", 30, 20),
    ("C3", 30, 20), ("C4", 30, 20),
])
def test_category_caps(cat, value, expected):
    assert z.cap(cat, value) == expected


def test_a_floor_and_a3_not_capped_like_positive_categories():
    result = z.compute_student(20, 2, 30, 80, 0, 0, 0, 0)
    assert result["a_total"] == 0
    assert result["a_weighted"] == 0
    assert result["a3"] == 30


def test_b_is_bounded_and_missing_is_zero_for_pure_calculation():
    assert z.compute_student(20, 0, 0, 120, 0, 0, 0, 0)["b"] == 100
    assert z.compute_student(20, 0, 0, -2, 0, 0, 0, 0)["b"] == 0
    missing = z.validate_result({}, {"b": 0})
    assert any(a["code"] == "B_MISSING" and a["level"] == "error" for a in missing)


def test_rank_by_total_then_b_and_ties_share_rank():
    rows = [
        {"name": "a", "total": 80, "b": 70},
        {"name": "b", "total": 82, "b": 60},
        {"name": "c", "total": 80, "b": 75},
        {"name": "d", "total": 80, "b": 75},
    ]
    ordered = z.rank_students(rows)
    assert [r["name"] for r in ordered] == ["b", "c", "d", "a"]
    assert [r["ranking"] for r in ordered] == [1, 2, 2, 4]


def test_fixed_per_range_award_and_rank_rules():
    assert z.score_rule_item("A1_BLOOD_DONATION") == 1
    assert z.score_rule_item("A3_ABSENT_CLASS", count=4) == 2
    assert z.score_rule_item("C3_ART_SCHOOL", award="一等奖") == 4
    # 官方细则：体测良好每学年一次（同组取最高）、方队每人 1 分、见义勇为 5-10 分、日常表现扣 5-10 分
    assert z.score_rule_item("C2_FITNESS_GOOD") == 2
    assert z.RULE_ITEMS["C2_FITNESS_GOOD"].get("group") == "C2_FITNESS"
    assert z.score_rule_item("C2_PHALANX") == 1
    assert z.score_rule_item("A2_GOOD_DEED", value=8) == 8
    assert z.score_rule_item("A3_DAILY_BEHAVIOR", value=5) == 5
    assert z.RULE_ITEMS["A2_HONOR_SCHOOL"].get("group") == "A2_HONOR"
    assert "C2_SCHOOL_GAME_RANK" not in z.RULE_ITEMS
    assert "A3_PE_LATE" not in z.RULE_ITEMS
    assert z.score_rule_item("C2_PROVINCE", value=12) == 12
    with pytest.raises(ValueError):
        z.score_rule_item("C2_PROVINCE", value=99)
    with pytest.raises(ValueError):
        z.score_rule_item("C3_ART_SCHOOL", award="特等奖")
    with pytest.raises(ValueError):
        z.score_rule_item("NOT_A_RULE")


def test_second_classroom_a1_base_formula():
    # 细则：(第二课堂平均分 × 80) × 0.2，满分 20 分
    assert z.second_classroom_base(1.0) == 16
    assert z.second_classroom_base(1.5) == 20
    with pytest.raises(ValueError):
        z.second_classroom_base(-1)


def test_c1_competition_paper_project_and_author_ratio():
    assert z.c1_competition_score("A", "国家级", "特等奖") == 40
    assert z.c1_competition_score("A", "国家级", "一等奖", order=2) == 18
    assert z.c1_competition_score("B", "省级", "二等奖", order=4) == 1.0
    # 四舍五入取整：25×30%=7.5→8，25×10%=2.5→3
    assert z.c1_competition_score("B", "国家级", "一等奖", order=3) == 8
    assert z.c1_competition_score("B", "国家级", "一等奖", order=4) == 3
    assert z.c1_paper_score("A&HCI、SCI、SSCI和EI期刊论文", order=1) == 40
    assert z.c1_paper_score("A&HCI、SCI、SSCI和EI期刊论文", order=3) == 12
    # 第 4 作者起按第一作者 10%
    assert z.c1_paper_score("A&HCI、SCI、SSCI和EI期刊论文", order=4) == 4
    assert z.c1_paper_score("核心期刊中发表文学艺术作品", order=1) == 20
    # 兼容旧键名但普通期刊不再作为独立规范条目
    assert z.c1_paper_score("SCI/EI论文或发明专利", order=1) == 40
    assert "实用新型专利、外观设计专利、软件著作权" in z.C1_PAPER_TABLE
    assert "核心期刊或文艺作品" not in z.C1_PAPER_TABLE
    assert z.c1_project_score("省级", order=2) == 6
    with pytest.raises(ValueError):
        z.c1_competition_score("A", "校级", "特等奖")
    with pytest.raises(ValueError):
        z.author_ratio(0)
    with pytest.raises(ValueError):
        z.c1_paper_score("不存在的类型")


def test_aggregate_same_group_max_and_activity_accumulation():
    items = [
        {"score": 5, "group": "A2_CADRE"},
        {"score": 8, "group": "A2_CADRE"},
        {"score": 2},
        {"score": 0.5, "group": "C3_SCHOOL_ACT", "accumulate": True, "sub_cap": 10},
        {"score": 0.5, "group": "C3_SCHOOL_ACT", "accumulate": True, "sub_cap": 10},
    ]
    assert z.aggregate_category(items) == 11


def test_activity_sub_cap_and_duplicate_accumulation():
    items = [
        {"score": 0.5, "group": "C3_COLLEGE_ACT", "accumulate": True, "sub_cap": 4}
        for _ in range(20)
    ]
    assert z.aggregate_category(items) == 4
    rule = z.RULE_ITEMS["C3_SCHOOL_ACTIVITY"]
    assert rule["sub_cap"] == 10
    assert "group" not in rule


def test_validate_result_flags_over_cap_and_human_mismatch():
    raw = {"a1": 35, "a2": 0, "a3": 0, "b": 80.98, "b_weighted": 56.476,
           "a_total": 20, "c_total": 0, "total": 58.30746}
    computed = z.compute_student(20, 0, 0, 80.98, 0, 0, 0, 0)
    alerts = z.validate_result(raw, computed, tol=0.01)
    codes = {a["code"] for a in alerts}
    assert "OVER_CAP" in codes
    assert next(a for a in alerts if a["code"] == "OVER_CAP")["field_key"] == "a1"
    mismatches = [a for a in alerts if a["code"] == "MISMATCH"]
    assert any("b_weighted" in a["message"] for a in mismatches)


def test_rules_as_dict_contains_frontend_tables():
    rules = z.rules_as_dict()
    assert rules["weights"] == {"A": 0.2, "B": 0.7, "C": 0.1}
    assert rules["publicity_days"] == 3
    assert "A2_HONOR_SCHOOL" in rules["items"]
    assert rules["c1_competition"]["A"]["国家级"]["一等奖"] == 30
