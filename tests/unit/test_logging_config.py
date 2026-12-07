from loguru import logger

from config import settings
from logging_config import configure_logging


def test_logging_respects_configured_level(monkeypatch, capsys) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(settings, "log_level", "WARNING")
        configure_logging()
        logger.info("suppressed message")
        logger.error("visible message")
        captured = capsys.readouterr().err
        assert "suppressed message" not in captured
        assert "visible message" in captured

    configure_logging()
