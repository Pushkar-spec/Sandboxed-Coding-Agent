from codeagent.domain.model import EvaluationReport, SandboxResult, TaskSpec


class ArtifactEvaluator:
    """Check whether the expected output files were generated."""

    def evaluate(
        self,
        spec: TaskSpec,
        result: SandboxResult,
        proposed_files: tuple[str, ...] = (),
    ) -> EvaluationReport:
        expected = spec.expected_artifacts

        if not expected:
            return EvaluationReport(
                passed=True,
                feedback=("No output artifacts were required.",),
            )

        generated_files = set(result.artifacts.keys()) | set(proposed_files)

        missing = tuple(
            extension
            for extension in expected
            if not any(path.endswith(extension) for path in generated_files)
        )

        if missing:
            return EvaluationReport(
                passed=False,
                feedback=(f"Missing expected artifacts: {', '.join(missing)}",),
                failed_criteria=tuple(
                    f"Generate an output file with extension {extension}." for extension in missing
                ),
            )

        return EvaluationReport(
            passed=True,
            feedback=("All expected artifacts were generated.",),
        )
