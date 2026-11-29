from app.services.certificate_service import CertificateClassificationService


def test_exact_competition_rule_uses_current_a_class_rubric():
    service = CertificateClassificationService.__new__(
        CertificateClassificationService
    )
    rule = {
        "category": "学科竞赛",
        "content": "A类省部级三等奖加10分。",
        "metadata": {
            "standard_name": "中国大学生计算机设计大赛（省赛)",
            "score": 10,
        },
    }

    rubric = service._generate_scoring_rubric("A", 10.0, [rule])

    assert rubric["score_range"]["max"] == 40.0
    assert rubric["current_score"]["percentage"] == 25.0
    assert rubric["scoring_criteria"][1] == {
        "level": "省部级",
        "特等奖": 25.0,
        "一等奖": 20.0,
        "二等奖": 15.0,
        "三等奖": 10.0,
    }
    assert rubric["matched_rules"][0]["rule_score"] == 10
