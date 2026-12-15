import pytest


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch):
    """Use a cheap scrypt cost so sign-ins don't dominate test time. Production keeps the default."""
    monkeypatch.setattr("app.auth.SCRYPT_COST", 2 ** 8)
