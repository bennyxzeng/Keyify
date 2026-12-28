import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

import hotkey_manager
import login
import spotify_client
from config import DEFAULT_CONFIG


@pytest.fixture
def messages():
    return []


@pytest.fixture
def controller(spotify, save_login, messages):
    save_login()
    return spotify_client.SpotifyController(login.build_auth_manager("id"), messages.append)


@pytest.mark.parametrize("action, method, path", [
    ("next_track", "POST", "next"),
    ("previous_track", "POST", "previous"),
    ("play_pause", "PUT", "pause"),
])
def test_actions_target_this_computer_not_the_active_phone(
    controller, spotify, action, method, path
):
    assert getattr(controller, action)() is True
    assert spotify.calls == [(method, path, {"device_id": ["pc"]})]


def test_play_pause_resumes_when_paused(controller, spotify):
    spotify.playback["is_playing"] = False
    controller.play_pause()
    assert spotify.calls[0][1] == "play"


@pytest.mark.parametrize("action, start, expected", [
    ("volume_up", 50, "55"), ("volume_up", 98, "100"),
    ("volume_down", 50, "45"), ("volume_down", 3, "0"),
])
def test_volume_steps_stay_between_0_and_100(controller, spotify, action, start, expected):
    spotify.playback["device"]["volume_percent"] = start
    assert getattr(controller, action)() is True
    assert spotify.calls[0][2]["volume_percent"] == [expected]


def test_volume_at_the_limit_sends_nothing(controller, spotify):
    spotify.playback["device"]["volume_percent"] = 100
    assert controller.volume_up() is False
    assert spotify.calls == []


def test_shuffle_and_repeat_toggle(controller, spotify):
    controller.toggle_shuffle()
    controller.toggle_repeat()
    spotify.playback["repeat_state"] = "context"
    controller.toggle_repeat()
    assert [call[2]["state"] for call in spotify.calls] == [["true"], ["context"], ["off"]]


def test_no_computer_device(controller, spotify, messages):
    spotify.devices = spotify.devices[:1]
    assert controller.next_track() is False
    assert messages == ["No Spotify device detected. Please open Spotify."]


def test_held_key_is_rate_limited(controller, spotify, monkeypatch):
    monkeypatch.setattr(spotify_client, "MIN_INTERVAL_SECONDS", 60)
    monkeypatch.setattr(spotify_client, "_last_call_times", {})
    assert controller.next_track() is True
    assert controller.next_track() is False
    assert len(spotify.calls) == 1


ACTIONS = list(DEFAULT_CONFIG["keybinds"])


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("failure, expected", [
    (requests.ConnectionError(), "Check your internet"),
    (requests.Timeout(), "Check your internet"),
    ((429, {"error": {"message": "slow"}}), "rate limit"),
    ((503, {"error": {"message": "down"}}), "servers are unavailable"),
    (RuntimeError("surprise"), "Unexpected error: surprise"),
])
def test_every_failure_becomes_one_message(
    controller, spotify, messages, action, failure, expected
):
    spotify.failure = failure
    assert getattr(controller, action)() is False
    assert len(messages) == 1
    assert expected in messages[0]


@pytest.mark.parametrize("action", ["toggle_shuffle", "toggle_repeat"])
def test_restricted_content_has_its_own_message(controller, spotify, messages, action):
    spotify.failure = (403, {"error": {"message": "Player command failed: Restriction violated"}})
    getattr(controller, action)()
    assert "currently unavailable for this content" in messages[0]


def test_revoked_login_asks_the_user_to_log_in(spotify, save_login, messages):
    save_login(expires_at=0)
    spotify.token_failure = (400, {"error": "invalid_grant"})
    controller = spotify_client.SpotifyController(login.build_auth_manager("id"), messages.append)
    controller.next_track()
    assert "login has expired" in messages[0]


def test_an_error_inside_a_hotkey_does_not_reach_the_listener(hotkeys):
    class Broken:
        def __getattr__(self, name):
            def action():
                raise RuntimeError("boom")
            return action

    hotkey_manager.register_all(DEFAULT_CONFIG, Broken())
    assert len(hotkeys.registered) == len(ACTIONS)
    for press in hotkeys.registered.values():
        press()  # Must not raise.


def test_rate_limit_is_reported_without_waiting(messages, monkeypatch):
    """Uses a real server, because the waiting happens below FakeSpotify's level."""
    class RateLimited(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(429)
            self.send_header("Retry-After", "5")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    class SavedLogin:
        def get_access_token(self, as_dict=False):
            return "access"

    monkeypatch.setattr(spotify_client, "_last_call_times", {})
    with HTTPServer(("127.0.0.1", 0), RateLimited) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        controller = spotify_client.SpotifyController(SavedLogin(), messages.append)
        controller.sp.prefix = f"http://127.0.0.1:{server.server_port}/"
        started = time.monotonic()
        controller.next_track()
        server.shutdown()
    assert time.monotonic() - started < 4
    assert "rate limit" in messages[0]
