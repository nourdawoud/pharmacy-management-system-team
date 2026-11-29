import pytest
from app import create_app
from app import db as db_module
from app.auth import create_admin_user


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_pharmacy.db"
    monkeypatch.setattr(db_module, "DB_PATH", test_db)

    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret-key"})
    create_admin_user("pharmacist_admin", "StrongPass!23", role="admin")

    with app.test_client() as client:
        yield client


def test_unauthenticated_access_redirects_to_login(client):
    res = client.get("/", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]


def test_incorrect_password_rejected(client):
    res = client.post(
        "/login",
        data={"username": "pharmacist_admin", "password": "WrongPassword"},
        follow_redirects=True,
    )
    assert b"Invalid username or password." in res.data
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_successful_login_sets_session_and_role(client):
    res = client.post(
        "/login",
        data={"username": "pharmacist_admin", "password": "StrongPass!23"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Pharmacy Management Dashboard" in res.data
    assert b"No sales recorded today" in res.data
    with client.session_transaction() as sess:
        assert sess["username"] == "pharmacist_admin"
        assert sess["role"] == "admin"


def test_role_persists_across_authenticated_requests(client):
    client.post(
        "/login",
        data={"username": "pharmacist_admin", "password": "StrongPass!23"},
    )
    res = client.get("/")
    assert res.status_code == 200
    assert b"pharmacist_admin" in res.data
    assert b"(admin)" in res.data


def test_logout_is_post_only_and_clears_session(client):
    client.post(
        "/login",
        data={"username": "pharmacist_admin", "password": "StrongPass!23"},
    )

    get_res = client.get("/logout")
    assert get_res.status_code == 405

    post_res = client.post("/logout", follow_redirects=False)
    assert post_res.status_code == 302
    assert "/login" in post_res.headers["Location"]

    with client.session_transaction() as sess:
        assert "user_id" not in sess
        assert "username" not in sess
        assert "role" not in sess

    protected_res = client.get("/", follow_redirects=False)
    assert protected_res.status_code == 302
    assert "/login" in protected_res.headers["Location"]


def test_missing_secret_key_fails_outside_dev_and_testing(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    monkeypatch.delenv("FLASK_ENV", raising=False)

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()