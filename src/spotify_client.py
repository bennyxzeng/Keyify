"""
spotify_client.py — Wraps Spotipy calls for all playback actions Keyify exposes.

Purpose: Isolates every direct Spotify Web API interaction in one place so
hotkey_manager.py and gui.py never call Spotipy directly.
Documentation: Handles device targeting (prefers the local Computer device),
volume clamping, and turning every kind of failure into a readable message.
Maintenance: Every action must go through _run(). An error that escapes an
action would end the hotkey listener thread and disable all hotkeys.
"""

import time

import requests
import spotipy
from spotipy.exceptions import SpotifyException
from spotipy.oauth2 import SpotifyOauthError

from login import REQUEST_TIMEOUT_SECONDS, LoginFailed, LoginRequired

VOLUME_STEP = 5

# Purpose: Simple in-memory rate limiter to stop runaway hotkey spam (e.g. a
# key stuck under a book) from hammering Spotify's API and getting Keyify
# rate-limited or banned temporarily.
# Explanation: Tracks the last call timestamp per action; calls made faster
# than MIN_INTERVAL are silently dropped rather than queued, since dropping a
# few skips during accidental key-holds is the desired UX (per spec).
MIN_INTERVAL_SECONDS = 0.35
_last_call_times = {}

# Spotify's answers when a saved login was revoked or belongs to another app.
_EXPIRED_LOGIN_ERRORS = ("invalid_grant", "invalid_client")


def _is_offline(error):
    # Not the builtin ConnectionError: requests raises its own, unrelated classes.
    return isinstance(error, requests.RequestException)


def _is_restriction_error(exception):
    """
    Purpose: Detects Spotify's 403 "Restriction violated" error, which occurs
    when an action like shuffle/repeat can't be performed right now due to
    the current playback context (ads, certain podcasts/audiobooks, etc).
    Parameters: exception (SpotifyException) — the caught exception.
    Returns: bool — True if this is a restriction-violation error.
    """
    return exception.http_status == 403 and "restriction" in (exception.msg or "").lower()


def is_temporary(error):
    """Purpose: Tells whether trying again later could succeed without the user's help."""
    if isinstance(error, SpotifyException):
        return error.http_status == 429 or error.http_status >= 500
    if isinstance(error, SpotifyOauthError):
        return error.error not in _EXPIRED_LOGIN_ERRORS
    return _is_offline(error)


def describe_error(error):
    """Purpose: Turns any failure into one sentence for the user."""
    if isinstance(error, LoginFailed):
        return str(error)
    if isinstance(error, LoginRequired):
        return "Your Spotify login has expired. Open Settings and click Save to log in again."
    if _is_offline(error):
        return "Can't reach Spotify. Check your internet connection."
    if isinstance(error, SpotifyException):
        if error.http_status == 429:
            return "Spotify API rate limit reached. Slow down a bit."
        if error.http_status >= 500:
            return "Spotify servers are unavailable. Try again shortly."
        return f"Spotify error: {error.msg}"
    if isinstance(error, SpotifyOauthError):
        return f"Spotify login error: {error}"
    return f"Unexpected error: {error}"


def _is_rate_limited(action_name):
    """
    Purpose: Checks whether an action was invoked too recently to allow again.
    Parameters: action_name (str) — unique key identifying the hotkey action.
    Returns: bool — True if the call should be dropped (too soon), else False.
    """
    now = time.monotonic()
    last = _last_call_times.get(action_name)
    if last is not None and now - last < MIN_INTERVAL_SECONDS:
        return True
    _last_call_times[action_name] = now
    return False


class SpotifyController:
    """
    Purpose: Wraps a single authenticated Spotipy client and exposes one
    method per Keyify action (next, previous, play/pause, volume, shuffle,
    repeat). Each returns True if Spotify accepted the command.
    """

    def __init__(self, auth_manager, notify_callback):
        """
        Parameters:
            auth_manager (login.SavedLoginPKCE) — supplies and renews the token.
            notify_callback (callable) — shows tray notifications for errors.
        """
        self.notify = notify_callback
        self.sp = spotipy.Spotify(
            auth_manager=auth_manager,
            requests_timeout=REQUEST_TIMEOUT_SECONDS,
            # By default Spotipy sleeps for as long as Spotify asks when rate
            # limited, which would block every hotkey. Report it instead.
            status_retries=0,
        )

    def verify(self):
        """
        Purpose: Confirms the saved login works. Raises LoginRequired if the
        user has to log in again; other errors are passed on unchanged.
        """
        try:
            self.sp.current_user()
        except SpotifyOauthError as e:
            if e.error in _EXPIRED_LOGIN_ERRORS:
                raise LoginRequired() from e
            raise
        except SpotifyException as e:
            if e.http_status == 401:
                raise LoginRequired() from e
            raise

    def _get_target_device_id(self):
        """
        Purpose: Determines which Spotify device Keyify should send commands to.
        Returns: str or None — device_id of the local computer, else None.

        Explanation: Per spec, Keyify should always prefer controlling THIS
        computer's Spotify instance even if a phone/speaker is the "active"
        device, since that's the app's whole purpose (background control on
        the PC). We match on device type "Computer" rather than is_active.
        """
        for device in self.sp.devices().get("devices", []):
            if device.get("type") == "Computer":
                return device["id"]
        return None

    def _run(self, action_name, action, restricted_message=None):
        """
        Purpose: Shared rate limiting, device lookup and error handling.
        Parameters:
            action_name (str) — label used for rate-limit tracking.
            action (callable) — receives the device id; returns False if there
                was nothing to do.
            restricted_message (str, optional) — shown when Spotify blocks the
                action for the current content.
        Returns: bool — True if the action was carried out.
        """
        if _is_rate_limited(action_name):
            return False
        try:
            device_id = self._get_target_device_id()
            if device_id is None:
                self.notify("No Spotify device detected. Please open Spotify.")
                return False
            return action(device_id) is not False
        except Exception as e:
            if isinstance(e, SpotifyOauthError) and e.error in _EXPIRED_LOGIN_ERRORS:
                e = LoginRequired()
            if (restricted_message and isinstance(e, SpotifyException)
                    and _is_restriction_error(e)):
                self.notify(restricted_message)
            else:
                self.notify(describe_error(e))
            return False

    def next_track(self):
        """Purpose: Skips to the next track on the target device. Returns: bool success."""
        return self._run("next_track", lambda device: self.sp.next_track(device_id=device))

    def previous_track(self):
        """Purpose: Goes back to the previous track on the target device. Returns: bool success."""
        return self._run("previous_track", lambda device: self.sp.previous_track(device_id=device))

    def play_pause(self):
        """
        Purpose: Toggles play/pause based on current playback state.
        Explanation: Spotify has no single "toggle" endpoint, so we check
        is_playing first, then call pause or start/resume accordingly.
        """
        def toggle(device):
            playback = self.sp.current_playback() or {}
            if playback.get("is_playing", False):
                self.sp.pause_playback(device_id=device)
            else:
                self.sp.start_playback(device_id=device)

        return self._run("play_pause", toggle)

    def _adjust_volume(self, action_name, delta):
        """
        Purpose: Shared logic for volume up/down, clamping to 0-100 and
        skipping the call entirely if already at the boundary (per spec, this
        avoids wasted/rate-limited API calls at 0 or 100).
        """
        def change(device):
            playback = self.sp.current_playback()
            current_volume = playback["device"]["volume_percent"] if playback else 50
            new_volume = max(0, min(100, current_volume + delta))
            if new_volume == current_volume:
                return False  # Already at 0 or 100; nothing to do.
            self.sp.volume(new_volume, device_id=device)

        return self._run(action_name, change)

    def volume_up(self):
        """Purpose: Increases volume by 5, clamped at 100. Returns: bool success."""
        return self._adjust_volume("volume_up", VOLUME_STEP)

    def volume_down(self):
        """Purpose: Decreases volume by 5, clamped at 0. Returns: bool success."""
        return self._adjust_volume("volume_down", -VOLUME_STEP)

    def toggle_shuffle(self):
        """Purpose: Flips the current shuffle state (on->off or off->on)."""
        def toggle(device):
            playback = self.sp.current_playback() or {}
            self.sp.shuffle(not playback.get("shuffle_state", False), device_id=device)

        return self._run(
            "toggle_shuffle", toggle, "Shuffle is currently unavailable for this content."
        )

    def toggle_repeat(self):
        """
        Purpose: Cycles repeat mode between 'off' and 'context' (repeat playlist/album).
        Explanation: Spotify supports 'track' repeat too, but Keyify only
        toggles between off/context to keep the single-hotkey UX simple.
        """
        def toggle(device):
            playback = self.sp.current_playback() or {}
            new_state = "context" if playback.get("repeat_state", "off") == "off" else "off"
            self.sp.repeat(new_state, device_id=device)

        return self._run(
            "toggle_repeat", toggle, "Repeat is currently unavailable for this content."
        )
