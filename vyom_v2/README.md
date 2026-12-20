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
- **Provider-independent brain:** a minimal provider protocol and strict JSON
  planner convert model output into a proposed action. The brain cannot execute
  actions, and unknown actions or malformed output are rejected.
- **Unit tests:** core behavior can be tested without a microphone, model API
  key, or desktop automation.

## Run the tests

From the repository root, using Python 3.10 or newer:

```powershell
python -m unittest discover -s vyom_v2/tests -v
```

The core foundation uses only the Python standard library.

## Not integrated yet

This is not yet connected to the existing voice loop, STT, TTS, Gemini, or
Windows skills. Do not treat the V2 branch as a complete daily-use assistant
until those adapters are integrated and tested on the target Windows machine.

## Safety rule

The language model must never receive unrestricted shell, Python, PowerShell,
or arbitrary file-system execution. It should propose a structured action;
the registry, validators, and explicit approval flow decide whether that
action can run.
