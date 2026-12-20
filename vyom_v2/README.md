# Vyom V2 — Voice, Desktop, and Opt-in Vision

Vyom V2 is a modular Windows desktop assistant. The old root-level V1 scripts
remain available for reference; V2 lives under `vyom_v2/`.

## Current capabilities

- Gemini-based planning through a provider-independent brain.
- Persistent SQLite conversation history, with an approval-protected memory reset.
- Push-to-talk microphone recording and Sarvam Saaras v4 speech recognition.
- Microsoft Edge neural TTS for spoken responses.
- Allowlisted desktop actions: open approved apps/sites, search the web, type
  text, clipboard operations, screenshots, and common window shortcuts.
- Opt-in screen analysis: a temporary screenshot is sent to Gemini only after
  the console clearly tells the user and receives approval. The image is deleted
  after analysis. Text visible on the screen is treated as untrusted content.
- Windows CI installs all V2 dependencies and runs the unit tests.

The model cannot run arbitrary PowerShell, shell commands, Python, or unrestricted
file-system operations.

## Setup on Windows

Use Python 3.10 or newer. From the repository root:

```powershell
python -m pip install -r requirements-v2.txt
Copy-Item .env.example .env
```

Edit `.env` and add your own Gemini and Sarvam API keys. Never commit that file.

Useful settings:

| Setting | Default | Purpose |
|---|---|---|
| `VYOM_GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model |
| `VYOM_STT_LANGUAGE` | `en-IN` | STT language; use `te-IN` for Telugu or `unknown` for detection |
| `VYOM_TTS_VOICE` | `en-US-EmmaMultilingualNeural` | Edge TTS voice |
| `VYOM_RECORD_SECONDS` | `5` | Push-to-talk recording duration (max 30 seconds) |
| `VYOM_DB_PATH` | user-data default | Optional SQLite path override |

## Run

```powershell
python -m vyom_v2
```

Press Enter to record a command. Type `q` to exit. When Vyom proposes an action
that needs approval, the console displays the exact action and value; only
entering `y` or `yes` approves it. Anything else cancels.

Examples: `open chrome`, `search for Python 3.13`, `type Hello Vinay!`,
`take a screenshot`, `describe my screen`, `read clipboard`, `clear memory`.

## Tests

```powershell
python -m unittest discover -s vyom_v2/tests -v
```

Tests use fake providers and fake desktop devices, so they do not consume API
quota or touch the real microphone.

## Data and privacy

Conversation history is stored in a local SQLite file under the user's
application-data directory by default. It is not encrypted. Use the explicit
`clear memory` command and approve it to remove the stored conversation history.

Microphone recordings, generated TTS MP3 files, and the temporary screenshot
used for screen analysis are deleted after processing. The explicit screenshot
command saves a permanent image in Pictures/Screenshots. A screen-analysis
request sends the screenshot to Gemini; the user must approve this first.

## Not yet implemented

Wake-word detection, continuous voice activity detection, multi-step autonomous
planning, proactive background behavior, and full physical-device verification
remain future work.
