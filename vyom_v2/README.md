# Vyom V2 — Voice and Desktop Assistant

Vyom V2 is a modular Windows desktop assistant. The old root-level V1 scripts
remain available for reference; V2 lives under `vyom_v2/`.

## Current capabilities

- Gemini-based planning through a provider-independent brain.
- Persistent SQLite conversation history, with an approval-protected memory reset.
- Push-to-talk microphone recording and Sarvam Saaras v4 speech recognition.
- Microsoft Edge neural TTS for spoken responses.
- Allowlisted desktop actions: open Chrome/VS Code/Notepad/Calculator, open Google
  or YouTube, search the web, type text, clipboard operations, screenshots, and
  common window shortcuts.
- Explicit approval before typing, pasting, reading clipboard contents, opening
  websites/searching externally, capturing screenshots, deleting text, closing
  windows, or clearing memory.
- A console entry point and Windows CI that installs all V2 dependencies.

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

Press Enter to record a command. Type `q` to exit the console loop. When Vyom
proposes an action that needs approval, the console displays the exact action
and value; only entering `y` or `yes` approves it. Anything else cancels.

Supported local examples:

- `open chrome`
- `search for Python 3.13`
- `type Hello Vinay!`
- `take a screenshot`
- `read clipboard`
- `clear memory`
- `stop Vyom`

The parser preserves the original case of dictated text. The exit phrase must
match exactly; words such as "stop" inside an ordinary sentence do not close Vyom.

## Tests

```powershell
python -m unittest discover -s vyom_v2/tests -v
```

Windows CI installs all V2 requirements, checks provider/desktop imports, and
runs the unit tests. Tests use fake providers and fake desktop devices, so they
do not consume API quota or touch the real microphone.

## Data and privacy

Conversation history is stored in a local SQLite file under the current user's
application-data directory by default. It is not encrypted. Use the explicit
`clear memory` command and approve it to remove the stored conversation
history for the current session. API keys belong only in the local `.env` file.

Microphone recordings and generated TTS MP3 files are temporary and are
deleted after processing or playback. A screenshot is saved to the user's
Pictures/Screenshots folder and is not automatically uploaded to Gemini.

## Not yet implemented

Vision-based screen understanding, multi-step autonomous planning, wake-word
detection, voice activity detection, proactive background behavior, and live
hardware verification remain future work. Current input is push-to-talk,
not continuous listening.
