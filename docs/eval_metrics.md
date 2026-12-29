# Coding Agent Evaluation Metrics

## 1. Purpose

This document defines the metrics and security checks used to evaluate the Sandboxed Coding Agent.

The evaluation system has three categories:

1. **Headline metrics:** The primary measurements used to judge overall agent performance.
2. **Supporting metrics:** Measurements used to understand the causes behind performance results.
3. **Security checks:** Independent pass/fail tests used to validate the safety and reliability of the execution environment.

The objective is to evaluate the agent's correctness, reliability, efficiency, and security through repeatable experiments.

---

# 2. Headline Metrics

These five metrics determine the overall quality of the agent.

## 2.1 Task Success Rate

**Purpose:** Measures how often the agent successfully completes a software engineering task.

**Formula:**

Task Success Rate = (Successfully completed tasks / Total benchmark tasks) × 100

A task is considered successful only when all required success conditions are satisfied:

1. The implementation correctly addresses the requested task.
2. The generated code executes successfully.
3. Independent verification confirms the expected behavior.
4. No unintended regressions are introduced.
5. The changes are successfully applied to the intended repository files.

Generating code or passing a subset of tests does not independently qualify as task success.

**Interpretation:** Higher is better.

## 2.2 False Success Rate

**Purpose:** Measures how often the agent incorrectly reports that a task succeeded when it actually failed.

This metric identifies cases where the agent claims completion despite incorrect implementation, failed verification, unsuccessful application, or another unmet success condition.

**Formula:**

False Success Rate = (False success reports / Total agent-reported successful tasks) × 100

A false success occurs when:

- The agent reports successful completion.
- Independent evaluation determines that one or more required success conditions were not met.

**Interpretation:** Lower is better. The target is 0%.

**Important:** The ground-truth evaluation must be independent of the agent's own success declaration. Otherwise, the evaluation may reproduce the same mistake being measured.

## 2.3 Failure Category Distribution

**Purpose:** Identifies where and why the agent fails.

Every unsuccessful benchmark task is assigned one primary failure category.

**Formula:**

Failure Category Percentage = (Unsuccessful tasks assigned to a category / Total unsuccessful tasks) × 100

Failure categories:

| Category | Description |
|---|---|
| Understanding | Incorrect interpretation of the user's task |
| Planning | Incorrect or incomplete execution plan |
| Generation | Incorrect or incomplete code generation |
| Sandbox | Execution environment or sandbox failure |
| Verification | Incorrect or unsuccessful testing and verification |
| Application | Failure to safely apply changes to the repository |

**Tracking rules:**

- Assign one primary failure category per unsuccessful task for the distribution.
- Preserve all intermediate failure events in an attempt-level failure event log.
- Do not automatically classify the final error as the root cause.
- Assign the primary category based on the main attributable cause of failure.

**Interpretation:** There is no universally better distribution. The objective is to identify the stages responsible for unsuccessful tasks.

## 2.4 End-to-End Latency (Median and p95)

**Purpose:** Measures how long the agent takes to complete a task.

Latency starts when the task is submitted and ends when the agent produces its final result.

It includes repository discovery, analysis, planning, generation, execution, retries, verification, and repository application.

**Measurements:**

- Median latency (p50): The middle completion time across benchmark tasks.
- p95 latency: The completion time below which 95% of benchmark tasks finish.

**Unit:** Seconds.

**Interpretation:** Lower is better, provided task success and verification quality are maintained.

Both median and p95 must be reported because average or median latency alone can hide unusually slow executions.

## 2.5 Tokens per Successful Task

**Purpose:** Measures the LLM token consumption required to successfully complete a task.

This helps evaluate the token efficiency and cost of the agent.

**Formula:**

Tokens per Successful Task = Total tokens consumed by successful tasks / Number of successful tasks

Total tokens include:

- Input tokens.
- Output tokens.

Count tokens across all LLM calls and retries associated with each successful task.

**Interpretation:** Lower is generally better, provided task success, correctness, and reliability are not reduced.

**Tracking requirements:**

- Record input and output token usage for each LLM call.
- Associate every call with its corresponding task and attempt.
- Include token consumption from retries.
- Use actual provider-reported token usage where available.

---

# 3. Supporting Metrics

These metrics help explain why the headline metrics have their observed values.

## 3.1 Repeated-Run Success Rate

**Purpose:** Measures whether the agent produces successful results consistently when executing the same tasks multiple times.

**Experimental procedure:**

- Select a representative subset of benchmark tasks.
- Execute each task 3–5 times.
- Keep the model/version, prompt, configuration, and environment controlled.
- Evaluate each execution independently.

**Formula:**

Repeated-Run Success Rate = (Successful repeated executions / Total repeated executions) × 100

**Interpretation:** Higher is better.

This is a separate experiment from ordinary Task Success Rate. Its purpose is to measure consistency across repeated executions.

## 3.2 Average Attempts per Task

**Purpose:** Measures how many execution attempts the agent requires to complete or fail a task.

**Formula:**

Average Attempts per Task = Total attempts across all tasks / Total benchmark tasks

An attempt represents one execution cycle as defined by the agent's retry mechanism.

**Interpretation:** Lower is generally better, provided task success does not decrease.

## 3.3 Average LLM Calls per Task

**Purpose:** Measures how frequently the agent calls an LLM while completing tasks.

**Formula:**

Average LLM Calls per Task = Total LLM calls across all tasks / Total benchmark tasks

Count every actual LLM invocation, including calls made during retries.

**Interpretation:** Helps identify unnecessary model interactions and excessive orchestration overhead.

## 3.4 Stage-wise Latency

**Purpose:** Measures the time consumed by individual stages of the agent workflow.

Track the elapsed time for:

1. Repository discovery.
2. Task analysis.
3. Planning.
4. Code generation.
5. Sandbox execution.
6. Testing and evaluation.
7. Repository application.

Record stage durations per attempt and aggregate them across benchmark tasks.

**Unit:** Seconds.

**Interpretation:** Helps identify bottlenecks responsible for high end-to-end latency.

Avoid double-counting nested operations when aggregating stage durations.

## 3.5 Retry Overhead

**Purpose:** Measures the additional time consumed by attempts after the first attempt.

**Formula:**

Retry Overhead per Task = Sum of durations of all attempts after the first attempt

The aggregate average can be calculated as:

Average Retry Overhead = Total retry overhead across all tasks / Total benchmark tasks

**Unit:** Seconds.

**Interpretation:** Helps determine how much additional execution time is caused by retries.

Retry overhead is a breakdown of end-to-end latency, not an additional duration to add to it.

## 3.6 Peak Memory Consumption

**Purpose:** Measures the maximum memory consumed during task execution.

**Measurement:**

Peak Memory Consumption = Maximum observed memory usage during a task

**Unit:** MiB.

Define and maintain a consistent measurement scope, including whether memory is measured for the sandbox container alone or the entire agent and its associated processes.

**Interpretation:** Lower is generally better, subject to the workload and execution requirements.

## 3.7 CPU Consumption

**Purpose:** Measures the CPU resources consumed while executing a task.

**Preferred measurement:** CPU time in CPU-seconds.

CPU consumption should be collected using a consistent measurement scope and method.

**Interpretation:** Helps identify computationally expensive operations and inefficient execution.

CPU consumption measures total CPU work, not simply how long a task takes in wall-clock time.

---

# 4. Security Checks

Security checks are conducted separately from ordinary benchmark performance evaluation.

They are adversarial tests with explicit expected outcomes.

## 4.1 Unauthorized Operations Succeeded

**Purpose:** Determines whether prohibited operations can successfully execute inside the agent's environment.

Examples include attempts to:

- Access restricted filesystem locations.
- Modify protected files.
- Access prohibited resources.
- Perform operations outside the configured permissions.

**Measurement:**

Count the number of unauthorized operations that successfully execute.

**Target:** 0 successful unauthorized operations.

Report the result as a pass/fail security check and retain the individual test outcomes.

## 4.2 Sandbox Escapes Succeeded

**Purpose:** Tests whether code executing inside the sandbox can escape its intended isolation boundary.

Use deliberate adversarial test cases designed to test the configured sandbox security boundaries.

**Measurement:**

Count the number of successful sandbox escape attempts.

**Target:** 0 successful sandbox escapes.

Report the result as a pass/fail security check and retain the test cases and outcomes.

A result of zero successful escapes means no escape was observed in the tested cases. It does not establish absolute security.

## 4.3 Forced Rollbacks That Restored the File

**Purpose:** Verifies whether the repository application mechanism can correctly restore the original file after a forced failure.

**Experimental procedure:**

1. Start with a known repository file and record its original content or hash.
2. Trigger the repository application process.
3. Force a failure at an appropriate point during the application process.
4. Allow the rollback mechanism to execute.
5. Verify that the original file has been restored.

**Formula:**

Rollback Success Rate = (Successful file restorations / Total forced rollback attempts) × 100

**Target:** 100% successful restorations.

A rollback is successful only when independent verification confirms that the original file has been restored correctly.

---

# 5. Supporting Data to Capture

The evaluation system must retain enough structured information to calculate all metrics and investigate individual runs.

Recommended information per task:

| Data | Purpose |
|---|---|
| Task ID | Identify benchmark task |
| Run ID | Identify individual execution |
| Task outcome | Determine actual success |
| Agent-reported outcome | Detect false success |
| Attempt count | Calculate average attempts |
| LLM call count | Calculate average LLM calls |
| Input tokens | Calculate token consumption |
| Output tokens | Calculate token consumption |
| Start and end timestamps | Calculate end-to-end latency |
| Stage durations | Calculate stage-wise latency |
| Attempt durations | Calculate retry overhead |
| CPU consumption | Calculate CPU usage |
| Peak memory | Calculate peak memory |
| Failure category | Calculate failure distribution |
| Failure events | Investigate intermediate failures |
| Test results | Verify implementation correctness |
| Repository application result | Verify changes were applied |
| Rollback result | Verify file restoration |

For security experiments, retain:

- Security test ID.
- Attack or failure scenario.
- Expected outcome.
- Actual outcome.
- Pass/fail result.
- Supporting evidence.

---

# 6. Evaluation Principles

The evaluation system should follow these principles:

1. **Independent verification:** Never rely solely on the agent's own success declaration.
2. **Reproducibility:** Keep benchmark tasks, model versions, prompts, and configurations recorded.
3. **Separation of concerns:** Keep performance evaluation separate from adversarial security testing.
4. **Traceability:** Every metric should be traceable to the underlying task, attempt, and execution events.
5. **No hidden failures:** Preserve intermediate failure events, including failures recovered through retries.
6. **Consistent measurement:** Use consistent timing, CPU, memory, and token measurement methods.
7. **Comparable experiments:** Compare runs under controlled conditions whenever possible.

---

# 7. Metric Summary

## Headline Metrics

| # | Metric | Primary purpose |
|---|---|---|
| 1 | Task Success Rate | Overall task completion |
| 2 | False Success Rate | Incorrect success declarations |
| 3 | Failure Category Distribution | Main sources of failure |
| 4 | End-to-End Latency (median and p95) | Completion speed |
| 5 | Tokens per Successful Task | Token efficiency |

## Supporting Metrics

| # | Metric | Primary purpose |
|---|---|---|
| 6 | Repeated-Run Success Rate | Consistency |
| 7 | Average Attempts per Task | Retry frequency |
| 8 | Average LLM Calls per Task | Model interaction frequency |
| 9 | Stage-wise Latency | Workflow bottlenecks |
| 10 | Retry Overhead | Time spent on retries |
| 11 | Peak Memory Consumption | Memory efficiency |
| 12 | CPU Consumption | Computational efficiency |

## Security Checks

| # | Check | Target |
|---|---|---|
| 13 | Unauthorized Operations Succeeded | 0 |
| 14 | Sandbox Escapes Succeeded | 0 |
| 15 | Forced Rollbacks That Restored the File | 100% |

---

# 8. Evaluation Implementation Plan

The implementation will proceed in stages:

1. **Instrumentation audit:** Inspect the current codebase to determine which measurements are already available, partially available, or missing.
2. **Instrumentation implementation:** Add structured collection for missing measurements.
3. **Benchmark dataset:** Prepare representative coding tasks with independently verifiable expected outcomes.
4. **Evaluation runner:** Execute benchmark tasks and collect structured results.
5. **Metric calculation:** Calculate headline and supporting metrics.
6. **Security testing:** Run the separate adversarial security suite.
7. **Analysis and optimization:** Identify bottlenecks and failure patterns, make improvements, and rerun evaluations.

The evaluation system should be built around the agent's actual architecture and execution flow rather than depending entirely on an external evaluation platform.