from app import hh_areas


def test_area_directory_maps_nested_areas_to_country(monkeypatch):
    payload = [{"id": "155", "name": "Serbia", "areas": [
        {"id": "1", "name": "Belgrade", "areas": []},
    ]}]

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return payload

    monkeypatch.setattr(hh_areas.PinnedEgressSession, "get", lambda *args, **kwargs: Response())
    monkeypatch.setattr(hh_areas, "_CACHE", {"expires": 0.0, "countries": [], "country_by_area": {}})

    countries, mapping = hh_areas.area_directory()

    assert countries == [{"id": "155", "name": "Serbia"}]
    assert mapping["1"] == "155"

def test_area_directory_single_flight_does_not_hold_lock_during_http(monkeypatch):
    import threading

    entered = threading.Event()
    release = threading.Event()
    calls = []
    lock_free = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"id": "155", "name": "Serbia", "areas": [{"id": "1", "name": "Belgrade", "areas": []}]}]

    def fake_get(self, url, **kwargs):
        calls.append(kwargs.get("headers", {}))
        acquired = hh_areas._LOCK.acquire(blocking=False)
        lock_free.append(acquired)
        if acquired:
            hh_areas._LOCK.release()
        entered.set()
        assert release.wait(5)
        return Response()

    monkeypatch.setattr(hh_areas.PinnedEgressSession, "get", fake_get)
    monkeypatch.setattr(hh_areas, "_CACHE", {"expires": 0.0, "countries": [], "country_by_area": {}})
    monkeypatch.setattr(hh_areas, "_INFLIGHT", None)

    results = []
    t1 = threading.Thread(target=lambda: results.append(hh_areas.area_directory()))
    t2 = threading.Thread(target=lambda: results.append(hh_areas.area_directory()))
    t1.start()
    assert entered.wait(5)
    t2.start()
    release.set()
    t1.join(5)
    t2.join(5)

    assert len(calls) == 1
    assert calls[0].get("User-Agent") != "hh-clicker"
    assert lock_free == [True]
    assert len(results) == 2
    assert hh_areas.cached_country_for_area("1") == "155"


def test_area_directory_returns_stale_cache_on_refresh_error(monkeypatch):
    stale_countries = [{"id": "155", "name": "Serbia"}]
    stale_map = {"1": "155", "155": "155"}
    monkeypatch.setattr(
        hh_areas,
        "_CACHE",
        {"expires": 0.0, "countries": stale_countries, "country_by_area": stale_map},
    )
    monkeypatch.setattr(hh_areas, "_INFLIGHT", None)
    monkeypatch.setattr(
        hh_areas.PinnedEgressSession,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("dns timeout")),
    )

    countries, mapping = hh_areas.area_directory()
    assert countries == stale_countries
    assert mapping == stale_map
