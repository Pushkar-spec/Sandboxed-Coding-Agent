import ast


class TestHarnessValidationError(Exception):
    __test__ = False
    """Raised when a generated test harness violates validation rules."""


class TestHarnessValidator:
    """Validate generated pytest harnesses before sandbox execution.

    Note: AST validation is an additional filter only. Docker isolation and
    application-level permissions are the actual execution security boundaries.
    """

    __test__ = False

    BLOCKED_IMPORTS = {
        "os",
        "sys",
        "subprocess",
        "socket",
        "socketserver",
        "ctypes",
        "multiprocessing",
        "threading",
        "importlib",
        "shutil",
        "pickle",
        "pty",
        "signal",
        "builtins",
        "runpy",
        "marshal",
        "code",
        "urllib",
        "http",
        "ftplib",
        "webbrowser",
        "posix",
        "nt",
    }

    BLOCKED_CALLS = {
        "eval",
        "exec",
        "compile",
        "__import__",
        "breakpoint",
        "globals",
        "locals",
        "vars",
    }

    BLOCKED_ATTRIBUTES = {
        "__builtins__",
        "__globals__",
        "__locals__",
        "__code__",
        "__closure__",
        "__subclasses__",
        "__bases__",
        "__base__",
        "__mro__",
        "__import__",
        "__loader__",
        "__spec__",
    }

    def validate(self, test_harness: str) -> None:
        """Validate a test harness. Raise an error if it is rejected."""

        if not test_harness.strip():
            raise TestHarnessValidationError("Test harness cannot be empty.")

        try:
            tree = ast.parse(test_harness)
        except SyntaxError as exc:
            raise TestHarnessValidationError(
                "Test harness contains invalid Python syntax."
            ) from exc

        self._validate_imports(tree)
        self._validate_calls(tree)
        self._validate_attributes(tree)
        self._validate_test_functions(tree)

    def _validate_imports(self, tree: ast.AST) -> None:
        """Reject imports of explicitly blocked modules and relative imports."""

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module = alias.name.split(".")[0]
                    if module in self.BLOCKED_IMPORTS:
                        raise TestHarnessValidationError(f"Import of '{module}' is not allowed.")

            elif isinstance(node, ast.ImportFrom):
                if node.level > 0 or node.module is None:
                    raise TestHarnessValidationError("Relative imports are not allowed.")

                module = node.module.split(".")[0]
                if module in self.BLOCKED_IMPORTS:
                    raise TestHarnessValidationError(f"Import of '{module}' is not allowed.")

    def _validate_calls(self, tree: ast.AST) -> None:
        """Reject explicitly blocked built-in and reflective function calls."""

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            if isinstance(node.func, ast.Name):
                if node.func.id in self.BLOCKED_CALLS:
                    raise TestHarnessValidationError(f"Call to '{node.func.id}' is not allowed.")

                if (
                    node.func.id == "getattr"
                    and len(node.args) >= 2
                    and isinstance(node.args[1], ast.Constant)
                    and isinstance(node.args[1].value, str)
                    and node.args[1].value in self.BLOCKED_ATTRIBUTES
                ):
                    raise TestHarnessValidationError(
                        f"Reflective access to '{node.args[1].value}' is not allowed."
                    )

            elif isinstance(node.func, ast.Attribute):
                if node.func.attr in {"__import__", "eval", "exec"}:
                    raise TestHarnessValidationError(f"Call to '{node.func.attr}' is not allowed.")

                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id in self.BLOCKED_IMPORTS
                ):
                    raise TestHarnessValidationError(
                        f"Call on '{node.func.value.id}' is not allowed."
                    )

    def _validate_attributes(self, tree: ast.AST) -> None:
        """Reject suspicious reflective attribute access commonly used to bypass filters."""

        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in self.BLOCKED_ATTRIBUTES:
                raise TestHarnessValidationError(
                    f"Access to attribute '{node.attr}' is not allowed."
                )

    def _validate_test_functions(self, tree: ast.AST) -> None:
        """Ensure at least one pytest test function exists."""

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                return

            if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith("test_"):
                return

        raise TestHarnessValidationError("Test harness must contain at least one test function.")
