
from codeagent.application.test_suite_runner import TestSuiteRunner
from codeagent.domain.model import SandboxConfig
from codeagent.sandbox.docker_sandbox import DockerSandbox

runner = TestSuiteRunner(sandbox=DockerSandbox())

solution_code = """
def add(a, b):
    return a + b
"""

test_harness = '''
import json
import sys
import unittest


class TestSolution(unittest.TestCase):

    def test_add_small_numbers(self):
        import solution
        self.assertEqual(solution.add(2, 3), 5)

    def test_add_large_numbers(self):
        import solution
        self.assertEqual(solution.add(10, 20), 30)


suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestSolution)

result = unittest.TestResult()
suite.run(result)

failures = result.failures + result.errors

report = {
    "passed": result.wasSuccessful() and result.testsRun > 0,
    "total_tests": result.testsRun,
    "passed_tests": result.testsRun - len(failures),
    "failed_tests": len(failures),
    "failures": [
        {"test": str(test), "message": message}
        for test, message in failures
    ],
}

print("CODEAGENT_TEST_REPORT:" + json.dumps(report))

sys.exit(0 if report["passed"] else 1)
'''

result = runner.run(
    solution_code=solution_code,
    test_harness=test_harness,
    config=SandboxConfig(),
)

print("\n--- TEST SUITE RESULT ---")
print("Exit code:", result.exit_code)
print("Timed out:", result.timed_out)
print("Stdout:", result.stdout)
print("Stderr:", result.stderr)
