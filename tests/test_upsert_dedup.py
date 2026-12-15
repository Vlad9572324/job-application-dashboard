from app.mobile_auth import upsert_browser_sessions
from app.instances import bot


def test_otp_three_resumes_creates_one_session(monkeypatch):
    saved = []
    monkeypatch.setattr(bot, "temp_sessions", [])
    monkeypatch.setattr("app.storage.load_browser_sessions", lambda: [])
    monkeypatch.setattr("app.storage.save_browser_sessions", lambda value, **kw: saved.append(value))
    count = upsert_browser_sessions(
        {"hhtoken": "token", "_xsrf": "csrf"},
        {"id": "user-7", "first_name": "Ada"},
        [{"id": f"r{i}", "title": f"Resume {i}"} for i in range(3)],
    )
    assert count == 1
    assert len(saved[-1]) == 1
    assert saved[-1][0]["user_id"] == "user-7"
    assert saved[-1][0]["resume_hash"] == "r0"
    assert [r["hash"] for r in saved[-1][0]["all_resumes"]] == ["r0", "r1", "r2"]
    assert saved[-1][0]["device_identity"]["device_uuid"]


def test_relogin_preserves_active_resume_and_device_identity(monkeypatch):
    identity = {"device_uuid": "8f42e879-43c7-4d86-a671-31ea36ed924b", "model": "Pixel 8",
                "android_release": "14", "app_version_name": "26.28.1"}
    sessions = [{"user_id": "u", "resume_hash": "r2", "all_resumes": [{"hash": "r2", "title": "Two"}],
                 "device_identity": identity}]
    saved = []
    monkeypatch.setattr(bot, "temp_sessions", sessions)
    monkeypatch.setattr("app.storage.load_browser_sessions", lambda: sessions)
    monkeypatch.setattr("app.storage.save_browser_sessions", lambda value, **kw: saved.append(value))
    upsert_browser_sessions({"hhtoken": "t", "_xsrf": "x"}, {"id": "u"},
                            [{"id": "r1", "title": "One"}, {"id": "r2", "title": "Two"}])
    assert len(saved[-1]) == 1
    assert saved[-1][0]["resume_hash"] == "r2"
    assert saved[-1][0]["device_identity"] == identity


def test_relogin_syncs_active_worker_without_releasing_auth_pause(monkeypatch):
    from app.state import AccountState

    session = {"user_id": "u", "resume_hash": "r2", "mode": "web"}
    state = AccountState({"name": "Test", "short": "T", "color": "yellow", "resume_hash": "r2", "mode": "web", "urls": []})
    state.paused = True
    state.paused_reason = "auth"
    state.cookies_expired = True
    monkeypatch.setattr(bot, "temp_sessions", [session])
    monkeypatch.setattr(bot, "temp_states", {0: state})
    monkeypatch.setattr("app.storage.save_browser_sessions", lambda value, **kw: None)

    upsert_browser_sessions({"hhtoken": "test", "_xsrf": "test"}, {"id": "u"}, [{"id": "r2"}])

    assert state.acc["mode"] == "mobile"
    assert state.acc["user_id"] == "u"
    assert state.acc["resume_hash"] == "r2"
    assert state.acc["cookies"] == session["cookies"]
    assert state.use_oauth and state.acc["use_oauth"]
    assert not state.cookies_expired
    assert state.paused and state.paused_reason == "auth"
