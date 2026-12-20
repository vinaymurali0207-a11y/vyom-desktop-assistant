# Vyom V2 Roadmap

## Foundation — in progress

- [x] Define stable request/result contracts.
- [x] Add an allowlisted action registry.
- [x] Add per-action explicit confirmation gates.
- [x] Separate deterministic local command routing from AI.
- [x] Add persistent, bounded SQLite conversation history.
- [x] Add unit tests for the core safety and memory behavior.

## Next: assistant brain and provider boundary

- [ ] Define a provider protocol so Gemini can be replaced without rewriting
      the runtime.
- [ ] Parse structured model output defensively; reject unknown action names,
      malformed arguments, and free-form executable instructions.
- [ ] Add retry, timeout, fallback, and clear user-facing error handling.
- [ ] Keep model planning separate from action execution.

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
