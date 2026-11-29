from app.services.database_tortoise import DatabaseService
from app.services.ocr_service import OCRService


def test_certificate_database_fields_are_bounded():
    long_value = "证书标题" * 100

    assert len(DatabaseService._fit_certificate_text(long_value, 255, "title")) == 255
    assert DatabaseService._fit_certificate_text("省级", 50, "level") == "省级"
    assert DatabaseService._fit_certificate_text(None, 255, "title") is None


def test_certificate_title_pattern_does_not_consume_full_ocr_text():
    service = OCRService()
    info = service.extract_certificate_info(
        image_path="",
        ocr_results=[
            {"text": "前置识别内容", "score": 0.9},
            {"text": "荣获 三等奖", "score": 0.95},
            {"text": "后续识别内容 证书", "score": 0.9},
        ]
    )

    assert info["title"] == "三等奖"
    assert len(info["title"]) <= 80
