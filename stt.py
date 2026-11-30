import json
import os
import threading
import time
import wave
from pathlib import Path

import numpy as np
import requests
import sounddevice as sd
from scipy.io.wavfile import write

from config import (
    MICROPHONE_DEVICE_INDEX,
    MICROPHONE_MIN_PEAK,
    RECORDING_FLUSH_DELAY_MS,
    RECORDING_START_DELAY_MS,
    SARVAM_API_KEY,
)
from tts import wait_for_tts_idle

DURATION = 5
SAMPLERATE = 16000
CHANNELS = 1
DTYPE = "int16"
INPUT_FILE = Path("input.wav")
LANGUAGE_CODE = "en-IN"
MIME_TYPE = "audio/wav"
TIMEOUT = 60
BYTES_PER_SAMPLE = 2
EXPECTED_FRAMES = DURATION * SAMPLERATE
EXPECTED_FILE_SIZE = 44 + EXPECTED_FRAMES * CHANNELS * BYTES_PER_SAMPLE
MIN_USABLE_PEAK = int(MICROPHONE_MIN_PEAK)
MIN_RECORDING_SECONDS = DURATION - 0.25

_RECORDING_LOCK = threading.Lock()


def _mask_secret(value):
    if not value:
        return "<missing>"
    if len(value) <= 8:
        return "<set>"
    return value[:4] + "..." + value[-4:]


def _print_windows_microphone_permission_state():
    if os.name != "nt":
        return

    try:
        import winreg

        key_path = (
            "Software\\Microsoft\\Windows\\CurrentVersion\\"
            "CapabilityAccessManager\\ConsentStore\\microphone"
        )
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            try:
                value, _ = winreg.QueryValueEx(key, "Value")
            except OSError:
                value = "<not set>"

        print("\nWindows microphone permission:\n")
        print(f"Current user microphone consent = {value}")
    except Exception as exc:
        print("\nWindows microphone permission check unavailable:\n")
        print(exc)


def _safe_int(value, default=-1):
    try:
        return int(value)
    except Exception:
        return default


def _device_to_dict(device, fallback_index):
    try:
        info = dict(device)
    except Exception:
        info = {}

    info.setdefault("index", fallback_index)
    info.setdefault("name", f"Device {fallback_index}")
    info.setdefault("max_input_channels", 0)
    return info


def _is_loopback_or_output_name(name):
    lowered = name.lower()
    blocked_terms = [
        "stereo mix",
        "what u hear",
        "loopback",
        "output",
        "speaker",
        "headphones",
        "sound mapper - output",
    ]
    return any(term in lowered for term in blocked_terms)


def _audio_levels(audio):
    samples = np.asarray(audio)
    if not samples.size:
        return 0, 0.0, 0.0

    float_samples = samples.astype(np.float64)
    abs_samples = np.abs(float_samples)
    peak = int(np.max(abs_samples))
    average = float(np.mean(abs_samples))
    rms = float(np.sqrt(np.mean(np.square(float_samples))))
    return peak, average, rms


def _list_input_devices():
    try:
        devices = sd.query_devices()
    except Exception as exc:
        print("\nMicrophone enumeration failed:\n")
        print(exc)
        return []

    input_devices = []
    for position, raw_device in enumerate(devices):
        device = _device_to_dict(raw_device, position)
        index = _safe_int(device.get("index"), position)
        max_input_channels = _safe_int(device.get("max_input_channels"), 0)
        if max_input_channels <= 0:
            continue

        input_devices.append({
            "index": index,
            "name": str(device.get("name", f"Device {index}")),
            "max_input_channels": max_input_channels,
            "default_samplerate": device.get("default_samplerate"),
            "hostapi": device.get("hostapi"),
            "raw": device,
        })

    return input_devices


def _print_available_microphones():
    print("\nAvailable input devices:\n")
    devices = _list_input_devices()
    if not devices:
        print("No input devices reported by sounddevice.")
        return

    for device in devices:
        print(
            f"[{device['index']}] {device['name']} "
            f"(max_input_channels={device['max_input_channels']}, "
            f"default_samplerate={device['default_samplerate']})"
        )


def _default_input_index():
    try:
        default_device = sd.default.device
        default_input = default_device[0] if isinstance(default_device, (list, tuple)) else default_device
        default_input = _safe_int(default_input, -1)
        if default_input >= 0:
            return default_input
    except Exception as exc:
        print(f"Default microphone lookup failed: {exc}")

    try:
        default_info = sd.query_devices(kind="input")
        return _safe_int(default_info.get("index"), -1)
    except Exception:
        return -1


def _hostapi_default_inputs():
    indexes = []
    try:
        hostapis = sd.query_hostapis()
    except Exception:
        return indexes

    for hostapi in hostapis:
        index = _safe_int(hostapi.get("default_input_device"), -1)
        if index >= 0 and index not in indexes:
            indexes.append(index)

    return indexes


def _device_can_record(device_index):
    try:
        sd.check_input_settings(
            device=device_index,
            samplerate=SAMPLERATE,
            channels=CHANNELS,
            dtype=DTYPE,
        )
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _candidate_microphones():
    devices = _list_input_devices()
    by_index = {int(device["index"]): device for device in devices}
    ordered = []
    seen = set()

    def add_index(device_index):
        device_index = _safe_int(device_index, -1)
        if device_index < 0 or device_index in seen:
            return
        device = by_index.get(device_index)
        if not device:
            return
        ordered.append(device)
        seen.add(device_index)

    if MICROPHONE_DEVICE_INDEX >= 0:
        add_index(MICROPHONE_DEVICE_INDEX)

    add_index(_default_input_index())
    for hostapi_default in _hostapi_default_inputs():
        add_index(hostapi_default)

    preferred = []
    fallback = []
    for device in devices:
        index = int(device["index"])
        if index in seen:
            continue

        name = device["name"]
        lowered = name.lower()
        if _is_loopback_or_output_name(name):
            continue

        if (
            "microphone" in lowered
            or "mic" in lowered
            or "sound mapper - input" in lowered
            or "primary sound capture" in lowered
        ):
            preferred.append(device)
        else:
            fallback.append(device)

    for device in sorted(preferred + fallback, key=lambda item: int(item["index"])):
        add_index(device["index"])

    return ordered


def _usable_microphones():
    _print_windows_microphone_permission_state()
    _print_available_microphones()

    candidates = _candidate_microphones()
    if not candidates:
        raise RuntimeError("Microphone unavailable: no input devices were found.")

    print("\nMicrophone candidate order:\n")
    usable = []
    first_failure = ""

    for device in candidates:
        device_index = int(device["index"])
        can_record, reason = _device_can_record(device_index)
        print(f"[{device_index}] {device['name']} -> {'usable' if can_record else 'unusable'}")

        if can_record:
            usable.append(device)
            continue

        if not first_failure:
            first_failure = reason
        print(reason)

    if usable:
        return usable

    raise RuntimeError(
        "Microphone unavailable: no candidate input device can record "
        f"{SAMPLERATE} Hz, {CHANNELS} channel, {DTYPE}. First failure: {first_failure}"
    )


def _flush_audio_input():
    try:
        sd.stop()
    except Exception as exc:
        print(f"Audio stop warning: {exc}")

    try:
        sd.wait()
    except Exception as exc:
        print(f"Audio wait warning: {exc}")

    time.sleep(RECORDING_FLUSH_DELAY_MS / 1000.0)


def _record_once(device_index):
    frames = int(DURATION * SAMPLERATE)

    print("\nSpeak now.\n")
    if RECORDING_START_DELAY_MS > 0:
        time.sleep(RECORDING_START_DELAY_MS / 1000.0)

    print(f"\nRecording start: {DURATION} seconds.\n")
    started_at = time.monotonic()
    recording = sd.rec(
        frames,
        samplerate=SAMPLERATE,
        channels=CHANNELS,
        dtype=DTYPE,
        device=device_index,
    )
    sd.wait()
    elapsed = time.monotonic() - started_at

    print("\nRecording stop.\n")
    print(f"Recording elapsed seconds = {elapsed:.2f}")
    return recording, elapsed


def _validate_recording(recording, elapsed):
    peak, average, rms = _audio_levels(recording)

    print("\nRecording details:\n")
    print(f"Sample rate = {SAMPLERATE}")
    print(f"Channels = {CHANNELS}")
    print(f"dtype = {recording.dtype}")
    print(f"Recording shape = {recording.shape}")
    print(f"Max amplitude = {peak}")
    print(f"Average amplitude = {average:.2f}")
    print(f"RMS amplitude = {rms:.2f}")

    valid = True
    expected_samples = EXPECTED_FRAMES * CHANNELS
    if recording.size != expected_samples:
        print("\nWARNING: Recording frame count is not expected.\n")
        print(f"Expected samples = {expected_samples}")
        print(f"Actual samples = {recording.size}")
        valid = False

    if elapsed < MIN_RECORDING_SECONDS:
        print("\nRECORDING FAILURE: recording ended too early.\n")
        print(f"Expected about {DURATION:.2f} seconds, got {elapsed:.2f}.")
        valid = False

    if peak == 0:
        print("\nRECORDING FAILURE: microphone returned only zeros.\n")
        valid = False

    silence_floor = max(1, MIN_USABLE_PEAK // 4)
    if peak < MIN_USABLE_PEAK or rms < silence_floor:
        print("\nRECORDING FAILURE: audio is effectively silent.\n")
        print("Check the selected Windows input microphone and desktop microphone permissions.")
        valid = False

    return valid


def _write_wav(recording):
    write(str(INPUT_FILE), SAMPLERATE, recording)

    print("\nSaved WAV:\n")
    print(f"File path = {INPUT_FILE.resolve()}")

    if not INPUT_FILE.exists():
        print("WAV file was not created.")
        return False

    file_size = INPUT_FILE.stat().st_size
    print(f"File size = {file_size}")

    if file_size < EXPECTED_FILE_SIZE:
        print("\nWARNING: WAV file is smaller than expected.\n")
        print(f"Expected at least = {EXPECTED_FILE_SIZE}")

    return True


def _validate_wav_file():
    if not INPUT_FILE.exists():
        print("\nWAV validation failed: file does not exist.\n")
        return False

    try:
        file_size = INPUT_FILE.stat().st_size
        with wave.open(str(INPUT_FILE), "rb") as wav_file:
            wav_channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            wav_samplerate = wav_file.getframerate()
            frame_count = wav_file.getnframes()
            duration = frame_count / float(wav_samplerate)
    except Exception as exc:
        print("\nWAV validation failed: corrupted WAV file.\n")
        print(exc)
        return False

    print("\nWAV header:\n")
    print(f"Channels = {wav_channels}")
    print(f"Sample rate = {wav_samplerate}")
    print(f"Bit depth = {sample_width * 8}")
    print(f"Frames = {frame_count}")
    print(f"WAV duration = {duration:.2f}")

    valid = True
    if file_size < EXPECTED_FILE_SIZE:
        valid = False
    if wav_channels != CHANNELS:
        print("\nWARNING: WAV channel count does not match request.\n")
        valid = False
    if wav_samplerate != SAMPLERATE:
        print("\nWARNING: WAV sample rate does not match request.\n")
        valid = False
    if sample_width != BYTES_PER_SAMPLE:
        print("\nWARNING: WAV bit depth does not match request.\n")
        valid = False
    if abs(duration - DURATION) > 0.25:
        print("\nWARNING: WAV duration does not match request.\n")
        valid = False

    return valid


def _request_debug_payload(file_size):
    return {
        "url": "https://api.sarvam.ai/speech-to-text",
        "headers": {"api-subscription-key": _mask_secret(SARVAM_API_KEY)},
        "data": {"language_code": LANGUAGE_CODE},
        "files": {
            "file": {
                "filename": INPUT_FILE.name,
                "mime_type": MIME_TYPE,
                "size_bytes": file_size,
            }
        },
        "timeout": TIMEOUT,
    }


def _send_to_sarvam():
    if not SARVAM_API_KEY:
        print("\nUPLOAD FAILED: SARVAM_API_KEY is missing.\n")
        return ""

    if not _validate_wav_file():
        print("\nUPLOAD FAILED: WAV validation failed.\n")
        return ""

    file_size = INPUT_FILE.stat().st_size
    request_debug = _request_debug_payload(file_size)

    print("\nRequest payload:\n")
    print(json.dumps(request_debug, indent=2))

    try:
        with INPUT_FILE.open("rb") as audio_file:
            files = {"file": (INPUT_FILE.name, audio_file, MIME_TYPE)}
            response = requests.post(
                request_debug["url"],
                headers={"api-subscription-key": SARVAM_API_KEY},
                files=files,
                data={"language_code": LANGUAGE_CODE},
                timeout=TIMEOUT,
            )
    except requests.RequestException as exc:
        print("\nUPLOAD FAILED:\n")
        print(exc)
        print("\nFailed request information:\n")
        print(json.dumps(request_debug, indent=2))
        return ""

    print("\nSTATUS CODE:\n")
    print(response.status_code)

    try:
        result = response.json()
    except ValueError:
        print("\nSARVAM RESPONSE WAS NOT JSON:\n")
        print(response.text)
        return ""

    print("\nSARVAM RESPONSE:\n")
    print(result)

    if not response.ok:
        print("\nUPLOAD FAILED: Sarvam returned an error status.\n")
        print("\nFailed request information:\n")
        print(json.dumps(request_debug, indent=2))
        return ""

    transcript = result.get("transcript", "")
    if transcript is None:
        transcript = ""

    transcript = str(transcript).strip()
    if not transcript:
        print("\nSarvam returned an empty transcript for the uploaded audio.\n")

    return transcript


def _record_validate_and_save(device_index):
    recording, elapsed = _record_once(device_index)
    recording_valid = _validate_recording(recording, elapsed)
    wav_written = _write_wav(recording)
    wav_valid = _validate_wav_file() if wav_written else False
    return recording_valid and wav_written and wav_valid


def _record_with_microphone_fallback():
    microphones = _usable_microphones()

    for position, device in enumerate(microphones):
        device_index = int(device["index"])
        print("\nRecording device:\n")
        print(json.dumps(device["raw"], indent=2, default=str))

        if _record_validate_and_save(device_index):
            return True

        if position < len(microphones) - 1:
            print(
                "\nSelected microphone did not produce usable audio. "
                "Trying the next input device.\n"
            )
            _flush_audio_input()

    print("\nNo available microphone produced usable speech audio.\n")
    return False


def speech_to_text(previous_assistant_reply=""):
    del previous_assistant_reply

    with _RECORDING_LOCK:
        try:
            wait_for_tts_idle()
            _flush_audio_input()

            if not _record_with_microphone_fallback():
                return ""

            print("\nUpload start...\n")
            transcript = _send_to_sarvam()
            print("\nUpload finish.\n")

            return transcript.strip()
        except Exception as exc:
            print("\nSTT ERROR:\n")
            print(exc)
            return ""
