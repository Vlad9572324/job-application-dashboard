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

def test_relogin_releases_activate_lock_before_save_and_syncs_outside_lock(monkeypatch):
    from app.state import AccountState

    session = {"user_id": "u", "resume_hash": "r2", "mode": "web"}
    state = AccountState({"name": "Test", "short": "T", "color": "yellow", "resume_hash": "r2", "mode": "web", "urls": []})
    lock_free_during_save = []

    def save(value, **kw):
        acquired = bot._activate_lock.acquire(blocking=False)
        lock_free_during_save.append(acquired)
        if acquired:
            bot._activate_lock.release()

    monkeypatch.setattr(bot, "temp_sessions", [session])
    monkeypatch.setattr(bot, "temp_states", {0: state})
    monkeypatch.setattr("app.storage.save_browser_sessions", save)

    upsert_browser_sessions({"hhtoken": "fresh", "_xsrf": "csrf"}, {"id": "u"}, [{"id": "r2"}])

    assert lock_free_during_save == [True]
    assert state.acc["cookies"] == {"hhtoken": "fresh", "_xsrf": "csrf"}
    assert state.acc["mode"] == "mobile"


def test_relogin_save_failure_rolls_back_session_and_leaves_worker_untouched(monkeypatch):
    import pytest
    from app.state import AccountState

    session = {"user_id": "u", "resume_hash": "r2", "mode": "web", "cookies": {"hhtoken": "old"}}
    state = AccountState({"name": "Test", "short": "T", "color": "yellow", "resume_hash": "r2",
                          "mode": "web", "cookies": {"hhtoken": "old"}, "urls": []})
    state.cookies_expired = True
    monkeypatch.setattr(bot, "temp_sessions", [session])
    monkeypatch.setattr(bot, "temp_states", {0: state})
    monkeypatch.setattr("app.storage.save_browser_sessions", lambda value, **kw: (_ for _ in ()).throw(OSError("disk full")))

    with pytest.raises(OSError):
        upsert_browser_sessions({"hhtoken": "new", "_xsrf": "x"}, {"id": "u"}, [{"id": "r2"}])

    assert session["mode"] == "web"
    assert session["cookies"] == {"hhtoken": "old"}
    assert state.acc["mode"] == "web"
    assert state.acc["cookies"] == {"hhtoken": "old"}
    assert state.cookies_expired is True


def test_relogin_skips_deleted_worker_and_serializes_concurrent_commits(monkeypatch):
    import threading
    from app.state import AccountState

    session = {"user_id": "u", "resume_hash": "r2", "mode": "web"}
    state = AccountState({"name": "Test", "short": "T", "color": "yellow", "resume_hash": "r2", "mode": "web", "urls": []})
    first_entered = threading.Event()
    allow_first = threading.Event()
    saved_tokens = []

    def save(value, **kw):
        tok = value[0]["cookies"]["hhtoken"]
        if tok == "first":
            first_entered.set()
            assert allow_first.wait(5)
        saved_tokens.append(tok)

    monkeypatch.setattr(bot, "temp_sessions", [session])
    monkeypatch.setattr(bot, "temp_states", {0: state})
    monkeypatch.setattr("app.storage.save_browser_sessions", save)

    t1 = threading.Thread(target=upsert_browser_sessions,
                          args=({"hhtoken": "first", "_xsrf": "1"}, {"id": "u"}, [{"id": "r2"}]))
    t2 = threading.Thread(target=upsert_browser_sessions,
                          args=({"hhtoken": "second", "_xsrf": "2"}, {"id": "u"}, [{"id": "r2"}]))
    t1.start()
    assert first_entered.wait(5)
    t2.start()
    allow_first.set()
    t1.join(5)
    t2.join(5)
    assert not t1.is_alive() and not t2.is_alive()
    assert saved_tokens == ["first", "second"]
    assert state.acc["cookies"]["hhtoken"] == "second"

    state._deleted = True
    upsert_browser_sessions({"hhtoken": "third", "_xsrf": "3"}, {"id": "u"}, [{"id": "r2"}])
    assert state.acc["cookies"]["hhtoken"] == "second"
