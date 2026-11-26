"""SYS-T16: structured logging must not raise and must carry the logger name and level."""

from shared.utils.logging import get_logger


def test_info_and_error_calls_do_not_raise_and_carry_name(capfd):
    log = get_logger("vcos.test")
    log.info("unit_event", answer=42)
    log.error("unit_error", reason="x")
    out = capfd.readouterr().out
    assert "unit_event" in out and "unit_error" in out
    assert "vcos.test" in out
    assert "42" in out


def test_exception_logging_does_not_raise(capfd):
    log = get_logger("vcos.test")
    try:
        raise ValueError("boom")
    except ValueError:
        log.exception("unit_exception")
    assert "unit_exception" in capfd.readouterr().out
