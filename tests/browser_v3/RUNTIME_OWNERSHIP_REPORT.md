# Browser V3 Runtime Ownership Report

**Generated:** 2026-08-02  
**Purpose:** Document complete runtime architecture and ownership of browser resources

---

## Executive Summary

The Vyom system has **TWO PARALLEL BROWSER SUBSYSTEMS**:

1. **V2 (Legacy)**: `browser/controller.py` - Direct Playwright usage
2. **V3 (New)**: `browser/v3/manager.py` - Centralized BrowserManager

**Critical Finding:** Both subsystems can launch Chrome simultaneously, creating potential conflicts.

---

## Call Graph Architecture

```
Voice Command
    ↓
Planner
    ↓
Router
    ↓
Executor
    ↓
MediaController
    ↓
Browser Actions (actions/browser.py)
    ↓
    ├─→ V2 Path: browser/controller.py (if USE_V3_BROWSER=false)
    │       ↓
    │   Playwright (direct)
    │
    └─→ V3 Path: get_browser_manager() (if USE_V3_BROWSER=true)
            ↓
        BrowserManager (singleton)
            ↓
        Playwright (centralized)
```

---

## BrowserManager Instantiation Analysis

### Singleton Pattern

**Location:** `browser/v3/manager.py:1280-1284`

```python
# Global instance
_browser_manager: Optional[BrowserManager] = None

def get_browser_manager(config: Optional[BrowserConfig] = None) -> BrowserManager:
    """Get or create global browser manager instance."""
    global _browser_manager
    if _browser_manager is None:
        _browser_manager = BrowserManager(config)
    return _browser_manager
```

**Status:** ✅ **Singleton** - Only one instance per process

### Instantiation Points

| File | Line | Context | Purpose |
|------|------|---------|---------|
| `actions/browser.py` | 12 | Import | Browser actions |
| `browser/controller.py` | 30 | Conditional import | V2 controller (if USE_V3_BROWSER=true) |
| `sites/google.py` | 26 | Adapter creation | Google adapter |
| `sites/youtube.py` | 26 | Adapter creation | YouTube adapter |
| `tests/browser_v3/quick_validation.py` | 49 | Test setup | Validation tests |
| `tests/browser_v3/stress_test.py` | 149 | Test setup | Stress tests |
| `tests/browser_v3/test_persistent_sessions.py` | 53 | Test setup | Persistent session tests |
| `tests/browser_v3/test_session_persistence.py` | 36 | Test setup | Session persistence tests |
| `tests/browser_v3/test_runtime_audit.py` | 14 | Test fixture | Runtime audit tests |

**Total Instantiation Points:** 9 (all via `get_browser_manager()`)

---

## Playwright Ownership Analysis

### Files Using Playwright Directly

| File | Matches | Purpose |
|------|---------|---------|
| `browser/controller.py` | 22 | V2 controller (legacy) |
| `browser/v3/manager.py` | 16 | V3 manager (centralized) |
| `browser/v3/adapters/spotify.py` | 14 | Spotify adapter |
| `browser/v3/adapters/youtube.py` | 6 | YouTube adapter |
| `browser/v3/recovery_manager.py` | 6 | Recovery manager |
| `browser/v3/adapters/google.py` | 4 | Google adapter |
| `browser/v3/health_monitor.py` | 3 | Health monitoring |
| `browser/v3/queue.py` | 2 | Queue operations |
| `browser/v3/selectors.py` | 2 | Selector building |
| `core/coordinator.py` | 1 | Core coordination |
| `core/media_controller.py` | 1 | Media control |

**Total Files:** 11

**Critical Finding:** V2 controller (`browser/controller.py`) has its own Playwright instance, independent of V3.

---

## Browser Launch Paths

### 1. Playwright launch() Calls

| File | Line | Context | Owner |
|------|------|---------|-------|
| `browser/controller.py` | 917 | `playwright.chromium.launch(**launch_options)` | V2 Controller |
| `browser/v3/manager.py` | 187 | `browser_type.launch(**launch_args)` | V3 Manager |

**Duplicate Launch Paths:** 2 (V2 and V3 can both launch)

### 2. Playwright connect_over_cdp() Calls

| File | Line | Context | Owner |
|------|------|---------|-------|
| `browser/controller.py` | 242 | `playwright.chromium.connect_over_cdp()` | V2 Controller |
| `browser/v3/manager.py` | 240 | `browser_type.connect_over_cdp()` | V3 Manager (EXISTING mode) |
| `browser/v3/manager.py` | 314 | `browser_type.connect_over_cdp()` | V3 Manager (DEDICATED mode) |
| `browser/v3/recovery_manager.py` | 316 | `browser_type.connect_over_cdp()` | V3 Recovery |

**Duplicate CDP Paths:** 4 (V2 and V3 can both connect)

### 3. subprocess.Popen Chrome Launches

| File | Line | Context | Purpose |
|------|------|---------|---------|
| `browser/v3/manager.py` | 302 | `subprocess.Popen(chrome_args)` | V3 persistent session |
| `browser/controller.py` | 1166 | `subprocess.Popen(args)` | V2 user browser launch |
| `actions/browser.py` | 267 | `subprocess.Popen([executable, flag])` | Incognito window |
| `actions/process_window_manager.py` | 253 | `subprocess.Popen(command)` | Process restart |
| `core/action_executor.py` | 170 | `subprocess.Popen([sys.executable, str(path)])` | Python script |
| `core/app_manager.py` | 230 | `subprocess.Popen(exe)` | App launch |
| `tests/test_browser_controller.py` | 190, 208 | Mocked | Test mocks |

**Chrome-specific Launches:** 2 (V3 manager.py:302, V2 controller.py:1166)

**Duplicate Chrome Launch Paths:** 2 (V2 and V3 can both launch Chrome)

---

## Context/Page Creation Analysis

### new_context() Calls

| File | Line | Context | Owner |
|------|------|---------|-------|
| `browser/controller.py` | 246 | `browser.new_context()` | V2 Controller |
| `browser/controller.py` | 918 | `controlled_browser.new_context()` | V2 Controller |
| `browser/v3/manager.py` | 190 | `await self._browser.new_context()` | V3 Manager (standard) |
| `browser/v3/manager.py` | 244 | `await self._browser.new_context()` | V3 Manager (CDP connect) |
| `browser/v3/manager.py` | 320 | `await self._browser.new_context()` | V3 Manager (persistent) |
| `browser/v3/manager.py` | 921 | `await self._browser.new_context()` | V3 Manager (recovery) |
| `browser/v3/recovery_manager.py` | 322 | `await manager._browser.new_context()` | V3 Recovery |

**Total new_context() calls:** 7 (2 V2, 5 V3)

### new_page() Calls

| File | Line | Context | Owner |
|------|------|---------|-------|
| `browser/controller.py` | 504 | `context.new_page()` | V2 Controller |
| `browser/controller.py` | 919 | `context.new_page()` | V2 Controller |
| `browser/controller.py` | 1281 | `context.new_page()` | V2 Controller |
| `browser/v3/manager.py` | 197 | `await self._context.new_page()` | V3 Manager (standard) |
| `browser/v3/manager.py` | 254 | `await self._context.new_page()` | V3 Manager (CDP connect) |
| `browser/v3/manager.py` | 330 | `await self._context.new_page()` | V3 Manager (persistent) |
| `browser/v3/manager.py` | 922 | `await self._context.new_page()` | V3 Manager (recovery) |
| `browser/v3/manager.py` | 940 | `await self._context.new_page()` | V3 Manager (recovery) |
| `browser/v3/manager.py` | 1087 | `await self._context.new_page()` | V3 Manager (open_new_tab) |
| `browser/v3/manager.py` | 1131 | `await self._context.new_page()` | V3 Manager (close_tab) |
| `browser/v3/recovery_manager.py` | 331 | `await manager._context.new_page()` | V3 Recovery |
| `tests/test_browser_controller.py` | 56 | `new_page()` | Test mock |

**Total new_page() calls:** 12 (3 V2, 9 V3)

---

## Direct Browser Launch Methods

### os.startfile() Calls (Windows)

| File | Line | Context | Purpose |
|------|------|---------|---------|
| `actions/file_manager.py` | 897 | `os.startfile(str(path))` | Open file |
| `actions/file_manager.py` | 911 | `os.startfile(str(path))` | Open folder |
| `browser/controller.py` | 1146 | `os.startfile(target)` | Open URL in browser |
| `commands/screenshot.py` | 135 | `os.startfile(str(folder))` | Open screenshots |
| `commands/screenshot.py` | 159 | `os.startfile(str(latest))` | Open screenshot |
| `core/action_executor.py` | 172 | `os.startfile(str(path))` | Open file |
| `core/app_manager.py` | 185, 188, 192, 200, 212 | `os.startfile(...)` | Open apps/folders |
| `tests/test_power_screenshot_browser.py` | 71 | Mocked | Test mock |

**Total os.startfile() calls:** 10 (1 browser-related: controller.py:1146)

### webbrowser.open() Calls

**Total:** 0 (none found)

### chrome.exe References

| File | Line | Context | Purpose |
|------|------|---------|---------|
| `browser/controller.py` | 36 | `"process_name": "chrome.exe"` | Browser config |
| `browser/controller.py` | 45 | `"chrome.exe"` | Executable alias |
| `browser/controller.py` | 48-50 | `chrome.exe` paths | Executable paths |
| `browser/v3/manager.py` | 384-386 | `chrome.exe` paths | Executable detection |
| `tests/test_browser_controller.py` | 176, 196, 204, 214 | `chrome.exe` | Test strings |
| `tests/test_planner_validation.py` | 141, 166 | `chrome.exe` | Test data |

**Total chrome.exe references:** 10 (4 V2, 2 V3, 4 tests)

---

## Critical Findings

### 1. Duplicate Browser Launch Paths

**Issue:** Both V2 and V3 can launch Chrome independently.

| Path | Owner | Method |
|------|-------|--------|
| V2 | `browser/controller.py:917` | `playwright.chromium.launch()` |
| V3 | `browser/v3/manager.py:187` | `browser_type.launch()` |
| V2 | `browser/controller.py:242` | `playwright.chromium.connect_over_cdp()` |
| V3 | `browser/v3/manager.py:240,314` | `browser_type.connect_over_cdp()` |
| V2 | `browser/controller.py:1166` | `subprocess.Popen(chrome)` |
| V3 | `browser/v3/manager.py:302` | `subprocess.Popen(chrome)` |

**Risk:** If both subsystems are active, they may:
- Launch multiple Chrome processes
- Create port conflicts (both use port 9222)
- Create resource leaks
- Cause unpredictable behavior

### 2. BrowserManager is Singleton

**Status:** ✅ Correct

- Global instance in `browser/v3/manager.py`
- All callers use `get_browser_manager()`
- Only one instance per process

### 3. No Other Modules Launch Playwright Directly

**Status:** ✅ Correct

- Only `browser/controller.py` (V2) and `browser/v3/manager.py` (V3) launch Playwright
- Adapters use BrowserManager, not direct Playwright
- No other modules create Browser, Context, or Page directly

### 4. V2 Controller Still Active

**Issue:** V2 controller (`browser/controller.py`) is still in use.

**Evidence:**
- 22 Playwright references
- Direct launch() and connect_over_cdp() calls
- subprocess.Popen Chrome launches
- Used when `USE_V3_BROWSER=false` (default)

**Recommendation:** Deprecate V2 controller once V3 is fully validated.

---

## Runtime Ownership Summary

### BrowserManager Ownership

| Aspect | Status | Details |
|--------|--------|---------|
| Singleton | ✅ Yes | Global instance via `get_browser_manager()` |
| Instantiation Points | 9 | All via singleton pattern |
| Duplicate Instances | ❌ No | Only one per process |

### Playwright Ownership

| Aspect | Status | Details |
|--------|--------|---------|
| V3 Owner | ✅ Single | BrowserManager only |
| V2 Owner | ⚠️ Separate | browser/controller.py |
| Duplicate Owners | ⚠️ Yes | V2 and V3 both own Playwright |

### Browser Launch Ownership

| Aspect | Status | Details |
|--------|--------|---------|
| V3 Launch Paths | 3 | launch(), connect_over_cdp() (2), subprocess.Popen |
| V2 Launch Paths | 3 | launch(), connect_over_cdp(), subprocess.Popen |
| Duplicate Launches | ⚠️ Yes | Both can launch Chrome |

### Context/Page Creation Ownership

| Aspect | Status | Details |
|--------|--------|---------|
| V3 Context Creation | 5 | All in manager.py or recovery_manager.py |
| V2 Context Creation | 2 | Both in controller.py |
| V3 Page Creation | 9 | All in manager.py or recovery_manager.py |
| V2 Page Creation | 3 | All in controller.py |

---

## Recommendations

### 1. Eliminate V2 Controller

**Action:** Remove `browser/controller.py` once V3 is fully validated.

**Rationale:**
- Eliminates duplicate browser launch paths
- Removes port conflict risk
- Centralizes all browser operations
- Simplifies architecture

### 2. Enforce V3 Only Mode

**Action:** Set `USE_V3_BROWSER=true` by default or remove the flag.

**Rationale:**
- Prevents accidental V2 usage
- Ensures single browser ownership
- Guarantees consistent behavior

### 3. Add Browser Launch Guard

**Action:** Add check to prevent both V2 and V3 from launching simultaneously.

**Rationale:**
- Prevents resource conflicts
- Provides clear error if both are active
- Protects against accidental dual-launch

### 4. Document Browser Mode

**Action:** Clearly document which browser mode (DEDICATED, EXISTING, AUTO) should be used.

**Rationale:**
- Ensures consistent configuration
- Prevents mode confusion
- Clarifies ownership model

---

## Conclusion

**BrowserManager is correctly implemented as a singleton.**

**However, the system has TWO parallel browser subsystems:**

1. **V3 (BrowserManager):** Centralized, singleton, properly owned
2. **V2 (BrowserController):** Separate, independent, still active

**Critical Issue:** Both can launch Chrome, creating potential conflicts.

**Resolution Required:** Deprecate V2 controller to eliminate duplicate browser ownership.

---

**Report Generated By:** Runtime Ownership Audit  
**Audit Date:** 2026-08-02  
**Report Version:** 1.0
