"""Cached country hierarchy from HH's public areas directory."""

import threading
import time

from app.hh_http import PinnedEgressSession
from app.user_agent import webview_user_agent


_URL = "https://api.hh.ru/areas"
_TTL_SECONDS = 24 * 60 * 60
_LOCK = threading.Lock()
_INFLIGHT: threading.Event | None = None
_CACHE = {"expires": 0.0, "countries": [], "country_by_area": {}}


def _walk(node, country_id, mapping):
    node_id = str(node.get("id") or "")
    if node_id:
        mapping[node_id] = country_id
    for child in node.get("areas") or []:
        if isinstance(child, dict):
            _walk(child, country_id, mapping)


def _fetch_directory():
    with PinnedEgressSession() as session:
        response = session.get(
            _URL,
            headers={"User-Agent": webview_user_agent()},
            timeout=15,
        )
        response.raise_for_status()
        roots = response.json()
    if not isinstance(roots, list):
        raise ValueError("HH areas response is not a list")
    countries, mapping = [], {}
    for root in roots:
        if not isinstance(root, dict) or not root.get("id") or not root.get("name"):
            continue
        country_id = str(root["id"])
        countries.append({"id": country_id, "name": str(root["name"])})
        _walk(root, country_id, mapping)
    countries.sort(key=lambda item: item["name"].casefold())
    return countries, mapping


def area_directory():
    """Return HH countries and a descendant-area to country-ID lookup."""
    global _INFLIGHT
    while True:
        now = time.monotonic()
        with _LOCK:
            if _CACHE["countries"] and _CACHE["expires"] > now:
                return _CACHE["countries"], _CACHE["country_by_area"]
            wait_event = _INFLIGHT
            if wait_event is None:
                wait_event = threading.Event()
                _INFLIGHT = wait_event
                owner = True
            else:
                owner = False
        if not owner:
            wait_event.wait(timeout=20)
            with _LOCK:
                if _CACHE["countries"] and _CACHE["expires"] > time.monotonic():
                    return _CACHE["countries"], _CACHE["country_by_area"]
                if _CACHE["countries"]:
                    return _CACHE["countries"], _CACHE["country_by_area"]
            continue
        try:
            countries, mapping = _fetch_directory()
            with _LOCK:
                _CACHE.update(
                    expires=time.monotonic() + _TTL_SECONDS,
                    countries=countries,
                    country_by_area=mapping,
                )
            return countries, mapping
        except Exception:
            with _LOCK:
                if _CACHE["countries"]:
                    return _CACHE["countries"], _CACHE["country_by_area"]
            raise
        finally:
            with _LOCK:
                if _INFLIGHT is wait_event:
                    _INFLIGHT = None
            wait_event.set()


def cached_country_for_area(area_id):
    """Pure in-memory lookup for hot-path guards; never performs network I/O."""
    if not area_id:
        return ""
    with _LOCK:
        return _CACHE["country_by_area"].get(str(area_id), "")


def country_for_area(area_id):
    """Resolve a city/region ID returned by a vacancy to its HH country ID."""
    if not area_id:
        return ""
    _, mapping = area_directory()
    return mapping.get(str(area_id), "")
