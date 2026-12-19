"""
Browser Subsystem V3 - State Management Tests
"""

import unittest
from browser.v3.state import (
    BrowserState,
    StateManager,
    PageState,
    TabState,
    BrowserSessionState,
    InvalidStateError,
)


class TestBrowserState(unittest.TestCase):
    """Test BrowserState enum and transitions."""

    def test_state_values(self):
        """Test state enum values."""
        self.assertEqual(BrowserState.NOT_INITIALIZED.value, "not_initialized")
        self.assertEqual(BrowserState.STARTING.value, "starting")
        self.assertEqual(BrowserState.READY.value, "ready")
        self.assertEqual(BrowserState.BUSY.value, "busy")
        self.assertEqual(BrowserState.RECOVERING.value, "recovering")
        self.assertEqual(BrowserState.SHUTDOWN.value, "shutdown")
        self.assertEqual(BrowserState.FAILED.value, "failed")


class TestStateManager(unittest.TestCase):
    """Test StateManager class."""

    def setUp(self):
        self.manager = StateManager()

    def test_initial_state(self):
        self.assertEqual(self.manager.get_state(), BrowserState.NOT_INITIALIZED)

    def test_valid_transition(self):
        self.manager.set_state(BrowserState.STARTING, "Initializing")
        self.assertEqual(self.manager.get_state(), BrowserState.STARTING)

        self.manager.set_state(BrowserState.READY, "Ready")
        self.assertEqual(self.manager.get_state(), BrowserState.READY)

    def test_invalid_transition(self):
        """NOT_INITIALIZED -> READY is not a permitted direct transition."""
        with self.assertRaises(InvalidStateError):
            self.manager.set_state(BrowserState.READY)

    def test_not_initialized_can_transition_to_shutdown(self):
        """A manager that was never initialized may still be shut down."""
        self.manager.set_state(BrowserState.SHUTDOWN, "Shutdown before init")
        self.assertEqual(self.manager.get_state(), BrowserState.SHUTDOWN)

    def test_starting_can_transition_to_shutdown(self):
        """An in-flight initialization may be interrupted by shutdown."""
        self.manager.set_state(BrowserState.STARTING, "Initializing")
        self.manager.set_state(BrowserState.SHUTDOWN, "Shutdown during init")
        self.assertEqual(self.manager.get_state(), BrowserState.SHUTDOWN)

    def test_try_set_state_respects_allowed_from(self):
        self.assertTrue(
            self.manager.try_set_state(
                BrowserState.STARTING,
                allowed_from={BrowserState.NOT_INITIALIZED},
                reason="guarded init",
            )
        )
        self.assertEqual(self.manager.get_state(), BrowserState.STARTING)

    def test_try_set_state_rejects_disallowed_source_without_history_change(self):
        before = self.manager.get_transition_history()
        self.assertFalse(
            self.manager.try_set_state(
                BrowserState.READY,
                allowed_from={BrowserState.FAILED},
                reason="must not happen",
            )
        )
        self.assertEqual(self.manager.get_state(), BrowserState.NOT_INITIALIZED)
        self.assertEqual(self.manager.get_transition_history(), before)

    def test_try_set_state_rejects_invalid_edge_without_raising(self):
        self.assertFalse(self.manager.try_set_state(BrowserState.READY))
        self.assertEqual(self.manager.get_state(), BrowserState.NOT_INITIALIZED)

    def test_is_idle_tracks_in_flight_states(self):
        self.assertTrue(self.manager.is_idle())
        self.manager.set_state(BrowserState.STARTING)
        self.assertFalse(self.manager.is_idle())
        self.manager.set_state(BrowserState.READY)
        self.assertTrue(self.manager.is_idle())
        self.manager.set_state(BrowserState.BUSY)
        self.assertFalse(self.manager.is_idle())
        self.manager.set_state(BrowserState.RECOVERING)
        self.assertFalse(self.manager.is_idle())

    def test_transition_history(self):
        self.manager.set_state(BrowserState.STARTING, "Init")
        self.manager.set_state(BrowserState.READY, "Ready")

        history = self.manager.get_transition_history()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["from"], "not_initialized")
        self.assertEqual(history[0]["to"], "starting")
        self.assertEqual(history[1]["from"], "starting")
        self.assertEqual(history[1]["to"], "ready")

    def test_state_queries(self):
        self.assertFalse(self.manager.is_ready())
        self.assertFalse(self.manager.is_busy())
        self.assertFalse(self.manager.is_recovering())
        self.assertFalse(self.manager.is_healthy())

        self.manager.set_state(BrowserState.STARTING)
        self.manager.set_state(BrowserState.READY)
        self.assertTrue(self.manager.is_ready())
        self.assertTrue(self.manager.is_healthy())

        self.manager.set_state(BrowserState.BUSY)
        self.assertTrue(self.manager.is_busy())
        self.assertTrue(self.manager.is_healthy())

        self.manager.set_state(BrowserState.RECOVERING)
        self.assertTrue(self.manager.is_recovering())
        self.assertFalse(self.manager.is_healthy())

    def test_reset(self):
        self.manager.set_state(BrowserState.STARTING)
        self.manager.set_state(BrowserState.READY)
        self.manager.set_session_state(BrowserSessionState("test"))

        self.manager.reset()

        self.assertEqual(self.manager.get_state(), BrowserState.NOT_INITIALIZED)
        self.assertIsNone(self.manager.get_session_state())


class TestTransitionTableContract(unittest.TestCase):
    """Pin every possible ordered state pair against the approved transition table."""

    EXPECTED = {
        BrowserState.NOT_INITIALIZED: {
            BrowserState.STARTING,
            BrowserState.SHUTDOWN,
        },
        BrowserState.STARTING: {
            BrowserState.READY,
            BrowserState.FAILED,
            BrowserState.SHUTDOWN,
        },
        BrowserState.READY: {
            BrowserState.BUSY,
            BrowserState.RECOVERING,
            BrowserState.SHUTDOWN,
        },
        BrowserState.BUSY: {
            BrowserState.READY,
            BrowserState.RECOVERING,
            BrowserState.SHUTDOWN,
        },
        BrowserState.RECOVERING: {
            BrowserState.READY,
            BrowserState.FAILED,
            BrowserState.SHUTDOWN,
        },
        BrowserState.FAILED: {
            BrowserState.RECOVERING,
            BrowserState.SHUTDOWN,
            BrowserState.STARTING,
        },
        BrowserState.SHUTDOWN: {
            BrowserState.NOT_INITIALIZED,
        },
    }

    def test_transition_table_matches_all_49_state_pairs(self):
        """Check all 7 x 7 source/target combinations, including forbidden edges."""
        states = tuple(BrowserState)
        self.assertEqual(len(states), 7)
        self.assertEqual(len(states) * len(states), 49)
        self.assertEqual(set(self.EXPECTED), set(states))

        checked = 0
        manager = StateManager()
        for source in states:
            for target in states:
                with self.subTest(source=source, target=target):
                    self.assertEqual(
                        manager._is_valid_transition(source, target),
                        target in self.EXPECTED[source],
                    )
                    checked += 1

        self.assertEqual(checked, 49)

    def test_transition_table_has_not_gained_or_lost_edges(self):
        """Guard the exact approved table rather than checking only valid examples."""
        states = tuple(BrowserState)
        manager = StateManager()
        actual = {
            source: {
                target for target in states
                if manager._is_valid_transition(source, target)
            }
            for source in states
        }
        self.assertEqual(actual, self.EXPECTED)


class TestPageState(unittest.TestCase):
    def test_page_state_creation(self):
        state = PageState(page_id="page1", url="https://example.com", title="Example")
        self.assertEqual(state.page_id, "page1")
        self.assertEqual(state.url, "https://example.com")
        self.assertEqual(state.title, "Example")
        self.assertTrue(state.is_active)
        self.assertFalse(state.is_loading)

    def test_page_state_to_dict(self):
        state = PageState(page_id="page1", url="https://example.com")
        data = state.to_dict()
        self.assertEqual(data["page_id"], "page1")
        self.assertEqual(data["url"], "https://example.com")
        self.assertIn("created_at", data)


class TestTabState(unittest.TestCase):
    def test_tab_state_creation(self):
        state = TabState(tab_id="tab1", page_id="page1", url="https://example.com")
        self.assertEqual(state.tab_id, "tab1")
        self.assertEqual(state.page_id, "page1")
        self.assertEqual(state.url, "https://example.com")

    def test_tab_state_to_dict(self):
        state = TabState(tab_id="tab1")
        data = state.to_dict()
        self.assertEqual(data["tab_id"], "tab1")
        self.assertIn("created_at", data)


class TestBrowserSessionState(unittest.TestCase):
    def test_session_state_creation(self):
        state = BrowserSessionState(
            browser_id="browser1",
            browser_name="chrome",
            current_url="https://example.com",
        )
        self.assertEqual(state.browser_id, "browser1")
        self.assertEqual(state.browser_name, "chrome")
        self.assertEqual(state.current_url, "https://example.com")
        self.assertFalse(state.is_connected)

    def test_session_state_to_dict(self):
        state = BrowserSessionState(browser_id="browser1")
        data = state.to_dict()
        self.assertEqual(data["browser_id"], "browser1")
        self.assertIn("created_at", data)


if __name__ == "__main__":
    unittest.main()
