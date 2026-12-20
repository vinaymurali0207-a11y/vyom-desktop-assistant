# Vyom V2 — Core and Audio Foundation

Vyom V2 is being built as a modular Windows desktop assistant. This directory
is the new foundation; the existing root-level V1 files are intentionally left
unchanged while V2 is developed and tested in parallel.

## Implemented

- **Action registry:** only explicitly registered actions can run.
- **Confirmation gates:** actions marked as requiring approval are blocked
  unless the caller explicitly passes `approved=True` for that execution.
- **Command parsing:** local parsers return structured plans; they do not execute
  desktop operations or bypass the action registry.
- **Persistent conversation memory:** SQLite storage with per-session history
  limits and session isolation.
- **Provider-independent brain:** strict JSON planning checks every proposed
  action against the registry. The brain cannot execute actions.
- **Gemini adapter:** uses Google's Interactions API through the `google-genai`
  SDK and exposes only the provider-neutral `generate(prompt)` interface.
- **Audio adapters:** microphone recording creates short 16 kHz mono PCM WAV
  clips; Sarvam Saaras v4 performs speech recognition; Edge TTS generates and
  plays speech through a replaceable output interface.
- **Temporary audio cleanup:** captured WAV and generated MP3 files are removed
  after use, including when transcription or playback fails.
- **Assistant runtime:** joins memory, local parsing, AI planning, and action
  execution. Approval-required actions are bound to a one-time pending action.
- **Environment-backed settings:** API keys, model, STT language, TTS voice, and
  database location are configurable without hard-coded machine paths.
- **Windows CI:** core and adapter tests run on a Windows runner with Python 3.13.

## Setup

From the repository root, using Python 3.10 or newer:

```powershell
python -m pip install -r requirements-v2.txt
Copy-Item .env.example .env
```

Edit `.env` and add your own Gemini and Sarvam API keys. Keep that file
private; `.env` is ignored by Git.

The default speech language is `en-IN`. Change `VYOM_STT_LANGUAGE` to
`te-IN` for Telugu or `unknown` for automatic detection. The default
conversation database is stored in the Windows user application-data folder,
not inside the Git repository.

## Run the tests

```powershell
python -m unittest discover -s vyom_v2/tests -v
```

Tests use fake clients and devices; they do not call live APIs or access the
physical microphone.

## Not integrated yet

The V2 audio adapters are not yet connected to a runnable desktop entry point.
The next step is to wire the runtime, audio input, and speech output together,
then port the existing browser, clipboard, typing, screenshot, and window
skills behind the action registry. Vision and bounded autonomy come later.

## Safety rule

The language model must never receive unrestricted shell, Python, PowerShell,
or arbitrary file-system execution. It should propose a structured action;
the registry, validators, and explicit approval flow decide whether that
action can run.
