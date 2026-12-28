import queue

import pytest
import requests

import connection as connection_module
import login
from connection import SpotifyConnection


class Events:
    """Collects callbacks; get() waits for the background thread."""

    def __init__(self):
        self.queue = queue.Queue()

    def record(self, name):
        return lambda *args: self.queue.put((name, *args))

    def get(self):
        return self.queue.get(timeout=10)


@pytest.fixture
def events():
    return Events()


@pytest.fixture
def connection(spotify, events, monkeypatch):
    monkeypatch.setattr(connection_module, "FIRST_RETRY_SECONDS", 0.02)
    return SpotifyConnection(
        events.record("notify"), events.record("connected"),
        events.record("disconnected"), events.record("login needed"),
    )


def forbid_browser(monkeypatch):
    def log_in(auth, cancelled):
        raise AssertionError("opened the browser")
    monkeypatch.setattr(login, "log_in", log_in)


def test_launch_uses_the_saved_login(connection, events, save_login, monkeypatch):
    forbid_browser(monkeypatch)
    save_login()
    connection.start("id")
    assert events.get() == ("connected", connection.controller)


def test_launch_without_internet_connects_once_it_returns(
    connection, events, spotify, save_login
):
    save_login()
    attempts = []
    original = spotify.request

    def flaky(*args, **kwargs):
        attempts.append(1)
        if len(attempts) < 4:
            raise requests.ConnectionError()
        return original(*args, **kwargs)

    spotify.request = flaky
    connection.start("id")
    assert events.get()[0] == "connected"  # And no error messages before it.
    assert len(attempts) == 4


def test_launch_offline_with_an_expired_token_also_retries(
    connection, events, spotify, save_login
):
    save_login(expires_at=0)
    spotify.token_failure = requests.ConnectionError()
    connection.start("id")
    with pytest.raises(queue.Empty):
        events.queue.get(timeout=0.2)
    spotify.token_failure = None
    assert events.get()[0] == "connected"


def test_launch_without_a_saved_login_asks_instead_of_opening_the_browser(
    connection, events, monkeypatch
):
    forbid_browser(monkeypatch)
    connection.start("id")
    assert events.get() == ("login needed",)


def test_launch_with_a_revoked_login_asks_for_login(connection, events, spotify, save_login):
    save_login(expires_at=0)
    spotify.token_failure = (400, {"error": "invalid_grant"})
    connection.start("id")
    assert events.get() == ("login needed",)


def test_launch_without_a_client_id_does_nothing(connection, events):
    connection.start("")
    assert events.queue.empty()


def test_save_logs_in_only_when_needed(connection, events, save_login, monkeypatch):
    logins = []

    def log_in(auth, cancelled):
        logins.append(auth.client_id)
        save_login(auth.client_id)

    monkeypatch.setattr(login, "log_in", log_in)
    for client_id in ("id", "id", "other"):
        connection.save_and_connect(client_id, events.record("done"))
        if client_id == "other":
            assert events.get() == ("disconnected",)
        assert events.get()[0] == "connected"
        assert events.get() == ("done", None)
    assert logins == ["id", "other"]


def test_save_reports_a_failed_login(connection, events, monkeypatch):
    def log_in(auth, cancelled):
        raise login.LoginFailed("The Spotify login was cancelled.")

    monkeypatch.setattr(login, "log_in", log_in)
    connection.save_and_connect("id", events.record("done"))
    assert events.get() == ("done", "The Spotify login was cancelled.")
    assert connection.controller is None


def test_save_while_offline_reports_it_and_keeps_trying(
    connection, events, spotify, save_login, monkeypatch
):
    monkeypatch.setattr(connection_module, "FIRST_RETRY_SECONDS", 0.3)
    save_login()
    spotify.failure = requests.ConnectionError()
    connection.save_and_connect("id", events.record("done"))
    name, message = events.get()
    assert name == "done" and "internet" in message
    spotify.failure = None
    assert events.get()[0] == "connected"


def test_failed_switch_to_another_client_id_stops_using_the_old_account(
    connection, events, save_login, monkeypatch
):
    def log_in(auth, cancelled):
        raise login.LoginFailed("The Spotify login was cancelled.")

    monkeypatch.setattr(login, "log_in", log_in)
    save_login("old")
    connection.start("old")
    assert events.get()[0] == "connected"
    connection.save_and_connect("new", events.record("done"))
    assert events.get() == ("disconnected",)
    assert events.get()[0] == "done"
    assert connection.controller is None


def test_unreadable_reply_during_launch_is_retried(connection, events, spotify, save_login):
    save_login(expires_at=0)
    spotify.token_failure = requests.exceptions.JSONDecodeError("bad", "<html>", 0)
    connection.start("id")
    with pytest.raises(queue.Empty):
        events.queue.get(timeout=0.2)
    spotify.token_failure = None
    assert events.get()[0] == "connected"
