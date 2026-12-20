# Vyom V2 Roadmap

## Core foundation — implemented

- [x] Define stable request/result/command-plan contracts.
- [x] Add an allowlisted action registry and input validators.
- [x] Add per-action explicit confirmation gates.
- [x] Ensure local command parsers cannot execute around the action registry.
- [x] Add persistent, bounded SQLite conversation history.
- [x] Add a provider protocol and provider-independent planning layer.
- [x] Validate structured model output and reject unregistered actions.
- [x] Add environment-backed model and database settings.
- [x] Add a Gemini adapter using the Interactions API.
- [x] Add a runtime to coordinate memory, planning, routing, and execution.
- [x] Bind approval to one pending action; prevent replay and expire approvals.
- [x] Add Windows CI for unit tests.

## Next: runtime hardening and live provider

- [ ] Add bounded retry and timeout behavior with clear user-facing failures.
- [ ] Add explicit conversation/session lifecycle and memory-clear controls.
- [ ] Add structured logging and action audit events without logging secrets.
- [ ] Test live Gemini connectivity using the developer's local API key.

## Audio

- [ ] Extract microphone recording into an audio input adapter.
- [ ] Add Sarvam STT adapter with safe file handling, HTTP status checks,
      timeouts, and configurable language.
- [ ] Add optional Whisper adapter behind the same interface.
- [ ] Keep TTS behind a provider interface and clean up generated audio files.

## Desktop skills

- [ ] Migrate browser, clipboard, typing, screenshot, and window controls into
      independent skill modules.
- [ ] Remove machine-specific paths and use Windows environment APIs.
- [ ] Fix command success/failure reporting.
- [ ] Require confirmation for destructive or externally visible actions.
- [ ] Add tests with mocked desktop APIs before enabling real execution.

## Vision and bounded autonomy

- [ ] Add an opt-in screenshot/vision adapter with explicit capture controls.
- [ ] Add task planning with a visible plan and approval before consequential
      steps.
- [ ] Add cancellable execution, timeouts, and recovery behavior.
- [ ] Add proactive features only after permissions and user controls exist.

## Release readiness

- [ ] Add full setup guide and complete dependency manifest.
- [ ] Add end-to-end tests on Windows 11.
- [ ] Verify microphone, speakers, browser, clipboard, and window control.
- [ ] Document data storage, permissions, and how to disable/remove memory.
