"""
login.py — Logs the user in to Spotify with PKCE and remembers the login.

Purpose: The only place that opens the browser for a Spotify login.
Documentation: PKCE is the login method for apps that can't keep a secret,
such as desktop apps. Spotipy generates a random one-time secret per login, so
the user only provides a Client ID. The resulting token is saved to disk and
renewed automatically, so the browser is only needed once.
Maintenance: REDIRECT_URI must match the README's Setup Guide exactly, because
Spotify rejects any redirect address the user hasn't registered.
"""

import hashlib
import os
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from spotipy.cache_handler import CacheFileHandler
from spotipy.oauth2 import SpotifyPKCE

from config import APPDATA_DIR

SCOPES = "user-modify-playback-state user-read-playback-state"
REDIRECT_PORT = 8888
REDIRECT_URI = f"http://127.0.0.1:{REDIRECT_PORT}/callback"
LOGIN_TIMEOUT_SECONDS = 180
CANCEL_CHECK_SECONDS = 0.5
REQUEST_TIMEOUT_SECONDS = 10


class LoginRequired(Exception):
    """There is no usable saved login; the user has to log in again."""


class LoginFailed(Exception):
    """A browser login didn't complete. The message is written for the user."""


class SavedLoginPKCE(SpotifyPKCE):
    """
    Purpose: Spotipy's PKCE login, minus its habit of opening the browser
    whenever no token is available. Without this, a hotkey press after the
    token file was deleted would open a login page and block all hotkeys.
    """

    def get_authorization_code(self, response=None):
        raise LoginRequired()


def token_cache_path(client_id):
    """
    Purpose: Gives each Client ID its own token file, so changing the ID never
    reuses a token that belongs to a different Spotify app.
    """
    digest = hashlib.sha256(client_id.encode("utf-8")).hexdigest()[:12]
    return os.path.join(APPDATA_DIR, f".cache-{digest}")


def build_auth_manager(client_id):
    """Purpose: Creates the object that stores and renews this user's token."""
    os.makedirs(APPDATA_DIR, exist_ok=True)
    return SavedLoginPKCE(
        client_id=client_id,
        redirect_uri=REDIRECT_URI,
        scope=SCOPES,
        cache_handler=CacheFileHandler(cache_path=token_cache_path(client_id)),
        requests_timeout=REQUEST_TIMEOUT_SECONDS,
    )


def delete_legacy_token():
    """
    Purpose: Removes the token file from v1.0.1 and earlier. It was issued for
    the old Client Secret login and can't be renewed with PKCE.
    """
    try:
        os.remove(os.path.join(APPDATA_DIR, ".cache"))
    except OSError:
        pass  # Nothing to delete.


class _CallbackHandler(BaseHTTPRequestHandler):
    """Receives the browser redirect that Spotify sends after login."""

    timeout = 5  # Browsers open spare connections; don't wait on idle ones.

    def do_GET(self):
        url = urlparse(self.path)
        params = parse_qs(url.query)
        state = params.get("state", [""])[0]
        if url.path != "/callback" or not secrets.compare_digest(
            state.encode("utf-8"), self.server.expected_state.encode("utf-8")
        ):
            self.send_error(404)
            return
        self.server.code = params.get("code", [None])[0]
        self.server.error = params.get("error", [None])[0]
        if self.server.code:
            message = "Keyify is connected to Spotify. You can close this tab."
        else:
            message = "Spotify login was not completed. You can close this tab."
        body = f"<!doctype html><title>Keyify</title><p>{message}</p>".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # The request line contains the login code; keep it out of logs.


class _CallbackServer(HTTPServer):
    # On Windows, address reuse would let Keyify "share" a port that another
    # program already uses, so a busy port would go unnoticed.
    allow_reuse_address = os.name != "nt"
    timeout = CANCEL_CHECK_SECONDS

    def __init__(self, port, expected_state):
        super().__init__(("127.0.0.1", port), _CallbackHandler)
        self.expected_state = expected_state
        self.code = None
        self.error = None

    def handle_error(self, request, client_address):
        pass  # A dropped browser connection isn't worth reporting.


def log_in(auth, cancelled, port=REDIRECT_PORT, timeout=LOGIN_TIMEOUT_SECONDS,
           open_browser=webbrowser.open):
    """
    Purpose: Runs one browser login and saves the resulting token. Blocks until
    the user finishes, so never call it on the Tkinter or hotkey thread.
    Parameters:
        auth (SavedLoginPKCE) — from build_auth_manager().
        cancelled (threading.Event) — set it to stop waiting for the browser.
        port (int), timeout (seconds), open_browser (callable) — changed in tests.
    Returns: None. Raises LoginFailed with a user-facing message.
    """
    # "state" ties the redirect to this login, so another web page can't slip
    # in a login of its own.
    state = secrets.token_urlsafe(16)
    try:
        server = _CallbackServer(port, state)
    except OSError:
        raise LoginFailed(
            f"Another program is using port {port}, which Keyify needs for the "
            "Spotify login. Close that program and try again."
        )
    with server:
        auth.get_pkce_handshake_parameters()  # A fresh one-time secret.
        if open_browser(auth.get_authorize_url(state=state)) is False:
            raise LoginFailed("Keyify couldn't open your web browser for the Spotify login.")
        deadline = time.monotonic() + timeout
        while server.code is None and server.error is None:
            if cancelled.is_set():
                raise LoginFailed("The Spotify login was cancelled.")
            if time.monotonic() >= deadline:
                raise LoginFailed(
                    "The Spotify login wasn't completed in time. If the browser showed an "
                    "error, check your Client ID and Redirect URI, then try again."
                )
            server.handle_request()  # Returns after server.timeout if nothing arrived.
    if server.code is None:
        raise LoginFailed("The Spotify login was cancelled.")
    auth.get_access_token(code=server.code, check_cache=False)
