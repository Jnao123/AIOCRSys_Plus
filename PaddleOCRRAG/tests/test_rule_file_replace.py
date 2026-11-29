from app.api.vector_db_routes import files_have_same_content


def test_files_have_same_content(tmp_path):
    first = tmp_path / "first.docx"
    second = tmp_path / "second.docx"
    first.write_bytes(b"same rule")
    second.write_bytes(b"same rule")

    assert files_have_same_content(first, second) is True

    second.write_bytes(b"updated rule")
    assert files_have_same_content(first, second) is False
