"""AST guardrails for the Revision 6d S2.1 manager wiring."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANAGER = ROOT / "browser" / "v3" / "manager.py"
LIFECYCLE = ROOT / "browser" / "v3" / "lifecycle.py"
SYNC_PROXY = ROOT / "browser" / "v3" / "sync_proxy.py"


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _methods(tree):
    return {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _body_without_docstring(function):
    body = list(function.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body.pop(0)
    return body


class TestS21Architecture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager_tree = _tree(MANAGER)
        cls.manager_methods = _methods(cls.manager_tree)
        cls.lifecycle_tree = _tree(LIFECYCLE)
        cls.proxy_tree = _tree(SYNC_PROXY)
        cls.proxy_methods = _methods(cls.proxy_tree)

    def test_public_async_entries_assert_context_first(self):
        required = {
            "initialize",
            "shutdown",
            "_execute_through_queue",
            "ensure_healthy",
            "_join_shutdown",
            "page_is_closed",
            "page_url",
            "browser_is_connected",
            "capture_runtime_snapshot",
        }
        for name in required:
            with self.subTest(method=name):
                method = self.manager_methods[name]
                body = _body_without_docstring(method)
                self.assertTrue(body, f"{name} must not be empty")
                first = body[0]
                self.assertIsInstance(first, ast.Expr)
                call = first.value
                self.assertIsInstance(call, ast.Call)
                self.assertIsInstance(call.func, ast.Attribute)
                self.assertEqual(call.func.attr, "_assert_call_context")

    def test_only_quiescence_helper_writes_quiesced(self):
        writers = []
        for node in ast.walk(self.manager_tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"set", "clear"}
                and isinstance(node.func.value, ast.Attribute)
                and node.func.value.attr == "_quiesced"
            ):
                owner = self._enclosing_method(node)
                writers.append((owner, node.func.attr))
        self.assertTrue(writers)
        self.assertEqual(set(writers), {("_recompute_quiescence", "set"), ("_recompute_quiescence", "clear")})

    def test_coord_wake_has_exact_set_and_clear_owners(self):
        writers = []
        for node in ast.walk(self.manager_tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"set", "clear"}
                and isinstance(node.func.value, ast.Attribute)
                and node.func.value.attr == "_coord_wake"
            ):
                writers.append((self._enclosing_method(node), node.func.attr))
        self.assertEqual(
            set(writers),
            {("_recompute_quiescence", "set"), ("_coordinator_wait", "clear")},
        )

    def test_internal_code_never_calls_public_ensure_healthy(self):
        calls = [
            node for node in ast.walk(self.manager_tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
            and node.func.attr == "ensure_healthy"
        ]
        self.assertFalse(calls, "internal paths must call _ensure_healthy_locked")

    def test_sync_status_getters_read_only_from_snapshot(self):
        for name in ("get_status", "get_metrics", "get_logs", "current_url", "current_title", "current_site", "pages", "tabs"):
            method = self.manager_methods[name]
            calls = [
                node for node in ast.walk(method)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"get_statistics", "get_recent", "get_all_metrics", "get_health_summary"}
            ]
            self.assertFalse(calls, f"{name} must not inspect mutable subsystems from caller thread")

    def test_new_lifecycle_code_avoids_bare_asyncio_wait_for(self):
        calls = [
            node for node in ast.walk(self.lifecycle_tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "wait_for"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "asyncio"
        ]
        self.assertFalse(calls)

    def test_sync_proxy_submits_one_marked_task_per_call(self):
        run_async = self.proxy_methods["_run_async"]
        names = {
            node.func.id for node in ast.walk(run_async)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("run_public_call", names)
        calls = [
            node for node in ast.walk(run_async)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "run_coroutine_threadsafe"
        ]
        self.assertTrue(calls)
        self.assertTrue(
            all(
                isinstance(call.args[0], ast.Call)
                and isinstance(call.args[0].func, ast.Name)
                and call.args[0].func.id == "run_public_call"
                for call in calls
            )
        )

    def test_registration_is_immediately_protected_and_finalized(self):
        checked = 0
        for method in self.manager_methods.values():
            body = _body_without_docstring(method)
            for index, statement in enumerate(body):
                if not isinstance(statement, ast.Assign):
                    continue
                value = statement.value
                if not any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "_register_entry"
                    for node in ast.walk(value)
                ):
                    continue
                self.assertLess(index + 1, len(body))
                protected = body[index + 1]
                self.assertIsInstance(protected, ast.Try)
                self.assertTrue(any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "_finalize"
                    for statement_in_finally in protected.finalbody
                    for node in ast.walk(statement_in_finally)
                ))
                checked += 1
        self.assertGreaterEqual(checked, 4)

    def _enclosing_method(self, target):
        parents = {
            child: parent
            for parent in ast.walk(self.manager_tree)
            for child in ast.iter_child_nodes(parent)
        }
        node = target
        while node in parents:
            node = parents[node]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return node.name
        return None


if __name__ == "__main__":
    unittest.main()
