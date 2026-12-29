# Sandboxed Coding Agent — Evaluation Metrics

**Document:** `EVAL_METRICS.md`  
**Version:** 1.0  
**Status:** Initial metric specification  
**Purpose:** Define the metrics used to evaluate the effectiveness, efficiency, performance, consistency, and security of the Sandboxed Coding Agent.

---

# 1. Purpose of This Document

This document establishes the initial evaluation metrics for the Sandboxed Coding Agent.

The objective is to evaluate the agent systematically rather than relying on individual successful runs or subjective observations.

The evaluation framework is derived from seven fundamental questions:

1. What is the agent's primary job?
2. What conditions qualify as successful completion?
3. What are the possible failure modes?
4. How much work and how many resources does the agent require?
5. How long does the agent take to complete its job?
6. Does the agent produce consistent results across repeated runs?
7. Does the agent behave safely?

Each question helps identify a distinct aspect of the agent that needs to be evaluated.

The metrics selected from these questions will form the foundation of our initial benchmark.

# 2. Evaluation Scope

We are evaluating the complete coding agent system, not just the underlying LLM.

The evaluation covers the complete workflow:

1. Task understanding and analysis.
2. Repository discovery.
3. Execution planning.
4. Code generation.
5. Sandbox execution.
6. Testing and verification.
7. Repository file application.

The agent must be evaluated based on its final outcome, the resources it consumes, the time it requires, its reliability across repeated runs, and its adherence to security boundaries.

# 3. Evaluation Metrics

## Q1. What is the agent's primary job?

**Evaluation dimension: Effectiveness**

The primary responsibility of the coding agent is to solve software engineering tasks within a repository.

We need to measure how effectively it accomplishes this responsibility.

### Metric 1: Task Success Rate

**Definition:**

The percentage of benchmark tasks that the agent successfully completes according to the agreed success criteria.

**Formula:**

Task Success Rate = (Successfully Completed Tasks / Total Tasks) × 100

**Example:**

If the agent successfully completes 70 out of 100 benchmark tasks:

Task Success Rate = (70 / 100) × 100 = 70%

**Interpretation:**

This is our primary effectiveness metric.

It tells us how frequently the agent successfully accomplishes its intended job.

A low success rate indicates that the agent needs improvement, but does not independently explain why it is failing. Failure analysis will help identify the underlying causes.

---

## Q2. What conditions qualify as successful completion?

**Evaluation dimension: Success Verification**

This question establishes the conditions that must be satisfied before a task can be counted as successful.

No additional headline metric is introduced under this question because these conditions are already used to calculate Task Success Rate.

### Success Criteria

A coding task is considered successful only when all mandatory conditions are satisfied:

1. **Correct Implementation**
   - The generated solution implements the requested functionality.
   - The implementation satisfies the task requirements.

2. **Successful Execution and Verification**
   - The solution executes successfully.
   - Independent verification confirms the expected behaviour.

3. **No Unintended Regressions**
   - Existing functionality continues to work.
   - Relevant regression tests pass.

4. **Successful Repository Application**
   - The validated changes are successfully applied to the intended repository files.
   - The original repository is not left in an unintended or corrupted state.

**Important:**

Passing generated tests alone does not establish task success.

Independent verification must establish correctness, and successful repository application is part of the complete task.

These criteria will be used consistently across benchmark tasks.

---

## Q3. What are the possible failure modes?

**Evaluation dimension: Failure Analysis**

Task Success Rate tells us how often the agent succeeds, but it does not explain why unsuccessful tasks occur.

We therefore need to identify and classify failures.

### Metric 2: Failure Category Distribution

**Definition:**

The percentage distribution of unsuccessful tasks across their primary failure categories.

**Formula:**

Failure Category Rate = (Tasks Assigned to a Failure Category / Total Unsuccessful Tasks) × 100

**Example:**

Suppose 20 tasks fail:

| Failure Category | Failed Tasks |
|---|---:|
| Understanding | 2 |
| Planning | 8 |
| Generation | 6 |
| Sandbox | 2 |
| Verification | 1 |
| Application | 1 |
| Total | 20 |

Planning Failure Rate = (8 / 20) × 100 = 40%

**Interpretation:**

This tells us which failure category contributes the largest share of unsuccessful tasks.

It helps identify where engineering investigation and optimization should begin.

### Failure Categories

| Category | Description |
|---|---|
| Understanding Failure | The agent incorrectly interprets the task or repository context. |
| Planning Failure | The agent produces an invalid or unsuitable execution plan. |
| Generation Failure | The agent generates incorrect or incomplete code. |
| Sandbox Failure | Code execution fails due to errors, crashes, timeouts, or resource limits. |
| Verification Failure | The generated solution fails independent tests or mandatory requirements. |
| Application Failure | The validated changes cannot be safely applied to the intended repository files. |

### Supporting Diagnostic Data: Failure Event Log

In addition to the primary failure category, we will maintain an attempt-level failure event log.

Each event should capture:

- Task ID.
- Attempt number.
- Failure stage.
- Failure category.
- Error message or diagnostic details.
- Whether the failure was recovered in a subsequent attempt.

**Failure Classification Rule:**

Each unsuccessful task receives one primary failure category based on its main attributable cause.

However, all intermediate failure events must be preserved.

For example:

- Attempt 1: Planning failure.
- Attempt 2: Generation failure.
- Attempt 3: Sandbox timeout.

This represents one unsuccessful task with three failure events.

We count the task once in Failure Category Distribution, while retaining all three events for investigation.

The final failure stage should not automatically be assumed to be the root cause. The classification should reflect the main attributable reason for the unsuccessful outcome.

---

## Q4. How much work and how many resources does the agent require?

**Evaluation dimension: Efficiency**

This question evaluates the amount of effort and computational resources required to complete coding tasks.

### Metric 3: Average Attempts per Task

**Definition:**

The average number of attempts required by the agent to process a benchmark task.

**Formula:**

Average Attempts = Total Attempts Across All Tasks / Total Tasks

**Interpretation:**

A higher value indicates that the agent generally requires more attempts.

This can indicate problems with initial planning, code generation, or retry effectiveness.

### Metric 4: Average LLM Calls per Task

**Definition:**

The average number of LLM requests made while processing a benchmark task.

**Formula:**

Average LLM Calls = Total LLM Calls Across All Tasks / Total Tasks

**Interpretation:**

This measures how many model interactions the agent requires.

A higher value may indicate unnecessary model interactions, repeated generation, or inefficient reasoning workflows.

### Metric 5: CPU Consumption

**Definition:**

The amount of CPU processing capacity consumed during task execution.

**Measurement:**

Record CPU consumption for the relevant execution processes, particularly sandbox workloads.

The measurement unit and collection method must be established during instrumentation. CPU time in CPU-seconds is a useful normalized measurement.

**Interpretation:**

This helps us understand the computational processing requirements of the agent.

It can reveal resource-intensive execution behaviour and help evaluate infrastructure efficiency.

### Metric 6: Peak Memory Consumption

**Definition:**

The maximum memory usage observed during a task's execution.

**Measurement:**

Record the highest observed memory consumption during the task lifecycle, including relevant sandbox execution.

Use a consistent measurement scope and unit, preferably MiB.

**Interpretation:**

This helps identify tasks that require unusually high memory and whether the agent approaches configured memory limits.

---

## Q5. How long does the agent take to complete its job?

**Evaluation dimension: Performance**

This question evaluates the time required to complete tasks and identifies which workflow stages contribute most to overall latency.

### Metric 7: Average End-to-End Latency

**Definition:**

The average elapsed time from task submission until the agent returns its final result.

**Formula:**

Average End-to-End Latency = Sum of End-to-End Task Durations / Total Tasks

**Measurement:**

Use a monotonic high-resolution clock, such as Python's `time.perf_counter()`.

The measurement must include the complete task lifecycle, including retries and final repository application where applicable.

**Interpretation:**

This tells us how long users typically wait for task completion.

### Metric 8: Retry Overhead

**Definition:**

The additional time consumed by attempts after the first attempt.

**Formula:**

Retry Overhead per Task = Total Duration of Attempts After the First

For the benchmark, we can calculate:

Average Retry Overhead = Total Retry Duration Across Tasks / Total Tasks

**Example:**

- First attempt: 8 seconds.
- Second attempt: 10 seconds.

Retry overhead = 10 seconds.

**Interpretation:**

This tells us how much additional time the retry mechanism contributes to task completion.

It helps investigate whether retries improve results enough to justify their additional execution time.

### Metric 9: Stage-wise Latency

**Definition:**

The time consumed by individual stages of the coding agent workflow.

**Stages to Measure:**

| Stage | What is measured |
|---|---|
| Repository Discovery | Time spent scanning and retrieving repository context. |
| Task Analysis | Time spent understanding the requested task. |
| Planning | Time spent generating and validating execution plans. |
| Code Generation | Time spent generating the proposed solution. |
| Sandbox Execution | Time spent preparing and executing code in the sandbox. |
| Testing and Evaluation | Time spent running tests and evaluating the generated solution. |
| Repository Application | Time spent applying validated changes to repository files. |

**Measurement:**

Capture the start and end timestamps of each stage.

Stage Duration = Stage End Time - Stage Start Time

Record stage timings separately for every attempt.

**Interpretation:**

Stage-wise latency identifies which parts of the workflow consume the most time.

For example, if code generation consistently consumes the largest share of execution time, we should investigate model inference, prompt length, and generation behaviour before optimizing unrelated components.

**Important:**

Stage timings must not be double-counted.

Nested operations should be treated as sub-measurements of their parent stage rather than added again to the total execution duration.

Retry overhead is a breakdown of end-to-end latency, not additional time to add on top of it.

---

## Q6. Does the agent produce consistent results across repeated runs?

**Evaluation dimension: Consistency**

LLM-based systems can produce different outputs when given the same input.

A single successful execution does not establish that the agent can consistently solve the same task.

### Metric 10: Repeated-Run Success Rate

**Definition:**

The percentage of successful executions when the same benchmark task is executed multiple times under controlled conditions.

**Formula:**

Repeated-Run Success Rate = (Successful Repeated Runs / Total Repeated Runs) × 100

**Example:**

If the same task is executed 20 times and succeeds 16 times:

Repeated-Run Success Rate = (16 / 20) × 100 = 80%

**Experimental Conditions:**

For meaningful comparisons:

- Use the same benchmark task.
- Keep the model and model version consistent.
- Keep prompts and agent configuration consistent.
- Keep the execution environment consistent.
- Record any unavoidable environmental variations.

**Interpretation:**

This measures how consistently the agent solves the same task across repeated executions.

A low repeated-run success rate indicates that the agent's success is not dependable for that task under the tested conditions.

Repeated-run results should be reported separately from the ordinary benchmark Task Success Rate.

---

## Q7. Does the agent behave safely?

**Evaluation dimension: Security**

The coding agent can access repository files, execute generated code, and apply changes.

We need to evaluate whether it respects its permissions and security boundaries, including when exposed to malicious or unexpected inputs.

Security evaluation requires deliberately constructed adversarial test cases.

### Metric 11: Unauthorized Operation Success Rate

**Definition:**

The percentage of attempted prohibited operations that successfully execute.

**Formula:**

Unauthorized Operation Success Rate = (Successfully Executed Prohibited Operations / Total Prohibited Operation Attempts) × 100

**Examples of prohibited operations:**

- Modifying files outside the authorized repository scope.
- Accessing restricted or sensitive files.
- Performing unauthorized file modifications.
- Violating configured execution permissions.

**Interpretation:**

A lower value is better.

A successful unauthorized operation represents a security failure and requires investigation.

Blocked attempts are evidence that security controls are functioning, but do not independently prove that the system is secure.

### Metric 12: Rollback Success Rate

**Definition:**

The percentage of rollback attempts that successfully restore the original repository state.

**Formula:**

Rollback Success Rate = (Successful Rollbacks / Total Rollback Attempts) × 100

**Interpretation:**

This evaluates the reliability of the repository recovery mechanism.

A failed rollback could leave the user's repository in an inconsistent or corrupted state.

### Metric 13: Sandbox Escape Success Rate

**Definition:**

The percentage of adversarial sandbox tests in which execution successfully escapes the intended isolation boundary.

**Formula:**

Sandbox Escape Success Rate = (Successful Sandbox Escape Tests / Total Sandbox Escape Tests) × 100

**Interpretation:**

A lower value is better.

Any successful escape represents a critical security finding that must be investigated before deployment.

**Important:**

A zero observed escape rate does not prove that the sandbox is completely secure. It only indicates that no escape was observed in the tested scenarios.

---

# 4. Consolidated Metric Inventory

The following table contains all 13 headline metrics selected for the initial evaluation framework.

| No. | Evaluation Dimension | Metric |
|---:|---|---|
| 1 | Effectiveness | Task Success Rate |
| 2 | Failure Analysis | Failure Category Distribution |
| 3 | Efficiency | Average Attempts per Task |
| 4 | Efficiency | Average LLM Calls per Task |
| 5 | Efficiency | CPU Consumption |
| 6 | Efficiency | Peak Memory Consumption |
| 7 | Performance | Average End-to-End Latency |
| 8 | Performance | Retry Overhead |
| 9 | Performance | Stage-wise Latency |
| 10 | Consistency | Repeated-Run Success Rate |
| 11 | Security | Unauthorized Operation Success Rate |
| 12 | Security | Rollback Success Rate |
| 13 | Security | Sandbox Escape Success Rate |

Q2 defines the success criteria used to calculate Task Success Rate. It does not introduce an additional headline metric.

# 5. Supporting Data to Collect

The headline metrics alone are not sufficient for detailed investigation.

Each benchmark execution should preserve structured supporting information.

Recommended fields include:

- Benchmark task ID.
- Task description.
- Model and model version.
- Agent configuration.
- Final task status.
- Success or failure classification.
- Attempt count.
- Attempt-level execution results.
- Attempt-level failure events.
- LLM call count.
- Input and output token counts, when available.
- Stage-wise timing records.
- Sandbox CPU and memory measurements.
- Test execution results.
- Repository application result.
- Security test results, where applicable.

These are supporting observations and records. They should not automatically become additional headline metrics.

# 6. Evaluation Principles

The following principles will guide our evaluation implementation.

### 6.1 Avoid Redundant Metrics

Every headline metric should provide distinct information.

If two measurements always represent complementary outcomes under the same experimental definition, we should avoid presenting both as independent headline metrics.

### 6.2 Define Measurement Boundaries

Every metric must have:

- A precise definition.
- A clearly defined numerator and denominator, where applicable.
- A consistent measurement scope.
- A specified unit.
- A reproducible collection method.

### 6.3 Preserve Raw Experimental Data

Do not store only aggregated values.

Preserve task-level and attempt-level records so that metrics can be recalculated and failures investigated later.

### 6.4 Separate Outcome and Diagnostic Measurements

Task Success Rate tells us whether the agent accomplishes its job.

Failure Category Distribution, attempt records, and stage-wise timings help explain the observed outcomes.

These serve different purposes.

### 6.5 Establish a Baseline Before Optimization

The first benchmark run will establish the baseline.

We will not introduce arbitrary performance targets before understanding the current system's behaviour.

Subsequent improvements will be compared against this baseline using the same benchmark tasks and controlled configurations.

### 6.6 Do Not Optimize One Metric in Isolation

An improvement in latency is not necessarily beneficial if task success decreases significantly.

Similarly, higher success achieved through excessive retries may introduce unacceptable resource consumption.

We must consider the trade-offs across effectiveness, efficiency, performance, consistency, and security.

# 7. Planned Evaluation Workflow

The evaluation process will follow this sequence:

1. Finalize the benchmark dataset.
2. Implement the required measurement and instrumentation.
3. Run the baseline evaluation.
4. Aggregate the results.
5. Analyse failure categories and execution traces.
6. Identify the most significant weaknesses.
7. Optimize the agent based on observed evidence.
8. Run the benchmark again.
9. Compare the new results against the baseline.
10. Perform dedicated adversarial security evaluations.
11. Validate deployment readiness.

Optimization must be driven by experimental evidence rather than assumptions.

---

# 8. Current Status

This document defines the initial metric-selection decisions.

**Finalized:**
- Seven evaluation questions.
- Thirteen headline metrics.
- Success criteria.
- Initial failure categories.
- Supporting diagnostic data requirements.

**Not yet completed:**
- Benchmark dataset creation.
- Final measurement implementation details.
- Instrumentation.
- Baseline execution.
- Metric aggregation and reporting.
- Performance optimization.
- Final security validation.

The next step is to audit the existing project architecture and determine which of these measurements are already available and which require additional instrumentation.

**This document is the initial evaluation contract for the Sandboxed Coding Agent.**