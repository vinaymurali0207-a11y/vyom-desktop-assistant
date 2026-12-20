# Vyom V2 — Core Foundation

Vyom V2 is being built as a modular Windows desktop assistant. This directory is
the new foundation; the existing root-level V1 files are intentionally left
unchanged while V2 is developed and tested in parallel.

## Implemented

- **Action registry:** only explicitly registered actions can run.
- **Confirmation gates:** actions marked as requiring approval are blocked
  unless the caller explicitly passes `approved=True` for that execution.
- **Deterministic command router:** local handlers are separate from the AI
  provider and receive the original, case-preserved user text.
- **Persistent conversation memory:** SQLite storage with per-session history
  limits and session isolation.
- **Provider-independent brain:** strict JSON planning checks every proposed
  action against the registry. The brain cannot execute actions.
- **Gemini adapter:** uses Google's Interactions API through the `google-genai`
  SDK and exposes only the provider-neutral `generate(prompt)` interface.
- **Environment-backed settings:** API key, model ID, and database location
  are configurable without hard-coding machine-specific paths.
- **Unit tests:** core and adapter tests run without a microphone or live API
  key by using fake provider clients.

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

The V2 core and Gemini adapter are not yet connected to the existing voice
loop, STT, TTS, or Windows desktop skills. Do not treat the V2 branch as a
complete daily-use assistant until those adapters are integrated and tested
on the target Windows machine.

## Safety rule

The language model must never receive unrestricted shell, Python, PowerShell,
or arbitrary file-system execution. It should propose a structured action;
the registry, validators, and explicit approval flow decide whether that
action can run.
