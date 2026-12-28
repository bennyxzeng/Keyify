import socket
import threading
import urllib.error
import urllib.request
from urllib.parse import urlencode

import pytest

import login


@pytest.fixture
def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def visit(port, path="/callback", **params):
    """Opens a page on Keyify's login server from another thread, like a browser."""
    def fetch():
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}{path}?{urlencode(params)}", timeout=5)
        except urllib.error.HTTPError:
            pass
    thread = threading.Thread(target=fetch, daemon=True)
    thread.start()
    return thread


def test_login_completes_with_pkce_and_is_remembered(spotify, port):
    auth = login.build_auth_manager("id")

    def browser(url):
        query = spotify.approve_login(url)
        assert query["redirect_uri"] == "http://127.0.0.1:8888/callback"
        visit(port, code="the-code", state=query["state"])

    login.log_in(auth, threading.Event(), port=port, timeout=10, open_browser=browser)

    # A new manager, as after a restart, needs no login.
    assert login.build_auth_manager("id").get_access_token() == "access"


def test_each_login_uses_a_new_one_time_secret(spotify, port):
    auth = login.build_auth_manager("id")
    challenges = []

    def browser(url):
        query = spotify.approve_login(url)
        challenges.append(query["code_challenge"])
        visit(port, code="the-code", state=query["state"])

    login.log_in(auth, threading.Event(), port=port, timeout=10, open_browser=browser)
    login.log_in(auth, threading.Event(), port=port, timeout=10, open_browser=browser)
    assert challenges[0] != challenges[1]


def test_other_requests_are_ignored_while_waiting(spotify, port):
    def browser(url):
        query = spotify.approve_login(url)

        def visits():
            visit(port, "/favicon.ico").join()
            visit(port, code="attacker", state="wrong").join()
            visit(port, code="attacker").join()
            visit(port, code="the-code", state=query["state"])
        threading.Thread(target=visits, daemon=True).start()

    login.log_in(
        login.build_auth_manager("id"), threading.Event(),
        port=port, timeout=10, open_browser=browser,
    )


def test_declining_the_login_is_reported(spotify, port):
    def browser(url):
        visit(port, error="access_denied", state=spotify.approve_login(url)["state"])

    with pytest.raises(login.LoginFailed, match="cancelled"):
        login.log_in(
            login.build_auth_manager("id"), threading.Event(),
            port=port, timeout=10, open_browser=browser,
        )


def test_closing_the_browser_does_not_wait_forever(spotify, port):
    with pytest.raises(login.LoginFailed, match="in time"):
        login.log_in(
            login.build_auth_manager("id"), threading.Event(),
            port=port, timeout=0.2, open_browser=lambda url: None,
        )


def test_login_can_be_cancelled(spotify, port):
    cancelled = threading.Event()
    with pytest.raises(login.LoginFailed, match="cancelled"):
        login.log_in(
            login.build_auth_manager("id"), cancelled,
            port=port, timeout=10, open_browser=lambda url: cancelled.set(),
        )


def test_missing_browser_is_reported_at_once(spotify, port):
    with pytest.raises(login.LoginFailed, match="web browser"):
        login.log_in(
            login.build_auth_manager("id"), threading.Event(),
            port=port, timeout=10, open_browser=lambda url: False,
        )


def test_busy_port_is_reported_without_opening_the_browser(spotify):
    opened = []
    with socket.socket() as other_program:
        other_program.bind(("127.0.0.1", 0))
        other_program.listen()
        busy_port = other_program.getsockname()[1]
        with pytest.raises(login.LoginFailed, match=f"port {busy_port}"):
            login.log_in(
                login.build_auth_manager("id"), threading.Event(),
                port=busy_port, open_browser=opened.append,
            )
    assert opened == []


def test_no_saved_login_never_opens_a_browser(spotify):
    with pytest.raises(login.LoginRequired):
        login.build_auth_manager("id").get_access_token()


def test_client_ids_do_not_share_a_saved_login(spotify, save_login):
    save_login("first")
    with pytest.raises(login.LoginRequired):
        login.build_auth_manager("second").get_access_token()


def test_legacy_token_is_deleted(spotify, tmp_path):
    (tmp_path / ".cache").write_text("old")
    login.delete_legacy_token()
    login.delete_legacy_token()
    assert not (tmp_path / ".cache").exists()
