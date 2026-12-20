# Vyom — Modular Desktop Assistant

**Active development branch:** `v2-foundation`

Vyom V2 is the modular rewrite of the original desktop voice assistant. It
separates AI planning, action permissions, persistent memory, audio providers,
and Windows desktop skills.

## Start Vyom V2 on Windows

Use Python 3.10 or newer. From the repository root:

```powershell
python -m pip install -r requirements-v2.txt
Copy-Item .env.example .env
```

Add your own `GEMINI_API_KEY` and `SARVAM_API_KEY` to the local `.env`
file, then run:

```powershell
python -m vyom_v2
```

See [the full V2 guide](vyom_v2/README.md) for supported commands, language
settings, approvals, local data storage, and setup instructions.

## Current scope

The current version is a push-to-talk console assistant with Gemini planning,
Sarvam Saaras v4 speech recognition, Edge neural TTS, SQLite conversation
history, and allowlisted Windows desktop commands.

Vision-based screen understanding, wake-word detection, full voice activity
detection, and multi-step autonomous execution are not implemented yet.

V1 files remain available for comparison. V2 development is isolated on
`v2-foundation`; `main` has not been modified.
