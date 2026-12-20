# Vyom V2 Roadmap

## Core and voice foundation — implemented

- [x] Define stable request/result/command-plan contracts.
- [x] Add an allowlisted action registry and input validators.
- [x] Add per-action explicit confirmation gates.
- [x] Add persistent, bounded SQLite conversation history.
- [x] Add provider-independent AI planning and strict JSON validation.
- [x] Add configurable Gemini provider using the Interactions API.
- [x] Add one-time approval lifecycle with expiry and cancellation.
- [x] Add 16 kHz mono microphone recorder.
- [x] Add Sarvam Saaras v4 STT and configurable language.
- [x] Add Edge TTS provider and temporary audio cleanup.
- [x] Add allowlisted app, browser, typing, clipboard, screenshot, and window skills.
- [x] Add deterministic command parsing that preserves dictated text case.
- [x] Add console approval prompt and runnable `python -m vyom_v2` entry point.
- [x] Add Windows CI and fake-device/provider unit tests.

## Next: hardening the runnable assistant

- [ ] Run the complete V2 setup and live microphone/API test on the developer's PC.
- [ ] Add timeouts and bounded retries for provider operations.
- [ ] Add graceful microphone-device selection and voice activity detection.
- [ ] Add a secure memory reset/clear command and configurable session IDs.
- [ ] Add structured action audit events without recording sensitive payloads.
- [ ] Test clipboard behavior, UAC prompts, multi-monitor screenshots, and window
      shortcuts on Windows 11.

## Vision and bounded autonomy

- [ ] Add an opt-in screenshot/vision adapter with explicit capture controls.
- [ ] Add OCR/visual understanding only after capture permissions are clear.
- [ ] Add visible multi-step plans, step-by-step approvals, cancellation, and
      recovery behavior.
- [ ] Add proactive features only after permissions and user controls exist.

## Release readiness

- [ ] Add full end-to-end tests on Windows 11 and the developer's physical devices.
- [ ] Document data storage, permissions, and how to disable/remove memory.
- [ ] Merge V2 to main only after local verification and review.
