# Vyom V2 — Core Foundation

Vyom V2 is being built as a modular Windows desktop assistant. This directory is
the new foundation; the existing root-level V1 files are intentionally left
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
- **Assistant runtime:** joins memory, local parsing, AI planning, and action
  execution. It stores approval-required actions and accepts a one-time
  confirmation bound to the exact pending action.
- **Environment-backed settings:** API key, model ID, and database location
  are configurable without hard-coding machine-specific paths.
- **Windows CI:** core tests run on Python 3.13 on a Windows runner.

## Setup

From the repository root, using Python 3.10 or newer:

```powershell
python -m pip install -r requirements-v2.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the placeholder with your own Gemini API key. Keep
that file private; `.env` is ignored by Git.

The default model is configurable using `VYOM_GEMINI_MODEL`. The default
conversation database is stored in the Windows user application-data folder,
not inside the Git repository.

## Run the tests

```powershell
python -m unittest discover -s vyom_v2/tests -v
```

## Not integrated yet

The V2 runtime and Gemini adapter are not yet connected to microphone input,
Sarvam/Whisper STT, TTS, or actual Windows desktop skills. The host application
must also provide a visible approval UI before any confirmation-gated action
is enabled. Do not treat the V2 branch as a complete daily-use assistant yet.

## Safety rule

The language model must never receive unrestricted shell, Python, PowerShell,
or arbitrary file-system execution. It should propose a structured action;
the registry, validators, and explicit approval flow decide whether that
action can run.
