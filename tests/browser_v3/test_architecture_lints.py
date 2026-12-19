"""
S0 expected-failure architecture lints.

These checks document invariants that later implementation stages must satisfy.
They are intentionally marked expectedFailure in S0 because the baseline has not
implemented the corresponding lifecycle architecture. When the owning stage
introduces the implementation, remove expectedFailure and make that lint mandatory.
"""

import ast
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
MANAGER_PATH = REPO_ROOT / "browser" / "v3" / "manager.py"
LIFECYCLE_PATH = REPO_ROOT / "browser" / "v3" / "lifecycle.py"


def _load_tree(path):
    if not path.is_file():
        return None
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _iter_functions(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _call_attr(node):
    func = getattr(node, "func", None)
    return func.attr if isinstance(func, ast.Attribute) else (
        func.id if isinstance(func, ast.Name) else None
    )


def _enum_member(node, member):
    return (
        isinstance(node, ast.Attribute)
        and node.attr == member
        and isinstance(node.value, ast.Name)
        and node.value.id == "BrowserState"
    )


class TestS0ArchitectureLints(unittest.TestCase):
    """Architecture checks held as expected failures until their implementation stage."""

    @classmethod
    def setUpClass(cls):
        cls.manager_tree = _load_tree(MANAGER_PATH)

    @unittest.expectedFailure
    def test_operation_state_transitions_are_owned_by_scope(self):
        """BUSY belongs to _OperationScope; READY may also be an init commit."""
        self.assertIsNotNone(self.manager_tree, "manager.py must be present")
        parent_of = {
            child: parent
            for parent in ast.walk(self.manager_tree)
            for child in ast.iter_child_nodes(parent)
        }

        violations = []
        seen = 0
        for node in ast.walk(self.manager_tree):
            if not isinstance(node, ast.Call) or _call_attr(node) not in {
                "set_state", "try_set_state"
            }:
                continue
            if not node.args:
                continue
            targets_busy = any(_enum_member(arg, "BUSY") for arg in node.args)
            targets_ready = any(_enum_member(arg, "READY") for arg in node.args)
            if not (targets_busy or targets_ready):
                continue

            seen += 1
            function_name = None
            class_name = None
            parent = parent_of.get(node)
            while parent is not None:
                if function_name is None and isinstance(
                    parent, (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    function_name = parent.name
                if isinstance(parent, ast.ClassDef):
                    class_name = parent.name
                    break
                parent = parent_of.get(parent)

            if targets_busy and class_name != "_OperationScope":
                violations.append(
                    f"{class_name or '<module>'}.{function_name or '<unknown>'}: BUSY"
                )
            elif targets_ready and class_name != "_OperationScope" and function_name not in {
                "initialize", "_initialize_locked"
            }:
                violations.append(
                    f"{class_name or '<module>'}.{function_name or '<unknown>'}: READY"
                )

        self.assertGreater(seen, 0, "operation-state transition sites must be discoverable")
        self.assertFalse(violations, "state transitions outside their owner: " + "; ".join(violations))

    @unittest.expectedFailure
    def test_forbidden_nested_public_calls_are_absent(self):
        """Internal recovery/relaunch paths must not call public lifecycle/verb methods."""
        self.assertIsNotNone(self.manager_tree, "manager.py must be present")
        functions = {fn.name: fn for fn in _iter_functions(self.manager_tree)}
        recovery = functions.get("_recover_browser")
        self.assertIsNotNone(recovery, "_recover_browser must remain auditable")

        forbidden = {
            "initialize",
            "shutdown",
            "ensure_healthy",
            "navigate",
            "click",
            "type_text",
            "reload",
            "go_back",
            "go_forward",
            "open_new_tab",
            "close_tab",
            "switch_tab",
        }
        calls = {
            node.func.attr
            for node in ast.walk(recovery)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
        }
        self.assertFalse(calls & forbidden, f"forbidden nested calls: {sorted(calls & forbidden)}")

    def test_register_entry_is_immediately_followed_by_try(self):
        """Registration must be the last statement before the protected try."""
        self.assertIsNotNone(self.manager_tree, "manager.py must be present")
        registering_functions = []
        for fn in _iter_functions(self.manager_tree):
            body = getattr(fn, "body", [])
            for index, statement in enumerate(body):
                if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
                    continue
                value = statement.value
                if not any(
                    isinstance(node, ast.Call) and _call_attr(node) == "_register_entry"
                    for node in ast.walk(value)
                ):
                    continue
                registering_functions.append(fn.name)
                self.assertLess(index + 1, len(body), f"{fn.name}: registration cannot end the function")
                self.assertIsInstance(
                    body[index + 1],
                    ast.Try,
                    f"{fn.name}: a protected try must immediately follow registration",
                )
        self.assertTrue(registering_functions, "_register_entry call sites must be discoverable")

    def test_register_finally_references_only_pre_try_names(self):
        """The finalizer must not depend on variables assigned inside the try."""
        self.assertIsNotNone(self.manager_tree, "manager.py must be present")
        checked = 0

        for fn in _iter_functions(self.manager_tree):
            body = getattr(fn, "body", [])
            args = {
                arg.arg
                for arg in (
                    list(fn.args.posonlyargs)
                    + list(fn.args.args)
                    + list(fn.args.kwonlyargs)
                )
            }
            for index, statement in enumerate(body):
                if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
                    continue
                value = statement.value
                if not any(
                    isinstance(node, ast.Call) and _call_attr(node) == "_register_entry"
                    for node in ast.walk(value)
                ):
                    continue
                if index + 1 >= len(body) or not isinstance(body[index + 1], ast.Try):
                    continue

                protected_try = body[index + 1]
                finalizer_calls = [
                    node
                    for statement in protected_try.finalbody
                    for node in ast.walk(statement)
                    if isinstance(node, ast.Call) and _call_attr(node) == "_finalize"
                ]
                self.assertTrue(finalizer_calls, f"{fn.name}: outer finally must call _finalize")
                pre_try_names = set(args)
                for prior in body[:index + 1]:
                    pre_try_names.update(
                        node.id for node in ast.walk(prior)
                        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
                    )
                loaded_names = {
                    node.id
                    for statement in protected_try.finalbody
                    for node in ast.walk(statement)
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                }
                self.assertLessEqual(
                    loaded_names,
                    pre_try_names,
                    f"{fn.name}: finally reads names not bound before try: "
                    f"{sorted(loaded_names - pre_try_names)}",
                )
                checked += 1

        self.assertGreater(checked, 0, "no protected registration/finalizer pair was found")

    @unittest.expectedFailure
    def test_scope_enter_has_no_await_after_busy_transition(self):
        """BUSY is the final synchronous action in scope entry."""
        self.assertIsNotNone(self.manager_tree, "manager.py must be present")
        scope = next(
            (
                node for node in self.manager_tree.body
                if isinstance(node, ast.ClassDef) and node.name == "_OperationScope"
            ),
            None,
        )
        self.assertIsNotNone(scope, "_OperationScope must exist in manager.py")
        enter = next(
            (
                node for node in scope.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == "enter"
            ),
            None,
        )
        self.assertIsNotNone(enter, "_OperationScope.enter must exist")

        transition_index = None
        for index, statement in enumerate(enter.body):
            if any(
                isinstance(node, ast.Call)
                and _call_attr(node) in {"set_state", "try_set_state"}
                and any(_enum_member(arg, "BUSY") for arg in node.args)
                for node in ast.walk(statement)
            ):
                transition_index = index
        self.assertIsNotNone(transition_index, "BUSY transition must be visible in enter")
        later_awaits = [
            node for statement in enter.body[transition_index + 1:]
            for node in ast.walk(statement)
            if isinstance(node, ast.Await)
        ]
        self.assertFalse(later_awaits, "no await may follow the BUSY transition")

    @unittest.expectedFailure
    def test_exit_paths_enter_absorbing_cleanup_without_prior_await(self):
        """Failure/unwind paths synchronously mark EXITING and register the child before yielding."""
        self.assertIsNotNone(self.manager_tree, "manager.py must be present")
        functions = [
            fn for fn in _iter_functions(self.manager_tree)
            if fn.name in {"exit_failure", "_unwind"}
        ]
        self.assertTrue(functions, "scope failure/unwind methods must be discoverable")

        for fn in functions:
            self.assertTrue(fn.body, f"{fn.name} must not be empty")
            first = fn.body[0]
            self.assertTrue(
                isinstance(first, (ast.Assign, ast.AnnAssign))
                and any(
                    isinstance(node, ast.Attribute) and node.attr == "phase"
                    for node in ast.walk(first)
                ),
                f"{fn.name}: first statement must synchronously set entry.phase",
            )

            child_create_index = None
            for index, statement in enumerate(fn.body):
                if any(
                    isinstance(node, ast.Call) and _call_attr(node) == "ensure_future"
                    for node in ast.walk(statement)
                ):
                    child_create_index = index
                    break
            self.assertIsNotNone(
                child_create_index,
                f"{fn.name}: cleanup child must be created in this synchronous exit block",
            )

            prior_statements = fn.body[:child_create_index]
            self.assertFalse(
                any(
                    isinstance(node, ast.Await)
                    for statement in prior_statements
                    for node in ast.walk(statement)
                ),
                f"{fn.name}: no await is allowed before cleanup child creation",
            )

            pre_await_statements = fn.body[:child_create_index + 1]
            self.assertTrue(
                any(
                    isinstance(node, ast.Call)
                    and _call_attr(node) == "add"
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Attribute)
                    and node.func.value.attr == "children"
                    for statement in pre_await_statements
                    for node in ast.walk(statement)
                ),
                f"{fn.name}: child must be added to entry.children before awaiting",
            )
            self.assertTrue(
                any(
                    isinstance(node, ast.Attribute)
                    and node.attr == "absorbing"
                    and isinstance(node.ctx, ast.Store)
                    for statement in pre_await_statements
                    for node in ast.walk(statement)
                ),
                f"{fn.name}: absorbing must be set before awaiting",
            )

    def test_new_lifecycle_code_does_not_use_bare_asyncio_wait_for(self):
        """New lifecycle primitives must use bounded(), not asyncio.wait_for()."""
        lifecycle_tree = _load_tree(LIFECYCLE_PATH)
        self.assertIsNotNone(lifecycle_tree, "browser/v3/lifecycle.py must exist")
        bare_wait_for = [
            node for node in ast.walk(lifecycle_tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "wait_for"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "asyncio"
        ]
        self.assertFalse(bare_wait_for, "asyncio.wait_for is forbidden in new lifecycle code")


if __name__ == "__main__":
    unittest.main()
