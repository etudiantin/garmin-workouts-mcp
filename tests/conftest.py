import pytest


@pytest.fixture(autouse=True)
def _isolated_coach_db(tmp_path, monkeypatch):
    """Keep every test away from the real training log in the user's home folder."""
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "coach.db"))
