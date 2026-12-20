# Vyom V2 — Voice and Desktop Foundation

Vyom V2 is a modular Windows desktop assistant. The existing root-level V1 files
remain unchanged while V2 is developed and verified in parallel.

## Implemented

- Explicit action allowlist and per-action approval gates.
- Provider-independent Gemini planning with strict JSON validation.
- Persistent SQLite conversation memory with bounded per-session history.
- Push-to-talk audio capture (5 seconds, 16 kHz mono PCM WAV).
- Sarvam Saaras v4 speech recognition and configurable language.
- Edge TTS speech output using temporary MP3 files.
- Allowlisted desktop skills for apps, websites, web search, typing, clipboard,
  screenshots, and common window shortcuts.
- Deterministic local command parsing that preserves case-sensitive text.
- Console approval before actions that type, paste, search externally, capture
  screenshots, read the clipboard, or close a window.
- Windows CI tests using fake API clients and fake desktop devices.

## Setup

From the repository root, using Python 3.10 or newer:

```powershell
python -m pip install -r requirements-v2.txt
Copy-Item .env.example .env
```

Edit `.env` and add your own Gemini and Sarvam API keys. Never commit the
real `.env` file.

For English use `VYOM_STT_LANGUAGE=en-IN`; for Telugu use `te-IN`; use
`unknown` for automatic language detection. Change `VYOM_TTS_VOICE` to
select another Edge neural voice.

## Start Vyom V2

```powershell
python -m vyom_v2
```

Press Enter to record a 5-second command. Say an exact exit phrase such as
"stop Vyom" to quit. Actions that need approval are shown in the console and
must be approved with `y`; anything else is cancelled.

## Tests

```powershell
python -m unittest discover -s vyom_v2/tests -v
```

The unit tests do not access live APIs, the physical microphone, or the real
desktop. You must still test the real microphone, speakers, display scaling,
active-window behavior, and installed app paths on your Windows machine.

## Not complete yet

Vision, screenshot interpretation, multi-step planning, cancellable tasks,
persistent user preferences, and proactive behavior are not implemented.
Do not give the model arbitrary shell, Python, PowerShell, or unrestricted
file-system access.
