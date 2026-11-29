from pathlib import Path

import pytest

from app.rag.preprocessors import competition_mapper as mapper_module
from app.rag.preprocessors.competition_mapper import CompetitionMapper
from app.services.certificate_service import CertificateService


RULE_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "rules"
    / "05、学科竞赛名称列表.xlsx"
)


@pytest.fixture
def service_with_real_competition_list():
    previous_mapper = mapper_module.competition_mapper
    mapper_module.competition_mapper = CompetitionMapper(str(RULE_FILE))
    try:
        yield CertificateService()
    finally:
        mapper_module.competition_mapper = previous_mapper


def test_computer_design_provincial_third_prize_scores_ten_points(
    service_with_real_competition_list,
):
    result = service_with_real_competition_list.calculate_score(
        "2026年（第19届）中国大学生计算机设计大赛河北省级赛 三等奖"
    )

    assert result["category"] == "A"
    assert result["score"] == 10.0
    assert result["scoring_method"] == "deterministic_competition_rule"
    assert result["competition"]["competition_type"] == "A"
    assert result["competition"]["level"] == "省部级"
    assert result["competition"]["award_level"] == "三等奖"
    assert "中国大学生计算机设计大赛（省赛)" in result["rules"]


def test_computer_design_national_third_prize_scores_twenty_points(
    service_with_real_competition_list,
):
    result = service_with_real_competition_list.calculate_score(
        "中国大学生计算机设计大赛全国总决赛 三等奖"
    )

    assert result["category"] == "A"
    assert result["score"] == 20.0
    assert result["competition"]["level"] == "国家级"
    assert "中国大学生计算机设计大赛（国赛)" in result["rules"]


def test_computer_design_school_third_prize_uses_school_level_score(
    service_with_real_competition_list,
):
    result = service_with_real_competition_list.calculate_score(
        "中国大学生计算机设计大赛校级选拔赛 三等奖"
    )

    assert result["category"] == "A"
    assert result["score"] == 4.0
    assert result["competition"]["level"] == "校级"
    assert result["competition"]["award_level"] == "三等奖"
    assert "证书实际赛段为校级" in result["rules"]


def test_generic_provincial_honor_is_not_treated_as_subject_competition(
    service_with_real_competition_list,
):
    result = service_with_real_competition_list._calculate_competition_score(
        "河北省优秀学生荣誉证书 三等奖"
    )

    assert result is None
