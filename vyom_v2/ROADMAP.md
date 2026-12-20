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
- [x] Add microphone recorder, Sarvam Saaras v4 STT, and Edge TTS adapters.
- [x] Ensure temporary input/output audio files are cleaned up.
- [x] Add fake-device/provider tests and Windows CI.

## Next: runnable voice assistant

- [ ] Add an application composition root that builds settings, providers,
      registry, memory, audio adapters, and runtime.
- [ ] Add a visible console approval flow for confirmation-required actions.
- [ ] Add clean start/stop handling and user-controlled session lifecycle.
- [ ] Add bounded timeout/retry behavior and structured logging.
- [ ] Verify live Gemini and Sarvam API access with the developer's local keys.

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
- [ ] Add end-to-end tests on Windows 11 and the developer's physical devices.
- [ ] Verify microphone, speakers, browser, clipboard, and window control.
- [ ] Document data storage, permissions, and how to disable/remove memory.
