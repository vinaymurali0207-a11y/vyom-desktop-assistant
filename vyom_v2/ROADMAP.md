# Vyom V2 Roadmap

## Core, voice, desktop, and initial vision — implemented

- [x] Define stable request/result/command-plan contracts.
- [x] Add an allowlisted action registry, validators, and one-time approvals.
- [x] Add persistent SQLite memory and approval-protected reset.
- [x] Add provider-independent planning and strict JSON validation.
- [x] Add Gemini provider with bounded timeout/retries and image analysis.
- [x] Add 16 kHz mono microphone recorder and Sarvam Saaras v4 STT.
- [x] Add Edge TTS provider and temporary audio cleanup.
- [x] Add allowlisted app, browser, typing, clipboard, screenshot, and window skills.
- [x] Add deterministic command parsing that preserves dictated text case.
- [x] Add a runnable console entry point and approval prompt.
- [x] Add opt-in current-screen analysis; show a privacy notice before upload.
- [x] Delete temporary screenshot files after vision analysis.
- [x] Add Windows dependency installation and unit-test CI.

## Remaining: real-device hardening

- [ ] Run full setup and live microphone/API test on the developer's Windows PC.
- [ ] Add microphone-device selection and voice activity detection.
- [ ] Add reliable Sarvam STT timeout/error handling and optional fallback provider.
- [ ] Add structured action audit events without recording sensitive payloads.
- [ ] Test clipboard behavior, UAC prompts, multi-monitor screenshots, and
      window shortcuts on Windows 11.
- [ ] Add session selection and a clear-memory confirmation summary.

## Vision and bounded autonomy

- [ ] Add image understanding for user-selected screenshots and files.
- [ ] Add visible multi-step plans, step-by-step approvals, cancellation, and
      recovery behavior.
- [ ] Add proactive features only after permissions and user controls exist.
- [ ] Add current-window context only after explicit user consent.

## Release readiness

- [ ] Add full end-to-end tests on the developer's physical devices.
- [ ] Document API costs and memory controls.
- [ ] Merge V2 to main only after local verification and review.
