"""
connection.py — Connects Keyify to Spotify and keeps trying when it can't.

Purpose: Owns the one live SpotifyController. At launch it uses the saved
login, retrying until there is internet (Windows often starts Keyify before
Wi-Fi is up). From the settings window it can also run a browser login.
Documentation: Slow work happens on background threads; callbacks are invoked
from those threads, so GUI code must hand results back with root.after().
"""

import threading

import login
from spotify_client import SpotifyController, describe_error, is_temporary

FIRST_RETRY_SECONDS = 5
MAX_RETRY_SECONDS = 60


class SpotifyConnection:
    """Purpose: Creates, checks and replaces the SpotifyController."""

    def __init__(self, notify, on_connected, on_disconnected, on_login_needed):
        """
        Parameters:
            notify (callable) — shows a message to the user.
            on_connected (callable) — registers hotkeys for a SpotifyController.
            on_disconnected (callable) — unregisters hotkeys.
            on_login_needed (callable) — called when only a browser login helps.
        """
        self.controller = None
        self._notify = notify
        self._on_connected = on_connected
        self._on_disconnected = on_disconnected
        self._on_login_needed = on_login_needed
        self._client_id = None  # The one self.controller belongs to.
        self._lock = threading.Lock()  # One connection attempt at a time.
        self._cancel_retry = threading.Event()
        self._cancel_login = threading.Event()
        self._hotkey_lock = threading.Lock()

    def _connect(self, auth):
        """Purpose: Checks the saved login with Spotify, then goes live with it."""
        controller = SpotifyController(auth, self._notify)
        controller.verify()
        self.controller = controller
        self._client_id = auth.client_id
        self.refresh_hotkeys()

    def _disconnect(self):
        """Purpose: Stops controlling the current account."""
        with self._hotkey_lock:
            self.controller = None
            self._on_disconnected()

    def start(self, client_id):
        """
        Purpose: Connects in the background with the saved login. Never opens
        a browser, because this runs unattended when Windows starts.
        """
        self._cancel_retry.set()  # Replaces any retry that is still running.
        self._cancel_retry = threading.Event()
        if client_id:
            threading.Thread(
                target=self._connect_with_retry, args=(client_id, self._cancel_retry), daemon=True
            ).start()

    def _connect_with_retry(self, client_id, cancelled):
        delay = FIRST_RETRY_SECONDS
        while True:
            with self._lock:
                if cancelled.is_set():
                    return
                try:
                    self._connect(login.build_auth_manager(client_id))
                    return
                except login.LoginRequired:
                    failure = None
                except Exception as e:
                    failure = e
            if cancelled.is_set():
                return  # Save Settings took over and reports its own result.
            if failure is None:
                self._on_login_needed()
                return
            if not is_temporary(failure):
                self._notify(describe_error(failure))
                return
            if cancelled.wait(delay):
                return
            delay = min(delay * 2, MAX_RETRY_SECONDS)

    def save_and_connect(self, client_id, on_done):
        """
        Purpose: Connects after Save Settings, with a browser login if needed.
        Parameters:
            client_id (str) — the Client ID that was just saved.
            on_done (callable) — receives None on success, else an error message.
        """
        self._cancel_retry.set()
        self._cancel_login.clear()

        def work():
            error = None
            with self._lock:
                try:
                    if self.controller is not None and self._client_id != client_id:
                        self._disconnect()
                    auth = login.build_auth_manager(client_id)
                    try:
                        self._connect(auth)
                    except login.LoginRequired:
                        login.log_in(auth, self._cancel_login)
                        self._connect(auth)
                except Exception as e:
                    error = e
            if error is not None and is_temporary(error):
                self.start(client_id)
            on_done(describe_error(error) if error is not None else None)

        threading.Thread(target=work, daemon=True).start()

    def cancel_login(self):
        """Purpose: Stops save_and_connect() from waiting for the browser."""
        self._cancel_login.set()

    def refresh_hotkeys(self):
        """Purpose: Re-applies the current keybinds if Keyify is connected."""
        with self._hotkey_lock:
            if self.controller is not None:
                self._on_connected(self.controller)
