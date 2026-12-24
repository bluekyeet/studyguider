import pytest


@pytest.fixture(autouse=True)
def no_retry_waits(monkeypatch):
    """A failed model call is asked again after a wait, which tests do not need to sit through."""
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "RETRY_WAITS", (0, 0))
