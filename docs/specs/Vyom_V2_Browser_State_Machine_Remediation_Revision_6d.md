# Vyom V2 Browser State-Machine Remediation Specification, Revision 6d

**Baseline:** `development/vyom-v2` at `a7585cf2d4c7cd1d9fe4ccafee8743d799d64a09` (the exact commit from which the specification-only branch `spec/browser-state-machine-rev6d` was created). This is a design-only revision. No application source, tests, configuration, runtime state, browser profile, or existing branch was changed; no app or browser was run.

## Source status (read this first)

- **Revision 6c (December 15 attachment):** the complete 731-line source document used as the direct base for this revision.
- **Revision 6a and Revision 6b:** both source documents were subsequently located in the conversation files. I re-checked the relevant Phase A/quiescence sections: the 6a rule that Phase A must not directly write `_quiesced`, and must instead call `_recompute_quiescence()`, is preserved in 6b and 6c.
- **Reconciliation limit:** this is a targeted 6c → 6d correction, not a claim that every line of 6a, 6b and 6c has undergone a complete three-way diff. The 6c architecture, decisions, stage order and test coverage are retained unless a 6d change is explicitly identified below.
- **N-01 to N-11:** retained from the 6c correction matrix. This revision adds N-12 to N-14 after re-checking the relevant implementation paths on `development/vyom-v2` at the baseline commit above.

**Legend:** **[V]** verified source fact, **[D]** design decision, **[A]** assumption or runtime unknown. Lines marked ≈ were read earlier and not re-numbered. **Tiers:** **E** essential, **R** recommended, **O** optional. **Test tags:** **[FAKE]** fakes and a controlled scheduler (proves ordering and state logic, **not** real Chrome or Playwright behaviour); **[LINT]** best-effort AST check, never a proof, always paired with a dynamic test; **[UNIT]**; **[HARNESS]** real browser in a disposable profile on loopback fixtures only, never the daily Chrome profile, only after separate authorisation. Changes in this revision are marked **(6d)**; unchanged decisions retain their 6c labels.

**Preserved from 6b:** the transition table, lifecycle model, operation-scope ownership contract, absolute-deadline model, the single `Exclusion` primitive, the driver `stop()` policy, timeouts, and all other 6b decisions not named below. **Stage change:** S2 is now S2.1 → S2.2 → S2.3, with S2.2 and S2.3 swapped relative to 6b (N-05).

---

## 1. Verified source facts

| # | Fact | Location |
|---|---|---|
| F1 | Transition table: NOT_INIT→{STARTING, SHUTDOWN}; STARTING→{READY, FAILED, SHUTDOWN}; READY→{BUSY, RECOVERING, SHUTDOWN}; BUSY→{READY, RECOVERING, SHUTDOWN}; RECOVERING→{READY, FAILED, SHUTDOWN}; FAILED→{RECOVERING, SHUTDOWN, STARTING}; SHUTDOWN→{NOT_INIT}. | `state.py:177-214` |
| F2 | Legacy `shutdown()` sets SHUTDOWN (995), awaits `self._queue.wait_until_empty(timeout=10)` (998), cleans up resources (≈1002-1034), sets NOT_INIT (1035), and swallows all exceptions (1037). It sets no flag that stops new operations. | `manager.py:990-1037` |
| F3 | `_disconnect_external_browser` nulls references first, then `await self._playwright.stop()` inside `try/except Exception: pass`. | `manager.py:≈654-672` |
| F4 | Resource attributes are written by `__init__`, `_launch_browser` (≈282-314), `_connect_existing_browser` (≈497-561), `_disconnect_external_browser`, recovery callbacks (≈1882-1968) and tab verbs. **No public method writes them** (re-verified by AST). The recovery callbacks are reached only through the recovery manager from `ensure_healthy` and `_navigate_impl`. | `manager.py` |
| F5 | `_session_id = uuid4()` once per manager (107); `initialize` builds the session early (229); `BrowserSession.__init__` calls `_load()` (`session.py:76`). | |
| F6 | `ensure_healthy()` has **17 call sites**: the wrapper `_execute_through_queue` (1091) and **16 inside verb impls** (1239, 1356, 1375, 1411, 1467, 1517, 1556, 1604, 1619, 1637, 1670, 1716, 1730, 1744, 1761, 1797). **Re-verified by AST: every one of the 17 is in the wrapper or in a method passed to `_execute_through_queue`.** It raises `HealthCheckFailed` for non-READY/BUSY states (1152). | `manager.py` |
| F7 | Only navigate, click and type_text set state: BUSY at 1248, 1419, 1475; READY at 1290, 1430, 1486 and failure handlers 1326, 1438, 1494. | |
| F8 | Exactly 23 queued verbs: `navigate`, `reload`, `go_back`, `go_forward`, `click`, `type_text`, `get_text`, `get_attribute`, `count_locator`, `wait_locator`, `locator_inner_html`, `press_key`, `execute_javascript`, `take_screenshot`, `page_content`, `page_wait_for_load_state`, `query_selector_all`, `open_new_tab`, `close_tab`, `switch_tab`, `minimize_window`, `restore_window`, `refresh_page`. `page_evaluate` and `query_selector` are thin wrappers over queued verbs (1751-1753). | |
| F9 | `_navigate_impl` is self-recursive via `retry_action`; `_recover_browser` (dedicated path) calls `initialize()` and `navigate()`. | |
| F10 | Timeouts (s): `navigation_timeout=30`, `click_timeout=5`, `typing_timeout=5`, `element_timeout=10`, `recovery_timeout=20`, `health_check_timeout=5`, `queue_timeout=120`, `launch_timeout=30`, `launch_retries=3`. | `config.py:26-60` |
| F11 | `recovery_timeout` is stored but unused (`recovery_manager.py:58`); `health_check_timeout` is unreferenced outside `config.py`; no `wait_for` in `recovery_manager.py`/`health_monitor.py`; `queue_timeout` is used at 1071. | |
| F12 | Default `wait_until="domcontentloaded"`; the second `goto` fallback runs only for `networkidle` (1257-1262). | |
| F13 | Proxy call defaults: click/fill 10 s, `wait_page` 15 s; `_run_async` has a fixed 60 s timeout and no cancel. | `sync_proxy.py` |
| F14 | `_ensure_initialized` branches on `not mgr.is_ready` (≈82); `close_browser` returns True regardless (143-148) and calls `_run_async(mgr.shutdown())` (147). | |
| F15 | `ensure_chrome_window` touches no Playwright resource. | |
| F16 | `psutil` is already a production dependency. | |
| F17 | `max_retries` is documented "recovery attempts per failure" but never enforced. | `recovery_manager.py:49-57` |
| F18 | Two `async_playwright().start()` sites (282, 1968); three `playwright.stop()` sites (669, 1026, 1958). | |
| F19 | (static read of sandbox Playwright 1.63.0; the user's version is unknown **[A]**) the driver is spawned by `PipeTransport.connect()` and kept only in the private `_proc`; no public API exposes it. | sandbox |
| F20 | (same, re-verified) `__aexit__` is one-shot: a second `stop()` does nothing; `stop_async` closes the driver's stdin and awaits `_stopped_future`, set only after `communicate()` returns. | sandbox |
| F21 | (stdlib, Python 3.12.3; others **[A]**) `ContextVar.reset(token)` raises `RuntimeError` for a used token and `ValueError` for a token from a different Context. `asyncio.Lock` is not used by this specification. | stdlib |
| F22 | `self._loop` is captured at construction on the main loop (`manager.py:69-72`) and reassigned only if None (219); Playwright objects live on the background loop. The foreign-thread dispatch branch (≈1063-1073) uses `self._loop`. | `manager.py` |
| F23 | Legacy code terminates processes: `_kill_chrome_on_port` (called at 685; defined 974; `proc.terminate()` at 983) and `self._chrome_process.terminate()` at 753; reachable only on the non-default launch path (`allow_dedicated_fallback` defaults False, 364). | `manager.py` |
| F24 | (language semantics) `task.cancel()` only requests cancellation and runs no target code; within a synchronous block on one loop no other task can run. `asyncio.Event.wait()` returns immediately if already set. | stdlib |
| F25 | Legacy `shutdown()` calls `set_state(SHUTDOWN)` at 995 and `set_state(NOT_INIT)` at 1035. If the coordinator already set SHUTDOWN, the legacy call raises `InvalidStateError` and the legacy `except` (1037) skips all cleanup, so the legacy release block must be extracted without its state calls. | `manager.py` |
| F26 | The sandbox runs Python 3.12.3; the repo pins no Python version; three test files use parenthesised `with` (≥ 3.10). | Phase 3A |
| **F27 (6c)** | **Every production call into the manager is `_run_async(mgr.<one verb>(...))`** (`sync_proxy.py` lines 83-473), and `_run_async` submits it with `run_coroutine_threadsafe` (55), which creates **one task per call**. The adapter-based `*_async` site functions have **no production callers**; the only `*_async` callers are `handle_local_commands_async` (`coordinator.py:99`, `router.py:188,215`). The V3 adapters (`browser/v3/adapters/*`) make several sequential manager calls from one task but are unused in production. | `sync_proxy.py`, `core/`, `router.py`, `sites/` |
| **F28 (6c)** | **Public methods outside the 23 verbs, `initialize`, `shutdown` and `ensure_healthy`** include read-only status readers that touch `self._page`/`self._browser` without any exclusion: `page_is_closed` (1722), `page_url` (1766), `browser_is_connected` (1772), `capture_runtime_snapshot`, `current_url`, `current_title`, `current_site`, `get_status`, `get_metrics`, `get_logs`, `tabs`, `pages`, `is_ready`, `is_idle`, `state`, plus `set_current_site` (writes only `_current_site`) and the raw-object properties `browser`, `context`, `page` (used only by the unused adapters). | `manager.py` |
| **F29 (6d)** | The current synchronous `get_status()` aggregates manager fields with subsystem reads. `BrowserQueue.get_statistics()` reads `asyncio.Queue.qsize()` and mutable queue fields without a thread lock; `BrowserLogger.get_recent()`/`get_entries()` read `_entries` without a thread lock. `BrowserMetrics.get_all_metrics()`, `BrowserHealthMonitor.get_health_summary()`, `BrowserSession.to_dict()`, and `StateManager.get_state()` do use `threading.Lock`. Manager cached URL/title/site fields and `pages`/`tabs` are not published as one detached, lock-protected snapshot. | `manager.py:1992-2085,2293-2317`; `queue.py:39-58,171-190`; `logger.py:269-305`; `metrics.py:180-187`; `health_monitor.py:403-418`; `session.py:326-336`; `state.py:129-140` |

---

## 2. Lifecycle model

| State | Meaning |
|---|---|
| NOT_INITIALIZED | No resources referenced, no Playwright driver of ours unverified, no lifecycle task running. |
| STARTING | `initialize` in flight (a registered owner entry). |
| READY | Usable, nothing in flight. |
| BUSY | Exactly one operation scope is active. |
| RECOVERING | A scope is verifying or recovering. |
| FAILED | Not usable; no operation may start. Reached only from STARTING or RECOVERING. Productive exits: **STARTING** (re-init after a purge) and **SHUTDOWN**. |
| SHUTDOWN | Shutdown requested, in progress, **or finished with `restart_required`** (restart-required / ownership-uncertain). Expressed by the report, not a new state. |

**Transition table: unchanged.** FAILED→RECOVERING stays in the table and unused (a test pins this).

**Invariants:**
- **I1** At most one resource mutator at a time (the `Exclusion`, §4).
- **I2** Resources are mutated only while holding it.
- **I3** Operation transitions only by the operation scope; STARTING/READY(commit)/FAILED(init) only by `initialize`; SHUTDOWN only by shutdown Phase A and `_poison`; NOT_INIT only by the coordinator's Phase C.
- **I4** READY after an uncertain event requires verification.
- **I5** Release only after quiescence, with the exclusion held, after a synchronous detach.
- **I6** NOT_INIT only when every mandatory resource is released or its exit verified.
- **I7** Internal code never calls a public exclusion-acquiring method.
- **I8** Vyom's cleanup, recovery and shutdown never touch the user's Chrome (§9.5).
- **I9** Bounded cleanup absorbs repeated cancellation.
- **I10** Every registering public call is unwound by one idempotent `_finalize(entry)`.
- **I11** `_finalize` removes an entry only after a positively confirmed release.
- **I12** "Registry empty" and `_quiesced` never imply "exclusion free"; freedom is proven only by acquiring the exclusion.
- **I13** No task awaits the shutdown future while it holds the exclusion or is registered.
- **I14** Vyom never signals or terminates any process in the default path.
- **I15 (6c, aligned)** `_quiesced` is set **and** cleared only inside `_recompute_quiescence()`. `_coord_wake` is **set only inside `_recompute_quiescence()`** and **cleared only inside `_coordinator_wait()`** (the coordinator's wait helper). No other code touches either event. The lint and the tests of §12.2 enforce exactly this wording.
- **I16 (6c)** Every registration is immediately followed by a protected `try` whose outer `finally` calls `_finalize(entry)` and **references only names bound before the `try`**.
- **I17** New `browser/v3` code uses `bounded()` (§7.4), never bare `asyncio.wait_for`.
- **I18** A finished coordinator generation is either complete or `restart_required`; there is no "incomplete with retries remaining" outcome.
- **I19 (6c)** `_shutdown_done` is pending **only while** `coordinator_running` or `_phase_a_active` is true (§5.1).
- **I20 (6c)** Every registering call runs in a **dedicated task** and on the owner loop; both are checked before any shared-state mutation (§3.0).
- **I21 (6c)** Every exit path (`exit_*`, the unwind ledger, the init failure path) sets `entry.phase = EXITING` **synchronously, in its first statement**, and contains **no `await` before the absorbing section is entered** (§7.3).

---

## 3. Public-call entry, deadline, registry, scope and finalization

### 3.0 Call context: owner loop and dedicated task (N-06, N-10)

`_assert_call_context(registers)` is the **first statement** of every asynchronous public entry point that touches asyncio state or live Playwright resources (the 23 verbs, public `ensure_healthy`, `initialize`, `shutdown`, `_join_shutdown`, and the live readers in §3.7), **before** the `Deadline`, before registration, and before any registry, event, exclusion or live resource access. Synchronous detached-snapshot getters, scalar `StateManager` getters and the explicit caller-thread window helper are the documented exceptions: they do not call `get_running_loop()` and never bind/rebind `_owner_loop`.

1. **Owner loop:** `loop = asyncio.get_running_loop()`. The first call on the manager binds `_owner_loop = loop` (immutable afterwards). A call on any other loop raises `BrowserReentrancyError("wrong event loop")` **without touching any shared state**. In production the first call comes from the `sync_proxy` background loop **[V: F27]**. The foreign-thread dispatch branch (≈1063-1073) becomes unreachable (a foreign-thread call fails this check first) and **is deleted in S2.1**.
2. **Dedicated task (registering calls only):** `_public_call_marker` (a `ContextVar`) must equal `asyncio.current_task()`, otherwise `BrowserReentrancyError("public call must run in a dedicated task; use run_public_call()")`. The marker is set by `run_public_call(coro)` (below). A child task created by `bounded()` or `ensure_future` inherits the marker value of its *parent* task, so it can never register.
3. **No double registration:** the current task must not already own a live registry entry.

**`run_public_call(coro)`** wraps `coro` in a new task whose first step sets the marker to that task; `sync_proxy._run_async` uses it (S2.1), so **all production calls satisfy the precondition [V: F27]**. Other in-loop callers (tests, the unused adapters, a future agent loop) must use it, one call per task. If the caller task is long-lived, `run_public_call` runs each call in its **own child task** and, when that child is cancelled by shutdown while the parent is not being cancelled (`parent.cancelling() == 0`), raises `BrowserShutdownIncompleteError("cancelled by shutdown")` in the parent instead of propagating `CancelledError`. Shutdown therefore **never cancels an entire caller task**; it cancels only the dedicated call task. (`shutdown()` itself and `_join_shutdown` need loop affinity but not a dedicated task, because they register nothing.)

### 3.1 Absolute request deadline

A `Deadline` is created before registration and any await in every public call that can wait, then passed unchanged to every stage. Rules DR1-DR4: all timeouts via `deadline.sub(...)`; waiting consumes the same budget; cleanup uses `cleanup_budget()` with the only sanctioned overrun being `cleanup_floor`, covered by `proxy_margin`; a stage with no useful budget (< 0.5 s) fails fast with `OperationTimeoutError(stage=…)`. With fail-fast exclusion (S2-S6) the lock wait is zero.

### 3.2 Registry: owner entries only

`_work_tasks: dict[entry_id → _WorkEntry]` holds **owner entries only**. **(6c)** `_WorkEntry` carries everything finalization needs, so finalization never depends on a scope object:
`entry_id, task, kind ∈ {operation, lifecycle, maintenance}, action, phase, token, excl_state, timer, ctx_token, children: set[Task], absorbing: bool, uncertain: bool, cancel_count: int, finalized: bool`.

**Phases:** `REGISTERED → EXCLUSION_WAIT → HELD → PREFLIGHT → PREFLIGHT_RECOVERING → ACTIVE → EXITING → DONE | DONE_UNCERTAIN`. **`CANCELLABLE_PHASES = {REGISTERED, EXCLUSION_WAIT, HELD, PREFLIGHT, PREFLIGHT_RECOVERING, ACTIVE}`**: only these are targets for the coordinator's re-cancel (§5.4). `EXITING` is set synchronously at the start of every exit path (I21).

Cleanup children are never registry entries; each owner keeps its own `children`; no one else holds a child handle.

**`_register_entry(kind, action)`** is one synchronous call that atomically: requires `_assert_call_context(registers=True)` to have passed; **refuses** if `_closing` or `_ownership_uncertain` (verbs and maintenance get `HealthCheckFailed("shutting down")`, F6, or `BrowserRestartRequiredError`; `initialize` is handled by the gate loop, §6); and adds the entry with `task = current_task()`.

**Leave:** only through `_finalize(entry)` on a CLEAN outcome (§3.5).

| Case | Enter | Leave |
|---|---|---|
| Entry failure at exclusion acquire | at call entry | `_finalize` from the outer `finally` |
| Preflight failure | at call entry | `_finalize` after confirmed release |
| Preflight recovery cancelled | at call entry | `_finalize` after children done and release confirmed |
| Operation success or failure | at call entry | `_finalize` at exit |
| Cleanup child | added to the owner's `children` set synchronously at creation | removed by the owner after `child.done()`, before `_finalize` |
| `initialize` | after the gate loop (S4); at call entry in the S2.1 interim | `_finalize` |
| Shutdown caller, coordinator | never registered | n/a |

### 3.3 Registration is immediately protected (N-02)

Everything that can raise synchronously (budget computation, `Deadline` creation) comes **before** `_register_entry`; `_register_entry` is the **last statement before the `try`**; the `finally` calls `self._finalize(entry)`, which needs **only the entry**. Nothing in the `finally` may reference a name bound inside the `try`:

```
async def _execute_through_queue(self, action, func, *args, **kw):
    self._assert_call_context(registers=True)
    budget   = BrowserTimeouts.for_verb(action, kw)       # may raise: nothing registered yet
    deadline = Deadline.start(budget)
    entry    = self._register_entry("operation", action)  # LAST statement before try
    try:
        scope = _OperationScope(self, entry, deadline)    # may raise: the finally below still finalizes the entry
        await scope.enter()                               # unwinds itself (§3.4), then raises
        try:
            result = await func(*args, **kw)
        except BaseException as e:
            await scope.exit_failure(e)                   # §7.1; may replace the exception
            raise
        scope.exit_success()
        return result
    finally:
        self._finalize(entry)                             # only the entry; idempotent; returns an outcome
```
`_finalize(entry)` is synchronous, idempotent, and returns `CLEAN` or `UNCERTAIN`. **It is the only finalization method name**; `finalize_now` of 6b is deleted. The same pattern applies to `initialize` and public `ensure_healthy`.

### 3.4 Operation scope and ownership contract

`_OperationScope` is the only code performing operation transitions, for all 23 verbs; impls and `_navigate_attempt` perform none.

| Transition | Owner (only) |
|---|---|
| READY→BUSY | `scope.enter` (final synchronous block, **no `await` after it**) |
| BUSY→READY (success, ordinary exception) | `scope.exit_*` |
| BUSY→RECOVERING→READY→BUSY | `scope.recover()` |
| READY→RECOVERING→READY or FAILED (preflight) | `scope.enter` |
| BUSY→RECOVERING→READY or FAILED (post-cancel) | `scope.exit_failure` |
| STARTING / READY(commit) / FAILED (init) | `_initialize_locked` |
| any→SHUTDOWN | shutdown Phase A and `_poison` |
| SHUTDOWN→NOT_INIT | coordinator Phase C (`_coordinator_finish`) |

**Unwind ledger** (every row sets `entry.phase = EXITING` synchronously first, I21):

| Failure or cancellation in phase | State | Unwind |
|---|---|---|
| EXCLUSION_WAIT | unchanged | `Exclusion.acquire` guarantees it is not held on failure (§4). |
| HELD, PREFLIGHT | unchanged | `_finalize(entry)`. BUSY is never set. |
| PREFLIGHT_RECOVERING | RECOVERING | Absorbing verification (§7.3) → `RECOVERING→READY` if verified else `→FAILED`; then `_finalize`; a recovery failure becomes `HealthCheckFailed`. |
| `try_set_state(BUSY)` returns False | unchanged | `_finalize`; raise typed. |

After Phase A, `recover()`'s `try_set_state(RECOVERING)` returns False and `recover()` raises `HealthCheckFailed("shutting down")`; the normal exit applies (no transition, since the state is no longer BUSY). BUSY→BUSY is impossible: BUSY is entered only at `enter`'s final block and in `recover`; enforced by the ownership lint plus the transition spy (no attempted BUSY→BUSY, even rejected; before S7 a concurrent caller gets `BrowserBusyError`, never `InvalidStateError`).

### 3.5 Finalization, poison, quiescence and report precedence

**`_finalize(entry)` steps** (each individually protected; ownership state lives on the entry):

| Step | Action | If it fails |
|---|---|---|
| 1 | Cancel `entry.timer` (S6). | Logged only. A stale timer does nothing unless `entry.phase == ACTIVE`. |
| 2 | **Children check** (`entry.children` all done; a raising read counts as not done). | **UNCERTAIN `child_not_done_at_finalize`**: no release, no unregister. |
| 3 | **Release** (only if `excl_state == HELD` and step 2 passed): `Exclusion.release(entry.token)` → `CONFIRMED` / `CONFIRMED_NOT_HELD` / `UNCERTAIN`. | `UNCERTAIN` → **`lock_ownership_uncertain`**. |
| 4 | Reset the `_current_scope` ContextVar if `entry.ctx_token` is set (S2.3 onward). | `RuntimeError`/`ValueError` (F21) → fall back to `set(None)`; warning; **not** an ownership failure. |
| 5 | **Registry removal**, only if step 3 confirmed (or the exclusion was never held). | Exception → **UNCERTAIN `registry_uncertain`**. |
| 6 | **`_recompute_quiescence()`**. | n/a |
| 7 | `entry.phase = DONE` (CLEAN) or `DONE_UNCERTAIN`; return the outcome. | n/a |

**`_poison(reason, entry=None, detail=None)`** (synchronous, never raises, fail-closed):
- **Ownership:** an allowed owner of exactly `_ownership_uncertain`, `_closing=True` and `try_set_state(SHUTDOWN)`.
- **Idempotence:** with an `entry`: if `entry.uncertain`, only append `detail`; else set it and `_uncertain_owners += 1`. With `entry=None`: `_uncertain_owners += 1` once per distinct reason (`_anonymous_poisons`).
- **Effects, in order:** set the flags and counters; `_closing=True`; `try_set_state(SHUTDOWN)`; **`_set_reason(report, reason)`** (below); `self._exclusion.mark_poisoned()` (rejects new acquires and **fails all queued waiters** with `BrowserRestartRequiredError`); `_recompute_quiescence()`; **`_last_report = report`**; **if `not coordinator_running and not _phase_a_active`, `_complete_shutdown_future(report)`** (N-03). It releases nothing.
- New calls are refused with `BrowserRestartRequiredError("Vyom must be restarted: internal ownership state is uncertain. Your Chrome was not touched.")`.

**`_recompute_quiescence()` (the only code touching `_quiesced`; sets `_coord_wake`):**
```
if self._closing and not self._work_tasks and self._uncertain_owners == 0: self._quiesced.set()
else:                                                                       self._quiesced.clear()
self._coord_wake.set()
```
Called from Phase A (end), every `_finalize` (step 6), `_poison`, and Phase C.

**`ShutdownReport` (6c naming):** `complete`, `in_progress`, **`restart_required`** (sticky), `restart_advised` (non-sticky), `epoch`, `generation`, `reason` (primary), `additional_reasons`, `stragglers`, `uncertain_owners`, `driver_exit` ∈ {not_applicable, verified_by_stop, verified_dead_by_liveness, pending, unverified}, `warnings`. The word *terminal* is used only as a category label for reasons that set `restart_required=True`.

**Reasons:**
- *In progress (do not set `restart_required`):* `operation_not_stopped`, `owner_cleanup_in_progress`, `driver_exit_pending`.
- *Restart-required category:* `driver_exit_unverified_restart_required`, `owned_release_failed_restart_required`, `lock_ownership_uncertain`, `child_not_done_at_finalize`, `registry_uncertain` (including an orphan), `lock_not_acquirable`, `coordinator_failed`, `coordinator_cancelled`.

**Reason precedence `_set_reason(report, reason)` (6c, N-08):** (a) if `report.restart_required` is already True, the new reason goes to `additional_reasons` and the primary **never changes**; (b) else if `reason` is in the restart-required category, it becomes the primary reason, sets `restart_required=True`, and replaces any in-progress primary; (c) else (in-progress) it may replace another in-progress primary only. `_publish_progress` calls `_set_reason`, so progress publication can never overwrite a restart-required reason.

### 3.6 Maintenance scope

Public `ensure_healthy()` is a maintenance scope (same phases, no BUSY). In S2.1 the 17 internal call sites (F6) are renamed to `_ensure_healthy_locked()`; S2.3 removes the 16 impl duplicates.

### 3.7 Status readers: owner-loop reads versus synchronous snapshots (N-14)

The phrase **public status reader** covers two different contracts. They must not be mixed:

1. **Live Playwright readers**: `page_is_closed`, `page_url`, `browser_is_connected`, and `capture_runtime_snapshot` inspect live Playwright objects or perform a live runtime probe. They are asynchronous owner-loop APIs. `_assert_call_context(registers=True)` is their first statement, before reading `_page`, `_browser`, `_context`, calling a Playwright method, or touching an asyncio primitive. A live probe that can overlap resource mutation runs as a read-only maintenance scope under the same `Exclusion`; it never sets BUSY. They call `_assert_call_context(registers=True)` first, register as `kind="maintenance"`, and acquire the same `Exclusion` without setting BUSY. The public sync proxy submits the coroutine to the owner loop and waits only from a non-owner thread. A synchronous wait attempted from the owner loop fails immediately with `BrowserReentrancyError`; it never blocks that loop. These reads are not exempt from loop affinity just because they do not mutate resources.

2. **Synchronous status snapshots**: `current_url`, `current_title`, `current_site`, `get_status`, `get_metrics`, `get_logs`, `get_shutdown_report`, `tabs`, and `pages` remain callable from ordinary threads that have **no running event loop**. They must not call `asyncio.get_running_loop()`, inspect Playwright objects, or read mutable owner-loop collections directly. The manager owns a `threading.Lock`-protected, detached `_status_snapshot` containing plain values only (strings, numbers, booleans, `None`, lists/dicts copied recursively, and timestamps/revision metadata). The owner loop builds a complete candidate snapshot without `await`, then swaps it under the lock. A synchronous getter acquires the lock, copies the requested value, and releases it; it never returns a live `Page`, `Browser`, `BrowserContext`, `QueueItem`, `PageState`, `Task`, event, future, or mutable internal collection. The initial snapshot is valid before initialization. `get_status()` reads this snapshot; it must not call `BrowserQueue.get_statistics()` or `BrowserLogger.get_recent()` on the caller thread. Component-level locks in StateManager/Metrics/HealthMonitor/Session do not make the aggregate `get_status()` safe, because the queue and logger currently have no such lock (F29).

The snapshot is **observational and may be stale**. It carries `captured_at` and a monotonically increasing `snapshot_revision`; its values are never proof of live browser health or driver exit. Publish after state/lifecycle transitions, resource attach/detach or recovery, each operation boundary, queue/log/metric updates represented in the public snapshot, and site changes. If the snapshot has not yet been refreshed, report its age; do not silently perform a live Playwright probe inside a synchronous getter.

`is_ready` and `is_idle` may remain scalar cross-thread reads only through the existing `StateManager` methods protected by its `threading.Lock`; their results are instantaneous state observations, not browser-liveness proofs. The `state` property must not expose a mutable `StateManager` to production callers; retain it only for tests/internal diagnostics or replace it with a detached state value. `tabs`/`pages` return detached metadata snapshots, never the manager's internal list or live page objects. Raw `browser` and `context` accessors are test-only. The existing `page` facade may remain, but synchronous metadata such as `.url` reads the detached snapshot and all async actions dispatch to the owner loop. `set_current_site` is a synchronous metadata writer, not a status reader: it must update `_current_site` and publish a new snapshot atomically under the snapshot lock (or be routed through the owner loop); it must not write other manager/resource fields from a foreign thread. Every owner-loop writer of snapshot-backed cache values (`_current_url`, `_current_title`, `_current_site` and page metadata) must use the same publication path, so a getter never races a raw field mutation.

This contract preserves the synchronous API shape while making its thread-affinity and freshness guarantees explicit. No public synchronous getter may opportunistically bind or rebind `_owner_loop`.

---

## 4. Mutual exclusion: one primitive

One concrete `Exclusion` class with an owner record and a FIFO waiter queue; **not** `asyncio.Lock`; not thread-safe.

```
Exclusion.acquire(owner_id, *, wait: bool, timeout: float|None) -> ExclusionToken
    BrowserBusyError            wait=False and (held or waiters exist)
    QueueTimeoutError           wait=True and timeout expires
    BrowserRestartRequiredError poisoned
    BrowserReentrancyError      wrong loop, or owner_id already holds it
Exclusion.release(token) -> CONFIRMED | CONFIRMED_NOT_HELD | UNCERTAIN
Exclusion.mark_poisoned()      # (6c) rejects new acquires; fails all queued waiters immediately
Exclusion.owner(), Exclusion.waiting_count()
```
**Semantics:** FIFO; `release` hands ownership directly to the first live waiter (the owner record changes at release time); `wait=False` fails if held or any waiter exists; a waiter whose future was granted at the instant its cancel or timeout arrives **gives the ownership back before re-raising**, and **if that give-back's release returns `UNCERTAIN` the manager poisons `lock_ownership_uncertain` (6c)**. The queued-waiter wait uses `bounded()` (§7.4). The loop-affinity check here is a second guard; the first is `_assert_call_context` (§3.0).

**Modes (per-call parameter):** operations, maintenance and initialization use `wait=cfg.exclusion_waiting` (False in S2-S6, True from S7); the coordinator **always** uses `wait=True, timeout=phase_b_acquire_timeout`.

**Method classification (6d, refined using F28-F29):**

| Class | Methods |
|---|---|
| **Public, acquire the exclusion** | `initialize` (after the gate loop); the 23 verbs; public `ensure_healthy`; coordinator Phase B; live Playwright readers when they inspect resources (`page_is_closed`, `page_url`, `browser_is_connected`, `capture_runtime_snapshot`) as read-only maintenance scopes |
| **Public wrappers over queued verbs (never register)** | `page_evaluate`, `query_selector` |
| **Public, synchronous detached-snapshot readers (no event-loop requirement)** | `current_url`, `current_title`, `current_site`, `get_status`, `get_metrics`, `get_logs`, `get_shutdown_report`, `tabs`, `pages`; they read only the lock-protected `_status_snapshot` (§3.7), never Playwright objects or owner-loop collections |
| **Public, scalar thread-safe state readers** | `is_ready`, `is_idle`; use only `StateManager`'s lock-protected scalar methods and are not browser-liveness proofs |
| **Public, loop-affine but not resource-owning** | `shutdown()` entry and `_join_shutdown` |
| **Public caller-thread utility** | `ensure_chrome_window`; it touches the OS/window manager only, not Playwright or asyncio state, and does not bind `_owner_loop` |
| **Metadata writer** | `set_current_site`; updates the cached site and publishes the detached snapshot atomically under its lock, without writing resource attributes |
| **Test-only escape hatches** | raw `browser`, `context`, and mutable `state` accessors; **R:** remove from production surface. `page` is the safe `_ManagerPageProxy`, not a raw `Page`; its synchronous metadata comes from the snapshot and its async methods dispatch to the owner loop. |

**Rules:** L1 public methods never call each other (wrappers over queued verbs excepted); L2 internals never call public exclusion-acquiring methods; L3 (6d) **loop affinity and the dedicated-task check run first in every asynchronous public entry that touches asyncio or live Playwright resources (§3.0); synchronous snapshot/scalar readers are explicitly exempt**, so the foreign-thread branch is deleted; L4 shutdown cancels owner entries before waiting for the exclusion; L5 the exclusion is used only through this API; L6 a `ContextVar _internal_depth` makes public verbs raise `BrowserReentrancyError` if called from internals; L7 `_join_shutdown` and `shutdown()` raise `BrowserReentrancyError` for a task that holds the exclusion or owns a live registry entry.

---

## 5. Shutdown: coordinator, Phase A/B/C, quiescence, generations

### 5.1 State, definitions and task ownership (N-03)

| Name | Definition |
|---|---|
| `_shutdown_generation` | Active generation record created synchronously in A1. It owns the generation id, a pre-created plain `ShutdownReport`, its `Future[ShutdownReport]`, `finish_started`, `token_release_attempted`, `snapshot_release_state ∈ {NOT_DETACHED, UNKNOWN, CONFIRMED}`, and a small emergency diagnostic field. The report/future are allocated before coordinator work can fail. |
| `coordinator_running` | `_shutdown_task is not None and not _shutdown_task.done()` |
| `_phase_a_active` | True from A1 until Phase A ends (A7 completes or the Phase A handler runs); **all synchronous** |
| `_shutdown_done` | Alias to `_shutdown_generation.future`, created at A1, completed **exactly once** by the normal or emergency completer (synchronous, idempotent: sets the result only if pending) |
| `_last_report` | the most recent report: in-progress from A1, replaced by the final report, or written by `_poison` |
| `_epoch` | integer, incremented when a **lifecycle attempt begins** (§6) |

**Who completes `_shutdown_done`:** (i) `_coordinator_finish`; (ii) `_emergency_coordinator_finish` or its final `_force_complete_restart_required` guard if ordinary finalization fails; (iii) `_poison` when `not coordinator_running and not _phase_a_active`; and (iv) the Phase A handler. **I19:** `_shutdown_done` is pending only while `coordinator_running` or `_phase_a_active`; the universal teardown checks it.

| Task class | Registry | Cancelled by shutdown? |
|---|---|---|
| Owner entries (dedicated call tasks, §3.0) | `_work_tasks` | **Yes** (Phase A; periodic re-cancel only for entries in `CANCELLABLE_PHASES`) |
| Cleanup children | the owner's `children` | Never by anyone but loop teardown |
| Coordinator task | `_shutdown_task` (never in `_work_tasks`) | Never, except loop teardown (§5.3) |

Joiners wait on `_shutdown_done`, never on the task.

### 5.2 Phase A: one synchronous block inside `shutdown()` (no `await`)

| Step | Action |
|---|---|
| A0 | `_assert_call_context(registers=False)`; verify the caller owns no entry and does not hold the exclusion (L7); single-flight decision (§5.5) chose to start a generation; the block runs inside `try/except` (below). |
| A1 | `_phase_a_active = True`; `generation += 1`; create `_shutdown_generation` with its report and future already allocated; set `_shutdown_done` as its future; `_last_report = initial in-progress report`. |
| A2 | `try_set_state(SHUTDOWN)` (False because already SHUTDOWN is fine). If the state is BUSY, RECOVERING or STARTING while the registry is empty, log an ERROR and continue. |
| A3 | `_closing = True`. |
| A4 | `snapshot = list(_work_tasks.values())`. |
| A5 | Per entry: **(a)** `uncertain`: skip. **(b)** task done but still registered and not uncertain (an orphan): `_poison("registry_uncertain", entry, "orphan_entry")`. **(c)** task not done: `entry.task.cancel()`, `entry.cancel_count += 1` (it cancels only the **dedicated call task**, §3.0). No child is touched. |
| A6 | `_recompute_quiescence()` (the only quiescence write; there is **no** direct `_quiesced` write in Phase A). |
| A7 | Create `_shutdown_task`; `_phase_a_active = False`; return to the caller, which joins `_shutdown_done`. |

**Phase A failure handler (6c):** on any exception in A0-A7: `_phase_a_active = False`; `_poison("coordinator_failed", None, detail)` (which completes the future because there is no coordinator, or leaves it to the coordinator if one was created); return False. Phase A cannot leave `_shutdown_done` pending.

Phase A is race-free because it has no `await` and `task.cancel()` runs no owner code (F24), so no entry can unregister, register or finalize inside it (single event loop, enforced by §3.0 **[A]**).

| Case at Phase A | Result of A6 |
|---|---|
| Zero owners, `_uncertain_owners == 0` | `_quiesced` set; the coordinator goes to Phase B with no grace wait. |
| Live owners | stays clear; each unregisters via `_finalize`, whose recompute sets it when the last leaves. |
| Already-done entries | Clean case: already removed. Orphan: poisoned, bit clear, `registry_uncertain`. |
| Unregistrations around the sequence | None inside the block; afterwards each `_finalize` recomputes, and `_coordinator_wait()` recomputes before every wait, so no wake-up is missed. |

### 5.3 Coordinator

```
async def _coordinator(gen):                           # task created at A7; gen is the record from §5.1
    token = snapshot = outcome = failure = None
    try:
        await self._await_quiescence()                 # §5.4
        if not self._ownership_uncertain:
            token = await self._exclusion.acquire(COORD, wait=True, timeout=phase_b_acquire_timeout)
            snapshot = self._detach_resources_locked()
            gen.snapshot_release_state = UNKNOWN
            outcome = await self._release_snapshot(snapshot)      # S2.1: legacy body; S3: §9 policy
            if outcome positively confirms all mandatory snapshot release and driver-exit requirements:
                gen.snapshot_release_state = CONFIRMED
    except QueueTimeoutError:
        self._poison("lock_not_acquirable")
    except asyncio.CancelledError:
        failure = "coordinator_cancelled"
        raise
    except BaseException:
        failure = "coordinator_failed"
    finally:
        try:
            self._coordinator_finish(gen, token, snapshot, outcome, failure)
        except BaseException as finish_error:
            try:
                self._emergency_coordinator_finish(gen, snapshot, finish_error)
            except BaseException as emergency_error:
                # The final guard uses only pre-created plain fields and the generation Future.
                gen.emergency_detail = repr(emergency_error)
        finally:
            if not gen.future.done():
                self._force_complete_restart_required(gen)
```

**`_coordinator_finish(gen, token, snapshot, outcome, failure)` (6c N-08; hardened in 6d N-13)** is one synchronous, idempotent finalization block. It first checks/sets `gen.finish_started`; a second call returns the already-final report and never releases the token twice. It then follows this order:

1. If `token` is held and `gen.token_release_attempted` is false, set that flag **before** calling `Exclusion.release(token)`. Call release exactly once. Only a documented positive result (`CONFIRMED`, or `CONFIRMED_NOT_HELD` when the primitive proves that exact token is not held) permits Phase C. On `UNCERTAIN` or an unexpected result, immediately `_poison("lock_ownership_uncertain")` and make the report restart-required; on an exception, let the outer guard enter the emergency path. Never retry release under an unknown owner.
2. If `failure` is set, poison the generation. If a resource `snapshot` was detached but `gen.snapshot_release_state != CONFIRMED`, append it to `_quarantine` once before publishing the report.
3. Only when token release is positively confirmed (or the token was never held), `outcome` is complete and no poison exists may Phase C call `try_set_state(NOT_INITIALIZED, allowed_from={SHUTDOWN})`. A rejected transition or exception is a coordinator-finish failure. A successful transition is followed synchronously by `_closing=False` and `_recompute_quiescence()`.
4. Set the final report. A finished generation is either complete or `restart_required`; a coordinator that has encountered a finish-path error is never reported merely as `in_progress`.
5. Publish `_last_report` and complete `gen.future` as the final externally visible action. No fallible work follows future completion.

**N-13 emergency fail-closed rule:** `_coordinator_finish` has an outermost `BaseException` guard around every operation above. `_emergency_coordinator_finish(gen, snapshot, error)` is a separate minimal path that does not call `_coordinator_finish`, `_set_reason`, `_poison`, or a potentially failing report formatter recursively. It:

- sets `_closing=True` and `_ownership_uncertain=True` first, so new registration is refused even if a state transition itself fails;
- preserves any detached snapshot whose `gen.snapshot_release_state != CONFIRMED` in `_quarantine` exactly once; it never retries snapshot release or exclusion release;
- directly mutates the pre-created plain `gen.report`: `complete=False`, `in_progress=False`, `restart_required=True`, `restart_advised=False`, and primary reason `coordinator_finish_failed_restart_required`; error details are secondary warnings and cannot replace that primary reason;
- best-effort poisons the `Exclusion` and attempts `try_set_state(SHUTDOWN)`. Failure of either is recorded, but does not clear `_closing` or `_ownership_uncertain`;
- assigns `_last_report = gen.report` and completes `gen.future` directly if pending. It uses no ordinary report helper.

**Last-resort completion:** even if `_emergency_coordinator_finish` itself raises, the outer `finally` invokes `_force_complete_restart_required(gen)`. That primitive is deliberately limited to setting `_closing=True`, `_ownership_uncertain=True`, the pre-created report's restart-required fields and primary reason, `_last_report`, and `gen.future.set_result(gen.report)` when the future is not already done. It calls no plugins, callbacks, formatters, release methods, state helpers, or logging code. It executes synchronously on the generation's owner loop. The `Future` is generation-owned and cannot be cancelled by joiners (they await it through `shield`); therefore, if `done()` is false, its direct `set_result` is the single final operation. If already done, it leaves the completed result untouched.

If any release, state-transition, poison, report-publication or ordinary future-completion step fails, the externally visible result must be restart-required and the manager must refuse new work. A failed token release is treated as ownership-uncertain; a detached snapshot remains quarantined unless positive release was already recorded. The emergency path never sets NOT_INITIALIZED, never clears `_closing`, never claims `complete=True`, and never signals or terminates Chrome. If the state manager itself cannot record SHUTDOWN, `_closing` plus `_ownership_uncertain` still gate every entry point and the report explicitly requires a Vyom process restart.

The exclusion is released **before** NOT_INITIALIZED is set, `_closing` is cleared and the future completes, all in one synchronous block. The public `shutdown()` returns `report.complete`, **never raises for coordinator failures**, and propagates only the caller's own `CancelledError`. The coordinator future must not remain pending merely because cleanup/reporting failed.
### 5.4 Quiescence wait loop and re-cancel (N-04, N-09)

```
async def _await_quiescence():                         # S2.1: loop WITHOUT re-cancel/advice; S3 adds them
    while True:
        self._recompute_quiescence()
        if self._uncertain_owners > 0 or self._quiesced.is_set(): return
        self._publish_progress()                       # via _set_reason (§3.5); never overwrites restart_required
        (S3) re-cancel: for e in registry if e.phase in CANCELLABLE_PHASES and e.cancel_count < recancel_max
                         and now-last >= recancel_interval: e.task.cancel(); e.cancel_count += 1
        (S3) after straggler_advice_after: report.restart_advised = True      # non-sticky
        await self._coordinator_wait()
async def _coordinator_wait():                         # the ONLY place _coord_wake is cleared (I15)
    self._coord_wake.clear()                           # after the recompute above, before waiting; no lost wake on one loop
    try: await bounded(self._coord_wake.wait(), recancel_interval)
    except TimeoutError: pass
```
**N-09 enforcement:** the re-cancel targets only entries whose `phase ∈ CANCELLABLE_PHASES`. Every exit path sets `phase = EXITING` as its **first synchronous statement** (I21), so an entry in an exit path or in absorbing cleanup is **never** re-cancelled, regardless of `entry.absorbing`. A swallowed cancellation (version hazards, §7.4) is retried up to `recancel_max` (3) times at `recancel_interval` (= `shutdown_grace`, 5 s); after `straggler_advice_after` (60 s) the report sets `restart_advised=True` (non-sticky; cleared if shutdown completes). The coordinator never releases anything while an owner is registered.

### 5.5 Single-flight, epochs and generations (N-01, N-11)

**Predicates (evaluated synchronously at the top of `shutdown()`):**
- `poisoned := _ownership_uncertain`
- `restart_report := _last_report is not None and _last_report.restart_required`
- `completed_condition := _last_report is not None and _last_report.complete and _last_report.epoch == _epoch and state == NOT_INITIALIZED and not _closing and not coordinator_running`

**Decision table (first matching row wins; the rows are exhaustive):**

| # | Condition | Behaviour |
|---|---|---|
| 1 | `coordinator_running` | **Join `_shutdown_done`** through `asyncio.shield`; never cancels it, never re-runs Phase A, never starts a generation. |
| 2 | `poisoned or restart_report` (no coordinator running) | **Return `False`**; no Phase A, no generation. (Restores the 6a/Revision 6 `_ownership_uncertain` row; covers a poison with no generation.) |
| 3 | `completed_condition` | Return `True`. |
| 4 | otherwise | **Start a new generation** (Phase A): includes no generation yet, a report from an earlier epoch, **and a shutdown during or after a failed initialization** (state STARTING/FAILED, report complete for an older epoch). |

Further rows: join cap expires → return `False` (the coordinator continues, report `in_progress`); caller cancelled → the caller's `CancelledError` propagates and the coordinator continues.

**Epoch increments exactly when a lifecycle attempt begins:** in `_initialize_locked` step 3, in the same synchronous block as the successful `try_set_state(STARTING)` (S4); in the S2.1 interim wrapper, immediately before the legacy body runs, and **only if the state is NOT_INITIALIZED or FAILED** at that moment. An `initialize` that returns READY immediately, or is refused, does not bump. Consequence: once a new attempt starts, the previous complete report no longer satisfies `completed_condition`, so a later shutdown starts a generation (the N-01 hole). A first-ever `shutdown()` on a never-initialized manager (epoch 0, no report) starts a generation and completes quickly.

**I18 theorem:** a finished generation is complete or `restart_required`; in-progress is only "coordinator running". `_join_shutdown(deadline)` never starts a generation: `coordinator_running` → await `shield(_shutdown_done)` bounded by `deadline.sub(shutdown_wait_cap)`; else return `_last_report`.

---

## 6. Initialization lifecycle

### 6.1 S2.1 interim

`initialize()` is gated from S2.1: `_assert_call_context(registers=True)`, the §3.3 registration pattern (`kind="lifecycle"`), acquire the exclusion, then **re-check**: if `_closing`, state SHUTDOWN or `_ownership_uncertain` → `_finalize(entry)` and raise `BrowserShutdownIncompleteError` (no join). If the state is NOT_INITIALIZED or FAILED, **`_epoch += 1`**, then call the legacy body unchanged (its own transitions and D5/D8 weaknesses remain until S4).

### 6.2 Gate loop (S4)

```
async def initialize():
    self._assert_call_context(registers=True)
    deadline = Deadline.start(BrowserTimeouts.for_init())
    for attempt in range(3):
        # G1 — exclusion NOT held, NOT registered
        if self._ownership_uncertain: raise BrowserRestartRequiredError
        if self._closing or state == SHUTDOWN:
            report = await self._join_shutdown(deadline)            # lock-free join (L7)
            if self._ownership_uncertain or self._closing or state == SHUTDOWN or (report and report.restart_required):
                raise typed per report (RestartRequired | ShutdownIncomplete)
        # G2
        entry = self._register_entry("lifecycle", "initialize")     # LAST statement before try
        try:
            token = await self._exclusion.acquire(entry.entry_id, wait=cfg.exclusion_waiting,
                                                  timeout=deadline.sub(lock_wait_cap))   # sets entry.token / excl_state
            # G3 — re-check under the exclusion; NO await before this decision
            if self._closing or state == SHUTDOWN or self._ownership_uncertain:
                outcome = self._finalize(entry)
                if outcome is not CLEAN: raise BrowserRestartRequiredError
                continue
            return await self._initialize_locked(entry, deadline)
        finally:
            self._finalize(entry)                                   # idempotent
    raise BrowserBusyError("initialize/shutdown contention")
```
The join happens **only at G1**: never while holding the exclusion, never while registered. `_ensure_initialized` never joins by itself: NOT_INIT, FAILED, SHUTDOWN → `initialize()`; READY/BUSY → public `ensure_healthy()` (a `BrowserBusyError` means an operation is in flight, so it proceeds to the verb call); STARTING/RECOVERING → typed `BrowserBusyError`. A cancelled init surfaces through `_run_async` as `BrowserShutdownIncompleteError("browser shut down during initialization")`.

### 6.3 `_initialize_locked` (S4)

1. By state: READY → return True; STARTING/BUSY/RECOVERING → `BrowserBusyError` (untouched); NOT_INIT/FAILED → continue.
2. **Purge before init:** evaluate any quarantined snapshot (§9.3): pending → `BrowserShutdownIncompleteError("driver exit pending")`; restart-required → `BrowserRestartRequiredError`.
3. `try_set_state(STARTING, allowed_from={NOT_INIT, FAILED})`; **on success, `_epoch += 1` in the same synchronous block**.
4. `candidate_session_id = uuid4()` as a local; `self._session_id`/`self._session` untouched.
5. `_start_playwright_locked`, launch or connect, validate.
6. Build the candidate `BrowserSession`.
7. **Commit point** (synchronous): if `try_set_state(READY, allowed_from={STARTING})`, assign `self._session` and `self._session_id`; otherwise shutdown won: discard the candidate, take the failure path.
8. **Failure path** on any `BaseException`: **first statement `entry.phase = EXITING`**; absorbing cleanup (§7.3) with the §9.3 `driver_stop_wait` bound (a pending driver is quarantined); then `try_set_state(FAILED, allowed_from={STARTING})` unless shutdown owns the state; re-raise the original exception.

---

## 7. Cancellation, precedence, absorption and bounded waits

### 7.1 Scope-exit outcome matrix

Success → `BUSY→READY`. Ordinary exception → `BUSY→READY`. Connection or target loss → `scope.recover`. **Cancellation is classified by §7.2.** External cancellation → `BUSY→RECOVERING` → verify → READY if verified, else one budgeted recovery → READY or FAILED, re-raise `CancelledError`. Internal timeout → same cleanup, then `OperationTimeoutError`. Shutdown cancellation → no verification, no transition.

### 7.2 External cancellation vs internal timeout vs shutdown

**Prerequisite:** Python ≥ 3.11 (`Task.cancelling()`/`uncancel()`). `entry` records `timer_cancel_requests` (0 or 1) when the S6 timer calls `task.cancel()`, and `timer_fired`. Classification, in order:

| # | Condition | Class | Action |
|---|---|---|---|
| 1 | `_closing` | **SHUTDOWN** | no verification, no timeout conversion; re-raise `CancelledError` |
| 2 | `task.cancelling() > entry.timer_cancel_requests` | **EXTERNAL** | cleanup per §7.1; re-raise; never `uncancel()` |
| 3 | `entry.timer_fired` and no other request | **TIMEOUT** | cleanup; `task.uncancel()` once; raise `OperationTimeoutError` |
| 4 | otherwise | EXTERNAL | as row 2 |

After the cleanup (which absorbs further cancels) the classification is **re-evaluated**; a TIMEOUT whose cleanup absorbed an external or shutdown cancel is reclassified and raises `CancelledError`.

### 7.3 Absorbing cleanup and the exit-path rule (N-09, N-12)

**Rule R-ABS (I21):** every exit path, the §3.4 unwind ledger and the §6.3 failure path begin with `entry.phase = EXITING`, performed synchronously, and contain **no `await` before the absorbing section is entered**. Creating the child, adding it to `entry.children` and setting `entry.absorbing = True` happen in the same synchronous block as the classification and the state transitions that precede it:

```
child = ensure_future(section())
entry.children.add(child)
entry.absorbing = True
cancelled = False
child_error = None
result = None
try:
    while not child.done():
        try:
            await shield(child)
        except CancelledError as exc:
            # A child that cancelled itself is not evidence that its owner was cancelled.
            if child.done() and child.cancelled() and asyncio.current_task().cancelling() == 0:
                child_error = exc
                break
            cancelled = True
except BaseException as exc:
    # shield can propagate a completed child's failure, or the owner can be
    # cancelled at the same completion boundary. Preserve both outcomes.
    if child.done():
        if asyncio.current_task().cancelling() > 0:
            cancelled = True
        child_error = exc
    else:
        raise
finally:
    if child.done():
        try:
            result = child.result()
        except BaseException as exc:
            if child_error is None:
                child_error = exc
        finally:
            # Neither bookkeeping field may be skipped if outcome retrieval fails.
            try:
                entry.children.discard(child)
            finally:
                entry.absorbing = False
        if asyncio.current_task().cancelling() > 0:
            cancelled = True
    # If the child is still running, retain both the handle and absorbing=True.
    # _finalize then fails closed; it must never unregister or release beneath it.

if cancelled:
    # External/shutdown cancellation is re-evaluated by §7.2 and takes precedence.
    raise CancelledError() from child_error
if isinstance(child_error, CancelledError):
    # The cleanup child cancelled itself; do not misclassify this as owner cancellation.
    raise CleanupChildCancelledError("cleanup child cancelled independently") from child_error
if child_error is not None:
    raise child_error
return result
```

**N-12 guarantee:** once the child is done, its outcome is observed and owner bookkeeping is cleared in a `finally` path. A failing `child.result()` can no longer leave a completed child in `entry.children` or leave `entry.absorbing=True`. A child that cancels itself without owner cancellation becomes `CleanupChildCancelledError`, not an owner `CancelledError`. If the child is not done when an unexpected base exception escapes, both tracking fields remain intact; `_finalize` treats that as `child_not_done_at_finalize`, poisons and retains ownership rather than releasing beneath a live child. Owner cancellation is remembered while cleanup runs; after bookkeeping is repaired, §7.2's cancellation classification is re-evaluated, and external/shutdown cancellation is not converted into an ordinary child failure.

Only the owner holds the child handle. `CleanupChildCancelledError` is a typed cleanup failure; it does not clear or reset the owner task's cancellation count. Every cleanup step has its own enforced timeout, so cleanup is finite. A still-absorbing owner stays registered (`owner_cleanup_in_progress`). **[Risk]** an impl's own `finally` blocks may contain awaits that a re-cancel can interrupt; impls own no state transitions and the exit path re-verifies the browser, so this is acceptable.

### 7.4 `bounded()` and the Python assumption (N-07)

**Minimum Python 3.11** (declared prerequisite; the user's version is unconfirmed **[A]**). New code uses `bounded(aw, timeout, cancel_grace=1.0)`; bare `asyncio.wait_for` is forbidden in new `browser/v3` code (I17):

```
async def bounded(aw, timeout, cancel_grace=1.0):
    task = ensure_future(aw)
    try:
        done, _ = await asyncio.wait({task}, timeout=timeout)       # does not cancel the task
    except BaseException:                                           # the CALLER was cancelled
        task.cancel(); await asyncio.wait({task}, timeout=cancel_grace)
        log "bounded_discarded_result" if the task completed successfully; raise   # caller cancellation wins
    if task in done: return task.result()
    task.cancel()
    await asyncio.wait({task}, timeout=cancel_grace)
    if task.done() and not task.cancelled():        # (6c) it completed in the race: never discard a completed result
        return task.result()                        #      a completed exception propagates, it is not turned into TimeoutError
    raise TimeoutError
```
`bounded` never swallows a cancellation. A caller-cancelled `bounded` may discard a result of side-effecting inner work; that case is logged, and callers needing the outcome (recovery callbacks) must treat a cancelled call as uncertain and re-verify.

---

## 8. Retry accounting and recovery (unchanged from 6b)

Operation = one scope; attempt = one `_navigate_attempt`; recovery = one `_recover_once_locked` (state-free; the scope sets RECOVERING; kinds preflight, failure, post-cancel); retry = a further attempt after a successful **failure** recovery. **`max_retries` (`recovery_retries`, default 1)** = the maximum failure recoveries per operation = the maximum retried attempts; the budget resets with each new `OperationContext`; preflight ≤ 1 and post-cancel ≤ 1 are separate; default bound ≤ 2 attempts. `max_retries = 0` means no failure recovery and no retry. The navigate flow uses `scope.recover()`; `recover_from_error` is called without `original_action`. No recursion: the forbidden-edge lint (best effort), `BrowserReentrancyError`, and a re-entrancy flag with supplied budget and enforced `recovery_timeout` (via `bounded`). Cross-operation cap [R]: 3 consecutive failed recoveries → FAILED until a successful re-init.

---

## 9. Release and the driver

### 9.1 Primitives

`_detach_resources_locked()` synchronously nulls the manager attributes and returns a `ResourceSnapshot` (browser objects, `owned`, `stop_task`, `stop_started_at`, `identity`). `_start_playwright_locked()` is the single start point (F18); it records `identity = (pid, create_time)` only if the guarded private chain exposes a PID (F19).

**`ReleaseResult` contract (6d):** `complete=True` means every mandatory snapshot-release step succeeded and, where a Playwright driver existed, driver exit was positively verified under §9.3; session-persistence cleanup failures that are explicitly non-critical may be warnings. `complete=False`, a raised exception, `driver_exit ∈ {pending, unverified}`, or any mandatory release error leaves `snapshot_release_state=UNKNOWN` and the detached snapshot quarantined. Set the generation field to `CONFIRMED` only after receiving a `ReleaseResult` satisfying the complete contract; do not infer it from null manager references or an empty resource snapshot.

**S2.1 interim:** the legacy cleanup block (F2) is extracted **without its state calls** (F25) as `_legacy_release_locked()`, used as `_release_snapshot`; its outcome is not truthful, which is documented and replaced in S3.

### 9.2 No PID-based termination (I14)

Vyom does not signal, terminate or kill any process in the default path.

### 9.3 External-attach `stop()` handling

`playwright.stop()` is called **once** per instance (F20) as a task Vyom never cancels: (1) `asyncio.wait({stop_task}, timeout=driver_stop_wait=15)`; (2) done without exception → `verified_by_stop`; (3) raised → read-only exit evidence: `EXITED` → `verified_dead_by_liveness`, `ALIVE`/`UNKNOWN` → **restart-required** `driver_exit_unverified_restart_required`; (4) still pending → in-progress `driver_exit_pending`, polled every `driver_exit_poll=2` s up to `driver_exit_hard_cap=60` s (done or `EXITED` completes); (5) unverified at the hard cap → restart-required.

**Read-only exit evidence (essential, never signals):** `EXITED` if `psutil.Process(pid)` raises `NoSuchProcess` or reports a different `create_time` (PID reuse proves the original is gone); `ALIVE` if the same creation time and running; `UNKNOWN` for `AccessDenied`, read errors, or no recorded identity. **Pending drivers outside the coordinator:** an init-failure cleanup not verified within `driver_stop_wait` quarantines the snapshot with its `stop_task`; the next purge, the accumulation guard and the coordinator all use one `_evaluate_driver(snapshot) → VERIFIED | PENDING | RESTART_REQUIRED` with the same rules. **Accumulation guard (E):** `_start_playwright_locked` refuses to start a driver while any quarantined snapshot is `PENDING` or `RESTART_REQUIRED`.

| Situation | State | Report |
|---|---|---|
| All mandatory steps done, driver exit verified | NOT_INIT | `complete=True`, `driver_exit=verified_by_stop` or `verified_dead_by_liveness` |
| Session cleanup failed only | NOT_INIT | `complete=True` plus a warning |
| Driver exit pending | stays SHUTDOWN | in-progress `driver_exit_pending` |
| Unverified at the hard cap, or `stop()` raised without proven exit | stays SHUTDOWN | `restart_required`, `driver_exit_unverified_restart_required` |
| Owned mode: owned release failed | stays SHUTDOWN | `restart_required`, `owned_release_failed_restart_required` |
| Owners running or cleaning up | stays SHUTDOWN | in-progress `operation_not_stopped` / `owner_cleanup_in_progress` (`restart_advised` after 60 s) |
| Ownership uncertain, exclusion not acquirable, coordinator failed or cancelled | stays SHUTDOWN | `restart_required` (reasons of §3.5) |

`restart_required` is cleared only by restarting the Vyom process. `restart_advised` is non-sticky.

### 9.4 Owned mode (non-default)

No forced termination (deferred); a release failure is restart-required.

### 9.5 Absolute rules (I8, I14)

Vyom's **cleanup, recovery and shutdown paths** never close or signal the user's Chrome process or browser context (no `browser.close()`, no `context.close()`, no process signalling, and no closing of pages as part of cleanup). Ordinary, explicitly authorised browser operations (the 23 verbs, including the user-commanded `close_tab`, navigation, typing) may still interact with the user's browser within the existing product permission model; **this specification neither broadens nor narrows that model.** Legacy code (F23) terminates processes on the non-default launch path; **R:** disable `_kill_chrome_on_port`; the signalling lint allow-lists the legacy sites until then.

### 9.6 Return value and future work

`shutdown()` returns `complete: bool`; `sync_proxy.close_browser` returns it **[R]**. OS-level process handles for forced termination are future work, outside this specification.

---

## 10. Timeout hierarchy and shutdown caps (unchanged from 6b)

One `Deadline` per request; every stage via `deadline.sub(...)`. `s = 5`.

| Symbol | Default (s) |
|---|---|
| `A_v` (navigate / click-type / `page_wait_for_load_state`) | 35 / 15 / 20 |
| `P` preflight (`health_check_timeout + recovery_timeout`) | 25 |
| `R` failure recovery | 20 |
| `D_op(v)` | navigate 115; click/type 75; `page_wait_for_load_state` 85 |
| `C` cleanup reserve (5 + 20) | 25 |
| `L` `lock_wait_cap` (zero until S7) | 30 |
| `D_req(v) = L + D_op + C` | 170 / 130 / 140 |
| proxy = `D_req + proxy_margin (5)` | 175 / 135 / 145 |
| `phase_b_acquire_timeout` | 5 (the exclusion must already be free when the registry is empty; longer indicates a ghost owner) |
| `driver_stop_wait` / `driver_exit_hard_cap` / `driver_exit_poll` | 15 / 60 / 2 |
| `C_init` = `driver_stop_wait + release_step_timeout` | 20 |
| `shutdown_wait_cap` = `C + phase_b_acquire_timeout + driver_stop_wait + proxy_margin` | **50** |
| `close_browser` proxy = `shutdown_wait_cap + proxy_margin` | **55** |
| `recancel_interval` / `recancel_max` / `straggler_advice_after` | 5 / 3 / 60 |

`D_init_req = L + D_init + C_init` (external 80, proxy 85); a join consumes the same init budget. `validate_timeouts()` enforces the nesting, `proxy_margin ≥ post_cancel_verify_timeout`, the cap formulas, `driver_exit_hard_cap ≥ driver_stop_wait`, and Python ≥ 3.11.

---

## 11. Changes by file and function

| Tier | File → function | Change |
|---|---|---|
| E | `state.py` `StateManager` | `try_set_state(new, allowed_from=None, reason="") -> bool`; `is_idle()`. Table unchanged. |
| E | `browser/v3/lifecycle.py` (new) | `Deadline`, `OperationContext`, `_WorkEntry` (§3.2), `ExclusionToken`, `Exclusion` (§4), `bounded()` (§7.4), `run_public_call` and `_public_call_marker` **(6c)**, `ResourceSnapshot`, `ReleaseResult`, `ShutdownReport`, `BrowserTimeouts`. |
| E | `exceptions.py` | `OperationTimeoutError`, `BrowserShutdownIncompleteError`, `BrowserRestartRequiredError`, `BrowserReentrancyError`, `BrowserBusyError`, `BrowserConfigError`, `CleanupChildCancelledError`. |
| E | `config.py` | The §10 knobs, `exclusion_waiting`, `validate_timeouts()`, the Python check; redefine the `recovery_retries` comment. |
| E | `manager.py` new `_assert_call_context`, `_register_entry`, `_finalize`, `_poison`, `_set_reason`, `_recompute_quiescence`, `_complete_shutdown_future`, `_join_shutdown`, `_coordinator`, `_coordinator_finish`, `_await_quiescence`, `_coordinator_wait` | §3-§5. **Delete the foreign-thread dispatch branch (≈1063-1073).** |
| E | `manager.py` `ensure_healthy` sites (17, F6) | S2.1 rename to `_ensure_healthy_locked`; public `ensure_healthy` = maintenance scope; S2.3 removes the 16 duplicates. |
| E | `manager.py` `_execute_through_queue` (1044-1116), `_OperationScope` | §3.3 structure; S2.1 thin wrapper; S2.3 ownership contract. |
| E | `manager.py` `shutdown` (990-1037) | S2.1: Phase A, coordinator core, `_shutdown_done`, single-flight table (§5.5); extract the legacy release block without state calls (F25). |
| E | `manager.py` `initialize` (203-260) | S2.1 interim (§6.1, epoch bump); S4 gate loop and `_initialize_locked`. |
| E | `manager.py` `_start_playwright_locked`; sites 282, 1968; stop sites 669, 1026, 1958 | S3. |
| E | `manager.py` `_recover_browser` (1850-1863) | S5: `_relaunch_owned_locked()`. |
| E | `manager.py` impls (23 verbs) | No state calls, no `ensure_healthy`; navigate gets the §8 flow. |
| E | `manager.py` status readers (F28-F29) | Implement §3.7: live Playwright readers are owner-loop maintenance scopes; synchronous getters read defensive detached snapshots; scalar state reads remain lock-protected; raw resource/state escape hatches are test-only. |
| E | `manager.py` status snapshot publisher (new) | Build detached plain-value snapshots on the owner loop and atomically swap them under a `threading.Lock`; publish at every lifecycle/resource/operation and represented queue/log/metric/site boundary. |
| E | `browser/v3/queue.py`, `browser/v3/logger.py` | No foreign-thread inspection of their mutable internals; `get_status`/`get_logs` use the detached manager snapshot instead of reading unlocked queue/logger structures on caller threads. |
| E | `recovery_manager.py` (96-172, 209-234) | Re-entrancy flag; supplied budget; enforce `recovery_timeout` via `bounded`. |
| E | `sync_proxy.py` `_run_async` (40-56), `_ensure_initialized` (≈82), `close_browser` (143-148) | **(6c)** submit through `run_public_call`; derived timeouts; cancel on timeout; `BrowserBusyError` tolerance; §6.2 dispatch and cancelled-init mapping. |
| R | `manager.py` | R3 (owner-loop identity, 69-72, 219): **demoted from E to R** because `_assert_call_context` owns affinity and the dispatch branch is deleted; R1 health-gated recovery; disable `_kill_chrome_on_port`; generation counter; consecutive-failure cap; restrict raw `browser`/`context`/`page` properties to tests. |
| O | `queue.py`, `manager.py` | Real queue worker or stats-only queue; stale-BUSY watchdog; owned-mode forced termination (deferred); metrics. |

---

## 12. Regression tests

**Infrastructure:** `FakeResources` with an ordered call log; a `StateManager` spy that records attempted transitions including rejected ones; a fake clock; `CancelSweep`; a wait-for graph recorder; a fault-injecting `Exclusion` wrapper with a **ghost owner**; a fake process table that records signal calls; a call-order recorder for coordinator steps and event operations; **`call(coro)` helper that runs a public call in a dedicated marked task** (6c); `asyncio.sleep(0)`-counted stepping (FIFO ready-queue assumption **[A]**). `assertClean(allow_restart_required=False)` asserts: exclusion free with balanced acquires; `_work_tasks` empty with no children; `_current_scope` unset; `_uncertain_owners == 0`; state ∉ {BUSY, RECOVERING, STARTING}; **`_shutdown_done` not pending and `_phase_a_active` False (I19)**; no stray tasks. Poison tests use `assertPoisonedClean`.

### 12.1 Required quiescence tests (S2.1, [FAKE])

| Test | Assertions |
|---|---|
| **`test_shutdown_with_zero_owners_signals_quiescence_and_completes`** | READY (also NOT_INIT, FAILED): call-order log `try_set_state(SHUTDOWN)` → `_closing=True` → snapshot (empty) → `_recompute_quiescence` sets `_quiesced` **before any `await`**; no grace wait (fake clock unchanged); Phase B acquires; `stop()` called once only in the READY variant, zero in NOT_INIT, FAILED only if a leftover snapshot exists; exclusion released **before** NOT_INIT, before `_closing` clears, before the future completes; `complete=True`; `assertClean`. |
| **`test_shutdown_with_zero_owners_but_ghost_exclusion_owner_fails_closed`** | Registry empty, exclusion held by a ghost token with no entry. Quiescence is signalled but not used as proof; Phase B's bounded acquire fails after `phase_b_acquire_timeout`; `_poison("lock_not_acquirable", None)` once (`_uncertain_owners == 1`); no detach, no `stop()`, no release; state SHUTDOWN, `_closing` set; report `restart_required`; later `initialize()` raises `BrowserRestartRequiredError`; **the future is completed**; `assertPoisonedClean`. |
| **`test_stale_quiesced_signal_cannot_skip_current_generation_owner_cleanup`** | Previous generation left `_quiesced` set; the manager re-initialized (epoch bumped); two live owners, one with a gated absorbing cleanup. A **new generation** starts; A6's recompute clears the stale bit (the order log shows no direct write); the coordinator enters Phase B only after both owners unregister and the child finished; an injected defect that sets the bit while the registry is non-empty is cleared by the next recompute; final `complete=True`. |
| **`test_quiesced_signal_is_recomputed_after_phase_a_snapshot`** | The recompute is the last synchronous Phase A step after `_closing=True` and the snapshot: (a) zero owners → set; (b) live owners → clear; (c) stale bit plus live owners → cleared; (d) an owner finalizing between Phase A's end and the coordinator's first wait → its recompute sets the bit and `_coord_wake`, no missed wake-up; (e) an orphan → poisoned, `registry_uncertain` without waiting; (f) an already-uncertain entry is skipped and the bit stays clear. |

### 12.2 Tests for each 6c correction

| Correction | Tests (stage) |
|---|---|
| **N-01 single-flight** | `test_shutdown_during_starting_after_prior_complete_shutdown_starts_generation` [S2.1]; `test_shutdown_after_failed_init_following_complete_shutdown_starts_generation` [S2.1]; `test_completed_condition_true_only_when_same_epoch_not_init_and_not_closing` [S2.1]; `test_epoch_bumps_when_lifecycle_attempt_begins_not_at_commit` [S2.1/S4]; `test_refused_or_ready_noop_initialize_does_not_bump_epoch` [S2.1]; `test_decision_table_is_exhaustive` (property over the predicate space: exactly one row matches) [S2.1]; **N-11:** `test_shutdown_after_poison_without_generation_returns_false_and_starts_nothing` [S2.1]; `test_restart_required_report_returns_false_no_generation` [S2.1]; `test_poison_while_coordinator_running_joins_not_returns_false` [S2.1]; `test_first_shutdown_on_never_initialized_manager_completes_epoch_0` [S2.1]. |
| **N-02 registration** | `test_scope_construction_failure_still_finalizes_entry` (inject into `_OperationScope.__init__`) [S2.1 thin wrapper, S2.3 real scope]; `test_finally_references_only_pre_try_names` [LINT]; `test_nothing_between_register_and_try` [LINT]; `test_sync_exception_before_register_registers_nothing` [S2.1]; `test_exception_inside_finalize_itself_poisons_not_orphans` [S2.1]. |
| **N-03 pending future** | `test_poison_without_coordinator_completes_pending_future` [S2.1]; `test_phase_a_exception_after_future_creation_completes_it_and_poisons` [S2.1]; `test_poison_during_phase_a_defers_completion_to_coordinator` [S2.1]; `test_coordinator_running_is_task_not_done_not_future_exists` [S2.1]; `test_shutdown_done_pending_only_while_coordinator_or_phase_a_active` (I19, in `assertClean`) [S2.1]; `test_join_shutdown_returns_last_report_when_no_coordinator` [S2.1]. |
| **N-04 events** | `test_only_recompute_touches_quiesced` [LINT + dynamic spy]; `test_coord_wake_set_only_in_recompute_and_cleared_only_in_coordinator_wait` [LINT + spy]; `test_phase_a_has_no_direct_event_write`; `test_phase_c_calls_recompute` [S2.1]. |
| **N-05 stage order** | `test_absorbing_helper_and_verification_work_standalone_without_scope` [S2.2]; `test_scope_uses_only_s2_2_primitives_no_forward_reference` [LINT: import and call graph, S2.3]; the injection matrix of §12.3. |
| **N-06 loop affinity** | `test_wrong_loop_call_registers_nothing_and_sets_no_event` [S2.1]; `test_first_call_binds_owner_loop_and_binding_is_immutable` [S2.1]; `test_foreign_thread_call_fails_closed_before_registration` [S2.1]; `test_foreign_dispatch_branch_removed` [LINT]; `test_assert_call_context_is_first_statement_of_every_public_entry` [LINT]; `test_join_shutdown_and_shutdown_check_loop_affinity` [S2.1]. |
| **N-07 `bounded()`** | `test_bounded_returns_result_that_completes_during_cancel_grace` [S1]; `test_bounded_propagates_exception_completed_in_race` [S1]; `test_bounded_raises_timeout_when_task_cancelled` [S1]; `test_bounded_caller_cancel_wins_and_logs_discarded_result` [S1]; `test_exclusion_grant_at_timeout_instant_not_lost` [S1]; `test_no_bare_wait_for_in_new_code` [LINT]. |
| **N-08 finish/precedence** | `test_finish_quarantines_detached_snapshot_on_failure` [S2.1]; `test_not_init_transition_rejected_poisons_and_keeps_closing` [S2.1]; `test_restart_required_reason_never_overwritten_by_progress` [S2.1]; `test_restart_required_reason_replaces_in_progress_primary_and_later_ones_append` [S2.1]; `test_finalize_is_only_finalization_name_and_returns_outcome` [LINT]; `test_gate_g3_uses_finalize_outcome` [S4]; `test_report_uses_restart_required_field_no_terminal_field` [S2.1]. |
| **N-09 no await before absorb** | `test_exit_path_sets_exiting_synchronously_first` [LINT + dynamic, S2.3]; `test_no_await_before_absorbing_section` [LINT, S2.3/S4]; `test_recancel_skips_entries_in_exiting_and_absorbing_phases` [S3]; `test_recancel_delivered_at_every_await_of_exit_path_never_breaks_cleanup` (cancel sweep) [S3]; `test_recancel_targets_only_cancellable_phases` [S3]. |
| **N-10 dedicated task** | `test_registering_call_outside_marked_task_refused` [S2.1]; `test_second_entry_in_same_task_refused` [S2.1]; `test_bounded_child_cannot_register` [S2.1]; `test_run_public_call_child_cancel_by_shutdown_does_not_cancel_long_lived_parent` [S2.1]; `test_run_public_call_maps_shutdown_cancel_to_shutdown_incomplete_error` [S2.1]; `test_sync_proxy_run_async_uses_run_public_call` [S2.1]; `test_every_production_manager_call_is_single_verb_per_task` [LINT over `sync_proxy.py`, S2.1]. |
| **N-11** (see N-01 and the next row) | `test_dedicated_relaunch_nested_calls_fail_closed_not_deadlock` [S2.1]; `test_dedicated_mode_documented_unsupported_until_s5` [docs lint]. |
| **N-12 absorbing-child bookkeeping** | `test_absorbing_child_exception_still_discards_done_child_and_clears_absorbing` [S2.2]; `test_absorbing_child_self_cancellation_raises_cleanup_child_error_and_clears_bookkeeping` [S2.2]; `test_owner_cancellation_during_absorption_is_re_raised_after_child_finishes` [S2.2]; `test_unfinished_child_remains_tracked_and_prevents_finalize_release` [S2.2]; `test_repeated_owner_cancellation_does_not_skip_child_bookkeeping` [S2.2]. |
| **N-13 coordinator emergency finish** | Inject a failure at each finish boundary: exclusion release raises/returns UNCERTAIN; NOT_INIT transition returns False/raises; `_closing` clear/recompute raises; report primary/secondary update raises; `_last_report` publication raises; ordinary future-completion helper raises. `test_every_finish_failure_yields_restart_required_and_completes_future`; `test_failed_release_quarantines_snapshot_and_is_never_retried`; `test_emergency_path_never_sets_not_init_or_clears_closing`; `test_state_transition_failure_still_gates_new_registrations`; `test_finish_is_idempotent_per_generation`; `test_emergency_path_failure_still_completes_precreated_future`; `test_force_complete_never_calls_ordinary_helpers` [S2.1]. |
| **N-14 status reader affinity and snapshot contract** | `test_sync_status_getters_work_without_running_loop_on_foreign_thread`; `test_sync_getters_never_touch_playwright_or_asyncio_objects` [LINT + dynamic]; `test_status_snapshot_is_published_atomically_and_returned_defensively`; `test_snapshot_revision_and_captured_at_expose_staleness`; `test_get_status_never_reads_asyncio_queue_or_unlocked_logger_from_caller_thread`; `test_pages_tabs_are_detached_metadata`; `test_live_async_readers_reject_wrong_loop_before_resource_access`; `test_sync_live_probe_from_owner_loop_fails_fast_without_deadlock`; `test_set_current_site_updates_snapshot_atomically`. |
| **Review §3 extras** | `test_exclusion_give_back_uncertain_release_poisons` [S1/S2.1]; `test_poison_fails_queued_waiters_immediately` [S2.1]; `test_status_readers_never_write_resource_attributes` [LINT, S2.1]; `test_status_readers_tolerate_detached_and_closed_objects` [S2.1]; `test_page_evaluate_and_query_selector_do_not_register` [S2.1]. |

### 12.3 Injection matrix (stage-correct)

| Variant | First runs in | Why |
|---|---|---|
| Absorbing helper and `_verify_after_cancel_locked` in isolation (cancel at every await of the helper, repeated cancels) | **S2.2** | The primitives exist; no scope is needed. |
| Exception, external cancel, **synchronous exception**, **shutdown request** at each await of scope entry and exit; scope-construction failure | **S2.3** | The scope uses the S2.2 primitives and the S2.1 coordinator core; nothing later is required. |
| Shutdown during stop pending, straggler re-cancel, coordinator cancel during Phase B, cancel-swallowing owner | **S3** | Release and straggler policy arrive in S3. |
| Shutdown/cancel at each await of `initialize` (gate loop, purge, launch, commit) | **S4** | Init lifecycle. |
| Deadline expiry; timer-vs-external ordering | **S6** | Timer and `cancelling()` precedence. |

### 12.4 Carried over from 6b (unchanged except renames)

The 49-pair transition-table test and "table unchanged" guard; ownership lint (`expectedFailure` in S0, mandatory from **S2.3**); the 23-verb sweep (names of F8; count asserted to be 23); no BUSY→BUSY attempts; `_finalize` runs exactly once and `__aexit__` is not used; cleanup-children tests (owner-only cancel, owner unregisters only after children, no child registry entries, `owner_cleanup_in_progress`); finalization tests (release confirmation by return value, uncertain release, child-not-done, registry exception, ContextVar failures, coordinator never infers freedom, poisoned refusal); coordinator failure tests (exception, cancellation at teardown, finish exception, joiners never hang); the Phase C ordering tests; C-03 stop tests (8 s verified, pending then complete at 40 s, stop task never cancelled, one-shot `stop()`, evidence `EXITED`/`ALIVE`/`UNKNOWN`, hard cap, no signalling, user's Chrome untouched, authorised `close_tab` still works); init/shutdown tests including the deterministic cycle repro and the **production invariant that at the moment `_join_shutdown` is entered the exclusion owner is None and no entry is registered** (wrapping the real method); deadline and timeout tests; precedence tests (§7.2); `bounded` and Python ≥ 3.11 tests; the exclusion contract suite (mutual exclusion, FIFO handoff, release classification, fail-fast refusal when waiters exist, bounded wait, grant-then-cancel returns ownership, loop affinity, poison refusal, re-entrancy); `test_mode_flip_changes_only_waiting_behaviour_on_identical_scenarios` [S7]; session-commit, FAILED-semantics and forbidden-nested-call lint (`expectedFailure` in S0, mandatory from S5). **[HARNESS]** only for real Chrome/Playwright behaviour: `stop()` duration and one-shot behaviour for the installed version, the private identity chain, driver-process accumulation, cancellation leaving the page responsive, elapsed times against the derived budgets.

---

## 13. Essential vs recommended vs optional

- **Essential:** everything above, including `_assert_call_context`/`run_public_call`, the §5.5 table with epoch rules, `_shutdown_done` completion rules, the N-12 exception-safe absorbing-child bookkeeping, the N-13 emergency fail-closed coordinator finish, the N-14 owner-loop/synchronous-snapshot split, `bounded()` as corrected, the registry/`_finalize(entry)` structure, and the S2.1/S2.2/S2.3 ordering.
- **Recommended:** disable `_kill_chrome_on_port`; R3 (now demoted); health-gated recovery; generation counter; consecutive-failure cap; truthful `close_browser`; restrict the raw `browser`/`context`/`page` properties to tests.
- **Optional:** queue replacement, stale-BUSY watchdog, owned-mode forced termination, OS-level handles, metrics.

---

## 14. Compatibility and preservation

| Risk | Mitigation |
|---|---|
| S2-S6 reject concurrent calls instead of queueing | Typed `BrowserBusyError`; the voice loop is serial; S7 flips to bounded waiting. |
| Tests and the unused adapters must call through `run_public_call` | Production already does via `_run_async` (F27); other callers get a clear typed error. |
| **Dedicated-mode `_recover_browser` (N-11):** between S2.1 and S5 its nested `initialize()`/`navigate()` calls fail closed with `BrowserBusyError`/`BrowserReentrancyError` instead of nesting | It was already broken (D5: init from READY/BUSY raises `InvalidStateError`); dedicated mode is non-default and treated as unsupported until S5's `_relaunch_owned_locked()`; test in §12.2. |
| Foreign-thread dispatch branch deleted | Unreachable after the loop check; production never used it **[V: F27]**. |
| Legacy `initialize`/release bodies keep their weaknesses until S4/S3 | Gated from S2.1; S2 gates do not claim truthful release or init. |
| Synchronous status getters remain callable outside an event loop | They return detached snapshots and may be stale; scalar readiness/idle reads use the StateManager lock; callers needing live Playwright evidence use the async owner-loop reader or its sync proxy from a non-owner thread (§3.7). |
| Product permission model | **Unchanged** (§9.5). |

---

## 15. Staged plan S0-S8

All gates run in the disposable environment of the Phase 3A plan (fresh clone, dummy keys, explicit module paths, never the daily Chrome profile). Nothing runs now.

| Stage | Work | Depends on | Acceptance gate |
|---|---|---|---|
| **S0** | Tests only: the three `test_state.py` fixes; 49-pair guard; `expectedFailure` lints (ownership, forbidden nested calls, `register; try` and `finally`-names, no-`await`-after-BUSY, no-`await`-before-absorbing, no bare `wait_for`) | none | Group 1 green; `expectedFailure` count recorded |
| **S1** | `StateManager` helpers; additive `lifecycle.py` (`Deadline`, `_WorkEntry`, `Exclusion`, `bounded()` as corrected, `run_public_call`, report types); exceptions; config; `validate_timeouts()`; test infrastructure; thread-safe detached status-snapshot type and lock | S0 | Exclusion contract suite; N-07 `bounded` tests; snapshot-copy and no-loop reader unit tests; derivation numbers; state tests |
| **S2.1** | Gate all four entry points; `_assert_call_context` and the dedicated-task marker (and `_run_async` via `run_public_call`); delete the foreign-thread branch; rename the 17 `ensure_healthy` sites; registry, `_register_entry`, `_finalize(entry)`, `_poison`, `_set_reason`, `_recompute_quiescence`, `_complete_shutdown_future`; coordinator core with the §5.5 table, N-13 emergency finish and `_shutdown_done` rules; publish status snapshots at authoritative state/resource boundaries and define sync-reader surfaces; extract the legacy release block; interim `initialize` with the epoch bump | S1 | Quiescence tests 1-4; N-01, N-02 (thin wrapper), N-03, N-04, N-06, N-08, N-10, N-11, N-13, N-14 tests; `assertClean` |
| **S2.2** | **Cancellation primitives only:** absorbing helper with owner `children`/`absorbing`, `_verify_after_cancel_locked`, the `EXITING` phase handling and the R-ABS structure with N-12 exception-safe child outcome/bookkeeping handling as library functions with their own tests | S2.1 | N-05 standalone tests; N-12 child-success/exception/self-cancel/repeated-cancel/uncompleted-child tests; helper cancel sweeps (§12.3 row 1) |
| **S2.3** | **Scope ownership:** BUSY/READY into the scope; impl transitions and the 16 duplicate health checks removed; entry phase machine and unwind ledger; SHUTDOWN-vs-external classification; uses S2.2 primitives | S2.2 | **Ownership lint mandatory**; 23-verb sweep; no-BUSY→BUSY spy; §12.3 row 2; N-09 lints |
| **S3** | Release policy: `_start_playwright_locked`, identity, `stop_task` handling, read-only exit evidence, accumulation guard, straggler re-cancel and advice (phase-guarded), restart-required reports | S2.3 | C-03, C-09 and N-09 re-cancel tests; §12.3 row 3 |
| **S4** | Init gate loop and `_initialize_locked`; `_ensure_initialized` and the proxy mapping | S3 | Deterministic cycle repro plus production join invariant; epoch-at-STARTING test; init sweeps |
| **S5** | `scope.recover`, retry accounting, recovery-manager guard, enforced timeouts via `bounded`, `_relaunch_owned_locked`, re-entrancy guard | S2.3, S4 | Retry-sequence tests; **forbidden-nested-call lint mandatory** |
| **S6** | Deadline enforcement, work-deadline timer, precedence (§7.2), derived proxy/dispatch/join timeouts, `_run_async(timeout)` | S2.3, S5 | Timeout and precedence tests; §12.3 row 5 |
| **S7** | `exclusion_waiting = True` | S2-S6 | Mode-flip equivalence; DR2 test active; quiescence tests rerun in waiting mode; no rejected BUSY attempt |
| **S8** | Recommended and optional items | S7 | Per-item tests |

A stage merges only after the previous gate is green. **No stage depends on logic introduced in a later stage** (checked: S2.1's thin verb wrapper uses legacy impls and phases `REGISTERED..EXITING` only; S2.2 needs only S2.1's registry; S2.3 needs S2.2; S3's re-cancel needs S2.3's phases; S4's gate loop needs S2.1's `_join_shutdown`).

---

## 16. Assumptions and unknowns

- **Python ≥ 3.11** is a prerequisite for §7.2; the user's version is unconfirmed **[A]**.
- Playwright's `stop()` semantics, the private identity chain, and timings for the user's installed version **[A]**; I read 1.63.0 in my sandbox only.
- All numeric defaults are proposals pending measurement.
- Phase A's atomicity relies on one event loop, now enforced by §3.0 **[A for other Python versions]**.
- `asyncio.sleep(0)` stepping order in tests is a CPython behaviour **[A]**.
- Real Playwright/Chrome cancellation and `browser.is_connected()` **[A]**; fakes cannot validate them.
- The attach budget (30 s) is derived from my Phase 2 reading **[A]**.
- **The one-task-per-public-call precondition is verified for all production paths [V: F27]**, enforced for everything else by §3.0, and not assumed for tests or adapters.
- Synchronous status snapshots are intentionally observational; their freshness depends on the enumerated publish points. A caller must check `captured_at`/`snapshot_revision` and use a live owner-loop probe for liveness.
- The existing V3 implementation does not yet implement the 6d snapshot contract or N-12/N-13 fixes; these are specification requirements, not claims about current code.
- Whether any production code swallows `CancelledError` was not exhaustively audited.

---

# Deliverables

## A. Correction matrix: N-01 to N-14

| Finding | Resolution | Revision 6c/6d location |
|---|---|---|
| **N-01** single-flight holes, epoch | Predicates, an exhaustive 4-row decision table, epoch bumped when a lifecycle attempt begins | §5.5, §6.1, §6.3 step 3; tests §12.2 N-01 |
| **N-02** orphaned entry on scope-construction failure | Finalization carried on the entry; `finally` calls `_finalize(entry)` using only pre-`try` names; I16 | §3.2, §3.3, I16; tests N-02 |
| **N-03** pending `_shutdown_done` | `coordinator_running` defined; `_phase_a_active`; three completers; Phase A failure handler; `_poison` completes when no coordinator; I19 | §5.1, §5.2, §3.5 (`_poison`); tests N-03 |
| **N-04** I15 vs lint/tests | One rule: `_quiesced` only in the recompute; `_coord_wake` set only in the recompute, cleared only in `_coordinator_wait()` | I15, §5.4, §3.5; tests N-04 |
| **N-05** S2.2/S2.3 inversion | Stages swapped: S2.2 primitives, S2.3 scope; injection matrix restaged | §15, §12.3, §7.3; tests N-05 |
| **N-06** loop affinity too late | `_assert_call_context` first in every public entry, before `Deadline`/registration/events; foreign-thread branch deleted; R3 demoted | §3.0, §4 (L3), §11; tests N-06 |
| **N-07** `bounded()` result loss | Re-check completion after the cancel grace; exception propagates; caller cancel wins with a logged discard | §7.4; tests N-07 |
| **N-08** finish, NOT_INIT failure, precedence, `finalize_now`, naming | `_coordinator_finish(token, snapshot, outcome, failure)`; rejected NOT_INIT poisons; `_set_reason` precedence; `_finalize` is the only name; `restart_required` field replaces `terminal` | §5.3, §3.5, §3.3, §6.2; tests N-08 |
| **N-09** no await before absorbing | I21, phase `EXITING` set synchronously first, re-cancel restricted to `CANCELLABLE_PHASES`, lints and sweeps | §3.2, §3.4, §5.4, §7.3; tests N-09 |
| **N-10** one task per call | Verified for production (F27); enforced by the dedicated-task marker and `run_public_call`, which never cancels a caller task | §3.0; tests N-10 |
| **N-11** dedicated-mode regression note, plus the dropped poison row | Compatibility row and tests; poison/restart-required row restored in the single-flight table | §14, §5.5 row 2; tests N-11 |
| **N-12** child.result() bypasses cleanup bookkeeping | Capture the child outcome, then clear `entry.children` and `entry.absorbing` in a `finally` path whenever the child is done; retain both when it is still running; re-evaluate owner cancellation after cleanup. | §7.3; tests §12.2 N-12 |
| **N-13** coordinator last-resort finish can complete the future without a restart-required report | Add a minimal emergency finish path: set closing/ownership-uncertain first, quarantine detached unreleased resources, force a sticky restart-required report, best-effort poison/SHUTDOWN, publish the report and complete the future in an unconditional finalizer. | §5.3; tests §12.2 N-13 |
| **N-14** synchronous status readers have no defined loop/thread contract | Split live async Playwright readers (owner-loop-only, maintenance/exclusion protected) from cross-thread synchronous readers (lock-protected detached snapshots, explicitly stale-capable). Restrict raw resource/state accessors. | F29, §3.7, §14; tests §12.2 N-14 |

## B. C-01 to C-14 status matrix

| Finding | Status in 6c |
|---|---|
| C-01 gating | Resolved (S2.1 gates all four entry points; F6 and F4 re-verified; status readers classified) |
| C-02 coordinator failure | Resolved (future completion rules, snapshot passed to finish, NOT_INIT failure handled) |
| C-03 `stop()` timeout | Resolved for Playwright 1.63.0; residual **[A]** for other versions |
| C-04 Phase C ordering | Resolved |
| C-05 exclusive setter | Resolved (I15, lint and tests aligned) |
| C-06 `_poison` | Resolved (also completes the future; wakes queued waiters) |
| C-07 generations | Resolved (§5.5 table is exhaustive; epoch rule fixed) |
| C-08 register/try | Resolved (pseudocode no longer references scope in the `finally`) |
| C-09 swallowed cancels, Python | Resolved in design; **Python version unconfirmed** |
| C-10 precedence | Resolved (requires Python ≥ 3.11) |
| C-11 injection staging | Resolved (S2.2/S2.3 swap; §12.3) |
| C-12 caps | Resolved |
| C-13 minor items | Resolved (`restart_required` naming, `_finalize` name) |
| C-14 single exclusion | Adopted; contract suite extended (poison, give-back) |

## C. Unresolved risks and assumptions

1. The 6a and 6b documents were located and the relevant quiescence rule was reconciled; a complete three-way line-by-line diff was not performed.
2. Python ≥ 3.11 is unconfirmed.
3. Playwright behaviour for the user's version is unconfirmed (harness-only).
4. The custom `Exclusion` is new concurrency code; its safety rests on the contract suite and the single-loop assumption.
5. A straggler that ignores cancellation forever is still only advised, never recovered.
6. Numeric defaults are untuned.
7. Synchronous status snapshots may be stale; freshness is observable but not equivalent to a live probe.
8. **Self-review limit:** prior revisions and this revision are not an independent external audit.

## D. Validation notes (6d)

The 6c body was retained as the base. I reviewed the relevant 6a and 6b source sections now available in the conversation files and confirmed the 6a derived-quiescence/Phase-A rule is preserved in 6b and 6c. This is a targeted reconciliation, not a complete three-way line-by-line diff.

I re-checked the 6d changes against the baseline implementation on `development/vyom-v2` at `a7585cf2d4c7cd1d9fe4ccafee8743d799d64a09`:
- **N-12 confirmed:** the §7.3 pseudocode previously called `child.result()` before `entry.children.discard(child)` and `entry.absorbing = False`. A child exception could bypass both statements. The new `finally` bookkeeping handles completed children even when retrieving the result raises; an unfinished child stays tracked and blocks finalization.
- **N-13 confirmed:** the old last-resort wording guaranteed future completion but did not define a restart-required/poisoned report if the finish path itself failed while releasing, changing state, or publishing the report. The emergency path now establishes closing/uncertain ownership first and makes the final report restart-required.
- **N-14 confirmed:** sync getters are called from the synchronous proxy/caller path; the existing aggregate `get_status()` reads queue statistics and log entries without their own thread locks. Existing locks in StateManager, Metrics, HealthMonitor and Session do not make the aggregate snapshot coherent or protect queue/logger reads. The new contract separates owner-loop live probes from cross-thread detached snapshots.

**Validation boundary:** these are specification and source-inspection checks only. I did not modify or run the browser app, tests, Chrome, Playwright, or the existing `development/vyom-v2` branch. The new 6d acceptance tests are prescribed but have not been executed. The 6d requirements are not yet implemented in application code.

## E. Final verdict for Revision 6d specification: **CONDITIONAL PASS**

N-01 to N-14 are addressed at the specification level. This is **not** an implementation pass. S0 and S1 must be green before S2.1; the Python runtime must be confirmed as ≥ 3.11; the user's installed Playwright behaviour still requires the separately authorised disposable-profile harness; numeric defaults remain proposals; and the new N-12/N-13/N-14 tests must pass before the relevant implementation stages merge. The existing backup branch remains the untouched baseline.