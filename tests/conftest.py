"""
conftest.py — Lets the tests run on any OS, without touching the real machine.

Keyify's hotkey and registry modules only exist on Windows. Both are replaced
with fakes everywhere (including on Windows), so running the tests never
registers real hotkeys or edits the real registry.
"""

import base64
import hashlib
import json
import sys
import types
from urllib.parse import parse_qs, urlparse

import pytest
import requests


class FakeRegistry(types.ModuleType):
    """In-memory stand-in for the parts of winreg that startup.py uses."""

    HKEY_CURRENT_USER = "HKCU"
    KEY_SET_VALUE = 1
    KEY_READ = 2
    REG_SZ = 1

    def __init__(self):
        super().__init__("winreg")
        self.values = {}

    def OpenKey(self, *args):
        return "key"

    def CloseKey(self, key):
        pass

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values[name] = value

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


class FakeHotkeys(types.ModuleType):
    """Records registered hotkeys so tests can 'press' them."""

    def __init__(self):
        super().__init__("global_hotkeys")
        self.registered = {}
        self.running = False

    def register_hotkey(self, binding, on_press, on_release):
        if binding in self.registered:
            raise Exception(f"The hotkey [{binding}] is already registered.")
        self.registered[binding] = on_press

    def start_checking_hotkeys(self):
        self.running = True

    def stop_checking_hotkeys(self):
        self.running = False

    def clear_hotkeys(self):
        self.running = False
        self.registered.clear()


_registry = FakeRegistry()
_hotkeys = FakeHotkeys()
sys.modules["winreg"] = _registry
sys.modules["global_hotkeys"] = _hotkeys


@pytest.fixture
def registry():
    _registry.values.clear()
    return _registry


@pytest.fixture
def hotkeys():
    _hotkeys.clear_hotkeys()
    return _hotkeys


class FakeSpotify:
    """
    Answers the web requests Spotipy makes, including Spotify's PKCE check.
    Set `failure` to an exception, or to (status, json), to make requests fail.
    """

    def __init__(self):
        self.failure = None
        self.token_failure = None
        self.devices = [
            {"id": "phone", "type": "Smartphone", "is_active": True},
            {"id": "pc", "type": "Computer", "is_active": False},
        ]
        self.playback = {
            "is_playing": True,
            "shuffle_state": False,
            "repeat_state": "off",
            "device": {"volume_percent": 50},
        }
        self.challenge = None
        self.calls = []

    def approve_login(self, authorize_url):
        """Plays the user's part: 'log in', then follow the redirect to Keyify."""
        query = {k: v[0] for k, v in parse_qs(urlparse(authorize_url).query).items()}
        assert query["code_challenge_method"] == "S256"
        self.challenge = query["code_challenge"]
        return query

    def request(self, session, method, url, **kwargs):
        parsed = urlparse(url)
        if parsed.path == "/api/token":
            return self._token(kwargs["data"])
        if isinstance(self.failure, Exception):
            raise self.failure
        if self.failure:
            return self._response(url, *self.failure)
        path = parsed.path.removeprefix("/v1/")
        if method == "GET":
            body = {
                "me/": {"id": "user"},
                "me/player/devices": {"devices": self.devices},
                "me/player": self.playback,
            }[path]
            return self._response(url, 200, body)
        self.calls.append((method, path.removeprefix("me/player/"), parse_qs(parsed.query)))
        return self._response(url, 204, None)

    def _token(self, data):
        url = "https://accounts.spotify.com/api/token"
        assert "client_secret" not in data
        if isinstance(self.token_failure, Exception):
            raise self.token_failure
        if self.token_failure:
            return self._response(url, *self.token_failure)
        if data["grant_type"] == "authorization_code":
            digest = hashlib.sha256(data["code_verifier"].encode()).digest()
            if base64.urlsafe_b64encode(digest).decode().rstrip("=") != self.challenge:
                return self._response(url, 400, {"error": "invalid_grant"})
        return self._response(url, 200, {
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_in": 3600,
            "scope": "user-modify-playback-state user-read-playback-state",
        })

    @staticmethod
    def _response(url, status, body):
        response = requests.Response()
        response.status_code = status
        response.url = url
        response._content = b"" if body is None else json.dumps(body).encode()
        return response


@pytest.fixture
def spotify(monkeypatch, tmp_path):
    import login
    import spotify_client

    fake = FakeSpotify()
    monkeypatch.setattr(requests.Session, "request", lambda *a, **k: fake.request(*a, **k))
    monkeypatch.setattr(login, "APPDATA_DIR", str(tmp_path))
    monkeypatch.setattr(spotify_client, "MIN_INTERVAL_SECONDS", 0)
    return fake


@pytest.fixture
def save_login(spotify):
    """Stores a saved login, as if the user had logged in before."""
    import login

    def save(client_id="id", expires_at=9999999999):
        login.build_auth_manager(client_id).cache_handler.save_token_to_cache({
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_at": expires_at,
            "scope": login.SCOPES,
        })
    return save
