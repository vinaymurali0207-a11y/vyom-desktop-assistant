"""Verified Windows media and master-volume controls.

The Windows media-session API is optional on older installations and on
systems with no active media session.  In that case the action is reported as
unsupported instead of claiming that a key press changed state.
"""

import asyncio
import logging
import os
import time


logger = logging.getLogger(__name__)

SUCCESS = "SUCCESS"
NOT_SUPPORTED = "NOT SUPPORTED"
FAILED = "FAILED"
ALREADY = "ALREADY IN DESIRED STATE"


def _result(status, message, **extra):
    result = {
        "success": status in (SUCCESS, ALREADY),
        "status": status,
        "message": message,
    }
    result.update(extra)
    return result


def _audio_endpoint():
    if os.name != "nt":
        raise NotImplementedError
    try:
        from pycaw.pycaw import AudioUtilities
    except ImportError as error:
        raise NotImplementedError("pycaw is not installed") from error
    device = AudioUtilities.GetSpeakers()
    if hasattr(device, "EndpointVolume"):
        return device.EndpointVolume
    interface = device.Activate(
        __import__("pycaw.pycaw", fromlist=["IAudioEndpointVolume"]).IAudioEndpointVolume._iid_,
        __import__("comtypes").CLSCTX_ALL,
        None,
    )
    return interface.QueryInterface(
        __import__("pycaw.pycaw", fromlist=["IAudioEndpointVolume"]).IAudioEndpointVolume
    )


def _volume_value(endpoint):
    return round(float(endpoint.GetMasterVolumeLevelScalar()) * 100)


def get_volume():
    endpoint = _audio_endpoint()
    return _volume_value(endpoint)


def set_volume(level):
    level = max(0, min(100, int(level)))
    try:
        endpoint = _audio_endpoint()
        before = _volume_value(endpoint)
        endpoint.SetMasterVolumeLevelScalar(level / 100.0, None)
        actual = _volume_value(endpoint)
        if abs(actual - level) > 2:
            return _result(FAILED, f"Volume read-back was {actual}%.", value=actual)
        return _result(
            ALREADY if before == actual == level else SUCCESS,
            f"Volume set to {actual}%.",
            value=actual,
        )
    except NotImplementedError:
        return _result(NOT_SUPPORTED, "Windows audio endpoint volume control is not available.")
    except Exception as error:
        logger.debug("Volume control failed", exc_info=True)
        return _result(FAILED, f"Could not set volume: {error}")


def adjust_volume(delta):
    try:
        return set_volume(max(0, min(100, get_volume() + int(delta))))
    except NotImplementedError:
        return _result(NOT_SUPPORTED, "Windows audio endpoint volume control is not available.")
    except Exception as error:
        return _result(FAILED, f"Could not change volume: {error}")


def set_mute(muted):
    try:
        endpoint = _audio_endpoint()
        before = bool(endpoint.GetMute())
        endpoint.SetMute(bool(muted), None)
        actual = bool(endpoint.GetMute())
        if actual != bool(muted):
            return _result(FAILED, "Mute state could not be verified.")
        state = "muted" if actual else "unmuted"
        return _result(
            ALREADY if before == actual else SUCCESS,
            f"Audio {state}.",
            muted=actual,
        )
    except NotImplementedError:
        return _result(NOT_SUPPORTED, "Windows audio mute control is not available.")
    except Exception as error:
        return _result(FAILED, f"Could not change mute state: {error}")


async def _async_run(awaitable):
    """
    Run an awaitable in the current event loop.
    
    This function now expects to be called from an async context.
    The asyncio.run() wrapper has been removed since the application
    now has a single shared event loop.
    """
    return await awaitable


async def _media_session():
    if os.name != "nt":
        raise NotImplementedError
    manager_type = None
    for module_name in (
        "winsdk.windows.media.control",
        "winrt.windows.media.control",
    ):
        try:
            module = __import__(module_name, fromlist=["GlobalSystemMediaTransportControlsSessionManager"])
            manager_type = module.GlobalSystemMediaTransportControlsSessionManager
            break
        except ImportError:
            continue
    if manager_type is None:
        raise NotImplementedError("Windows media-session bindings are not installed")
    manager = await _async_run(manager_type.request_async())
    session = manager.get_current_session()
    if session is None:
        raise NotImplementedError("No active Windows media session")
    return session


def _playback_status(session):
    info = session.get_playback_info()
    status = getattr(info, "playback_status", None)
    return str(getattr(status, "name", status)).lower()


async def media_action(action):
    """Run a media-session action and verify its resulting state."""
    try:
        session = await _media_session()
        before = _playback_status(session)
        methods = {
            "play": "try_play_async",
            "pause": "try_pause_async",
            "next": "skip_next_async",
            "previous": "skip_previous_async",
        }
        method_name = methods.get(action)
        if not method_name or not hasattr(session, method_name):
            return _result(NOT_SUPPORTED, f"Windows media action '{action}' is not supported.")
        accepted = await _async_run(getattr(session, method_name)())
        if accepted is False:
            return _result(FAILED, f"Windows rejected the {action} command.")
        time.sleep(0.15)
        after = _playback_status(session)
        if action == "play" and "playing" not in after:
            return _result(FAILED, "Play was sent but playback did not start.")
        if action == "pause" and "paused" not in after:
            return _result(FAILED, "Pause was sent but playback did not pause.")
        if action in ("next", "previous") and before == after:
            # Track state can remain the same for a one-track queue; the API's
            # accepted result is the only reliable verification in that case.
            return _result(SUCCESS, f"Media {action} command accepted by Windows.")
        return _result(SUCCESS, f"Media {action} applied.")
    except NotImplementedError as error:
        return _result(NOT_SUPPORTED, str(error))
    except Exception as error:
        logger.debug("Media session action failed", exc_info=True)
        return _result(FAILED, f"Could not perform media action: {error}")


def media_action_sync(action):
    """
    Synchronous wrapper for media_action.
    
    This allows the async media_action to be called from synchronous code
    (like the action_executor) by scheduling it on the running event loop.
    
    This should only be called when there is a running event loop.
    """
    try:
        loop = asyncio.get_running_loop()
        future = asyncio.run_coroutine_threadsafe(media_action(action), loop)
        return future.result(timeout=10)
    except RuntimeError:
        # No running loop - fallback to old behavior (shouldn't happen in new architecture)
        logger.warning("No running event loop, media action may fail")
        # Return a failure result
        return _result(FAILED, "No event loop running")
