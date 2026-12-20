# Vyom V2 Roadmap

## Core foundation — implemented

- [x] Define stable request/result contracts.
- [x] Add an allowlisted action registry.
- [x] Add per-action explicit confirmation gates.
- [x] Separate deterministic local command routing from AI.
- [x] Add persistent, bounded SQLite conversation history.
- [x] Add a provider protocol and provider-independent planning layer.
- [x] Validate structured model output and reject unregistered actions.
- [x] Add unit tests for core safety, memory, and planning behavior.

## Next: connect a real model provider

- [ ] Add a Gemini adapter behind the provider protocol.
- [ ] Move model names, API key, timeouts, and generation settings to
      configuration/environment variables.
- [ ] Add provider retry/fallback policy without hiding hard failures.
- [ ] Wire the brain to memory and the action registry through one runtime.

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
- [ ] Add cancellable execution, timeouts, audit events, and recovery behavior.
- [ ] Add proactive features only after permissions and user controls exist.

## Release readiness

- [ ] Add dependency manifest and setup guide for the full application.
- [ ] Add end-to-end tests on Windows 11.
- [ ] Verify microphone, speakers, browser, clipboard, and window control.
- [ ] Document data storage, permissions, and how to disable/remove memory.
