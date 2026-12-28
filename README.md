# Keyify

Keyify lets you control Spotify playback on Windows using **global hotkeys** — skip tracks, play/pause, adjust volume, and toggle shuffle/repeat, even while Spotify is minimized or running in the background.

## Features

- **Next Track** — skip to the next song
- **Previous Track** — go back to the previous song
- **Play / Pause** — toggle playback
- **Volume Up** — increase volume by 5 (e.g. 15 -> 20)
- **Volume Down** — decrease volume by 5 (e.g. 20 -> 15)
- **Toggle Shuffle** — turn shuffle on/off
- **Toggle Repeat** — cycle repeat mode on/off
- Runs quietly in the **system tray** — right-click for Settings or to Quit
- Fully **customizable keybinds**, saved automatically and restored on every launch
- One-click **Reset to Default Keybinds**
- Optional **Start on Windows boot** and **Start minimized to tray**

## Default Keybinds

| Action | Default Keybind |
|---|---|
| Next Track | Ctrl + Alt + Right Arrow |
| Previous Track | Ctrl + Alt + Left Arrow |
| Play / Pause | Ctrl + Alt + Space |
| Volume Up (+5) | Ctrl + Alt + Up Arrow |
| Volume Down (-5) | Ctrl + Alt + Down Arrow |
| Toggle Shuffle | Ctrl + Alt + S |
| Toggle Repeat | Ctrl + Alt + R |

All keybinds can be changed at any time from the Settings window (right-click the tray icon -> **Open Settings**). Custom keybinds are saved automatically and will not reset when you close or reopen Keyify.

## Requirements

- Windows 10 or later
- A Spotify Premium account
- An active internet connection

## Setup Guide

Keyify needs a Spotify Developer app in order to control your Spotify account with hotkeys. This is a one-time setup.

1. Go to [Spotify for Developers](https://developer.spotify.com/dashboard) and log in with your Spotify account.
2. Click **Create App**, give it any name/description (e.g. "Keyify"), and set the **Redirect URI** to exactly `http://127.0.0.1:8888/callback`.
3. Once created, open the app's settings page and copy the **Client ID**. Keyify doesn't need the Client Secret.
4. Go to the **User Management** tab on your app's settings page and add your own name and email address. As of February 2026, Spotify requires every account that will authorize the app to be explicitly added here (up to 5 users), even if you're the only person using it. Skipping this step will cause Keyify's login to silently fail.
5. Make sure the Spotify account you used to create the app has an active **Spotify Premium** subscription — required for both the app owner and playback control in general.
6. Open Keyify, right-click the tray icon, and select **Open Settings**.
7. Paste your Client ID and click **Save Settings**.
8. A browser tab opens so you can approve Keyify. When it says Keyify is connected, close the tab. You stay logged in after that, including across restarts.

## Installation

1. Go to the [Releases](../../releases) page and download the most recent `Keyify-vX.X.X-windows.zip`.
2. Extract the zip file to any folder.
3. Run `Keyify.exe`.
4. Follow the **Setup Guide** above to connect your Spotify account.

> **Note:** Since Keyify is not code-signed, Windows SmartScreen may show a warning the first time you run it. Click **More info -> Run anyway** to proceed. This is expected for small, independently distributed apps.

## Notes on Behavior

- Keyify always targets **this computer's** Spotify app, even if another device (phone, speaker) is currently active — this keeps background control consistent with the app's purpose.
- Only one copy of Keyify runs at a time. Opening it again just tells you it's already running.
- If Spotify isn't open on this computer, Keyify will show a tray notification asking you to open it.
- Volume changes are clamped between 0 and 100.
- Closing the Settings window does **not** quit Keyify — it keeps running in the tray. Use **Quit Keyify** from the tray menu to fully exit.

## Upgrading from v1.0.1 or earlier

1. Quit the old version from its tray icon, then replace the old `Keyify.exe` with the new one and run it once. This also repairs the **Start Keyify when Windows starts** entry.
2. When the Settings window opens, click **Save Settings** and approve the login in your browser. This is needed once, because Keyify now logs in without a Client Secret. The old secret is deleted from your settings file.

## Troubleshooting & FAQ

**Hotkeys aren't doing anything, even though Settings shows they're saved.**<br>
- Make sure the Spotify desktop app (or a web player) is open and has an active playback session. Keyify controls existing playback — it can't launch Spotify or start playback on its own.

**I got a popup saying "Could not register hotkey... it may be in use by another app."**<br>
- Another application (game overlay, media software, another shortcut tool) is already using that exact key combination. Open Settings and rebind that action to a different combo.

**Shuffle or Repeat gave me a message saying it's "currently unavailable for this content."**<br>
- This isn't a bug — Spotify itself blocks toggling shuffle/repeat during certain playback contexts (ads, some podcasts/audiobooks, or other restricted content). Wait for the current track/context to change and try again.

**I enabled "Start Keyify when Windows starts," but it didn't launch automatically after rebooting.**<br>
- In v1.0.1 and earlier this never worked in the downloaded app. Update to the latest version and run it once.
- If you moved `Keyify.exe`, run it once from its new location.
- Check Windows' own Startup Apps list (Settings > Apps > Startup, or Task Manager > Startup Apps tab). Windows keeps a separate on/off switch for every startup entry that can silently override Keyify's own toggle — find Keyify there and make sure it's switched **On** as well.

**I don't see the Keyify icon anywhere after launching it.**<br>
- Check the system tray's hidden icons overflow (the small up-arrow near the clock, bottom-right of your taskbar) — Windows often tucks new tray icons there instead of showing them directly.

**The login fails with a message about port 8888.**<br>
- Another program is using the port Keyify needs for the Spotify login. Close that program and click **Save Settings** again. The port is only needed while logging in.

**The browser shows an error instead of the Spotify login.**<br>
- Check that the Client ID in Settings and the Redirect URI in your Spotify app match the Setup Guide exactly.

**Where are my settings and login stored?**<br>
- Config (keybinds, preferences) is stored in `%APPDATA%\Keyify\config.json`. Your cached Spotify login token is stored separately in the same folder, in a file whose name starts with `.cache-`. Deleting that file forces a fresh login next time you save settings — useful if authentication ever seems stuck in a broken state.

## Development

```bash
pip install -r requirements-dev.txt
flake8 .
pytest
```

The tests run on any OS and never touch your real hotkeys, registry or Spotify account. Running the app itself (`python src/main.py`) and building it (`python build.py`) require Windows. Pushing a `v*` tag builds and publishes a release.

## Built With

- [Spotipy](https://spotipy.readthedocs.io/) — Python client for the Spotify Web API
- [Spotify Web API](https://developer.spotify.com/documentation/web-api) — playback control (play/pause, skip, volume, shuffle, repeat)
- [global_hotkeys](https://github.com/btsdev/global_hotkeys) by btsdev — Windows global hotkey registration
- [pystray](https://github.com/moses-palmer/pystray) — system tray icon and menu
- [Tkinter](https://docs.python.org/3/library/tkinter.html) — settings GUI
- [Nuitka](https://nuitka.net/) — compiles Keyify into a standalone Windows executable
- [GitHub Actions](https://github.com/features/actions) — automated build and release pipeline
