from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api import teacher
from app.core.app_factory import create_app


def test_frontend_service_routes_are_registered():
    app = create_app()
    # FastAPI 0.141 的 app.routes 含延迟展开的 _IncludedRouter；
    # OpenAPI 是框架统一展开后的完整路由清单，更适合接口契约校验。
    schema = app.openapi()
    registered = {
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        for method in operations
        if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}
    }

    expected = {
        ("GET", "/api/v1/teacher/students/export"),
        ("GET", "/api/v1/teacher/classes/stats"),
        ("GET", "/api/v1/teacher/classes/ranking"),
        ("GET", "/api/v1/teacher/classes/ranking/export"),
        ("PUT", "/api/v1/admin/users/{user_id}"),
        ("GET", "/api/v1/file/download/result/{file_id}"),
        ("POST", "/api/v1/admin/vector-db/reindex"),
        ("POST", "/api/v1/logs"),
        ("GET", "/api/v1/logs/health"),
    }
    assert expected <= registered

    # 静态导出路径必须先于 /students/{student_id} 注册，避免被动态路由截获。
    path_order = list(schema["paths"])
    assert path_order.index("/api/v1/teacher/students/export") < path_order.index(
        "/api/v1/teacher/students/{student_id}"
    )


@pytest.mark.asyncio
async def test_teacher_ranking_response_matches_frontend_fields():
    score = SimpleNamespace(
        student_id="20260001",
        student_name="测试学生",
        class_name="计科一班",
        total_score=88.0,
        arithmetic_average=86.5,
        weighted_average=87.2,
        average_gpa=3.6,
        pass_rate=1.0,
        course_count=8,
        failed_course_count=0,
    )
    db_service = SimpleNamespace(get_academic_scores=AsyncMock(return_value=[score]))

    result = await teacher.get_class_ranking(
        class_name="计科一班",
        semester="1",
        academic_year="2025-2026",
        limit=20,
        offset=0,
        current_user=SimpleNamespace(username="teacher"),
        db_service=db_service,
    )

    assert result["total_students"] == 1
    assert result["rankings"] == [{
        "rank": 1,
        "student_id": "20260001",
        "student_name": "测试学生",
        "class_name": "计科一班",
        "total_score": 88.0,
        "arithmetic_average": 86.5,
        "weighted_average": 87.2,
        "average_gpa": 3.6,
        "pass_rate": 1.0,
        "course_count": 8,
        "failed_course_count": 0,
    }]
