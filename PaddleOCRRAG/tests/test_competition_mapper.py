from openpyxl import Workbook

from app.rag.preprocessors import competition_mapper as mapper_module
from app.rag.preprocessors.competition_mapper import get_competition_mapper


def _write_competitions(path, names):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["学科竞赛名称列表", None, None, None])
    worksheet.append(["序号", "竞赛名称", "竞赛类别", "获奖竞赛级别"])
    for index, name in enumerate(names, start=1):
        worksheet.append([index, name, "A", "国家级"])
    workbook.save(path)


def test_force_reload_updates_existing_mapper_reference(tmp_path):
    first_file = tmp_path / "first.xlsx"
    second_file = tmp_path / "second.xlsx"
    _write_competitions(first_file, ["竞赛一"])
    _write_competitions(second_file, ["竞赛二", "竞赛三"])

    mapper_module.competition_mapper = None
    original = get_competition_mapper(str(first_file))
    refreshed = get_competition_mapper(str(second_file), force_reload=True)

    assert refreshed is original
    assert [item.standard_name for item in original.get_all_competitions()] == [
        "竞赛二",
        "竞赛三",
    ]
