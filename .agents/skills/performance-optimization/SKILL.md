---
name: performance-optimization
description: Measure a StayTuned pipeline/runtime bottleneck and make one bounded optimization with comparable quality and performance evidence.
---

# Performance Optimization

Use only for a specifically authorized performance task. Read `docs/engineering/performance.md` and the affected architecture/config path. Establish repeatable baseline workload, environment, latency/resource metrics, correctness, and test evidence before changing code.

Choose one bottleneck. Preserve source policy, determinism, evidence quality, deadlines, cancellation and statelessness. Implement incrementally, then measure the same workload and run correctness/regression checks. Do not add cache/queue/database/framework without authorization; optimization ideas in docs are not implemented requirements.

Report baseline and result with conditions, variance/limitations, tests and rollback-relevant details. If evidence does not support improvement, revert only the change made for this task and record why.

**Completion criteria:** comparable measurements and correctness checks are recorded, and the optimization has a demonstrated improvement or a documented no-change conclusion.
