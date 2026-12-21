import ast


# abstract syntax tr (AST) module to parse the Python code.
class TestHarnessValidationError(Exception):
    __test__ = False
    """Raised when a generated test harness violates validation rules."""


class TestHarnessValidator:
    __test__ = False
    """Validate generated pytest harnesses before sandbox execution."""

    BLOCKED_IMPORTS = {
        "os",
        "sys",
        "subprocess",
        "socket",
        "ctypes",
        "multiprocessing",
        "threading",
        "importlib",
        "shutil",
        "pickle",
        "pty",
        "signal",
    }

    BLOCKED_CALLS = {
        "eval",
        "exec",
        "compile",
        "__import__",
        "breakpoint",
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
        self._validate_test_functions(tree)

    def _validate_imports(self, tree: ast.AST) -> None:
        """Reject imports of explicitly blocked modules."""

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module = alias.name.split(".")[0]
                    if module in self.BLOCKED_IMPORTS:
                        raise TestHarnessValidationError(f"Import of '{module}' is not allowed.")

            elif isinstance(node, ast.ImportFrom):
                if node.module is None:
                    raise TestHarnessValidationError("Relative imports are not allowed.")

                module = node.module.split(".")[0]
                if module in self.BLOCKED_IMPORTS:
                    raise TestHarnessValidationError(f"Import of '{module}' is not allowed.")

    def _validate_calls(self, tree: ast.AST) -> None:
        """Reject explicitly blocked built-in function calls."""

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            if isinstance(node.func, ast.Name):
                if node.func.id in self.BLOCKED_CALLS:
                    raise TestHarnessValidationError(f"Call to '{node.func.id}' is not allowed.")

    def _validate_test_functions(self, tree: ast.AST) -> None:
        """Ensure at least one pytest test function exists."""

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                if node.name.startswith("test_"):
                    return

            if isinstance(node, ast.AsyncFunctionDef):
                if node.name.startswith("test_"):
                    return

        raise TestHarnessValidationError("Test harness must contain at least one test function.")
