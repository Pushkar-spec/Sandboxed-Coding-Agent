from codeagent.domain.model import EvaluationReport, SandboxResult


class ProcessEvaluator:
    """Evaluate whether generated code executed successfully."""

    def evaluate(self, result: SandboxResult) -> EvaluationReport:
        if result.timed_out:
            return EvaluationReport(
                passed=False,
                feedback=("Execution exceeded the allowed time.",),
                failed_criteria=("Code must finish within the execution timeout.",),
            )

        if result.oom_killed:
            return EvaluationReport(
                passed=False,
                feedback=("Execution was terminated due to memory exhaustion.",),
                failed_criteria=("Code must execute within the memory limit.",),
            )

        if result.exit_code != 0:
            return EvaluationReport(
                passed=False,
                feedback=(result.stderr or "Execution failed.",),
                failed_criteria=("Code must execute without runtime errors.",),
            )

        return EvaluationReport(
            passed=True,
            feedback=("Code executed successfully.",),
        )
