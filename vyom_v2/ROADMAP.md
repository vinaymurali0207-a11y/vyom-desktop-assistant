# Vyom V2 Roadmap

## Core and voice foundation — implemented

- [x] Define stable request/result/command-plan contracts.
- [x] Add an allowlisted action registry and input validators.
- [x] Add per-action explicit confirmation gates and one-time approvals.
- [x] Add persistent, bounded SQLite conversation history.
- [x] Add provider-independent AI planning and strict JSON validation.
- [x] Add configurable Gemini provider with bounded timeout and transient retries.
- [x] Add 16 kHz mono microphone recorder and Sarvam Saaras v4 STT.
- [x] Add Edge TTS provider and temporary audio cleanup.
- [x] Add allowlisted app, browser, typing, clipboard, screenshot, and window skills.
- [x] Add deterministic command parsing that preserves dictated text case.
- [x] Add memory reset with explicit approval.
- [x] Add console approval prompt and `python -m vyom_v2` entry point.
- [x] Add Windows CI that installs V2 requirements and runs unit tests.

## Remaining: real-device hardening

- [ ] Run full setup and live microphone/API test on the developer's Windows PC.
- [ ] Add graceful microphone-device selection and voice activity detection.
- [ ] Add reliable STT timeout/error handling and optional fallback provider.
- [ ] Add structured action audit events without recording sensitive payloads.
- [ ] Test clipboard behavior, UAC prompts, multi-monitor screenshots, and window
      shortcuts on Windows 11.
- [ ] Add session selection and a clear-memory confirmation summary.

## Vision and bounded autonomy

- [ ] Add an opt-in screenshot/vision adapter with explicit capture controls.
- [ ] Add visual understanding for the current screen; do not capture or analyze
      the desktop without an explicit user request.
- [ ] Add visible multi-step plans, step-by-step approvals, cancellation, and
      recovery behavior.
- [ ] Add proactive features only after permissions and user controls exist.

## Release readiness

- [ ] Add full end-to-end tests on the developer's physical devices.
- [ ] Document API costs and memory controls.
- [ ] Merge V2 to main only after local verification and review.
