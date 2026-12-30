# Launch notes

Use these as drafts, not as posts to cross-post verbatim. Lead with the reproducible failure and ask for technical feedback, not stars.

## Show HN draft

**Title:** Show HN: PlanCanary – Catch SQLite migrations that change plans or results

I built PlanCanary to catch a migration that passes tests but quietly turns an indexed lookup into a scan. It opens a fixture database read-only, runs the migration on an in-memory copy, then compares the same bound queries on both sides. The demo also shows a changed checkout total with the same row count and query plan.

Interactive example: https://k1yr5.github.io/plancanary/
Code: https://github.com/k1yr5/plancanary

It uses Python's standard library and is SQLite-only. Plan warnings aren't latency measurements; they're reasons to look closer. If you ship SQLite migrations, what kind of query contract would you actually put in CI?

## Short demo script

1. Open Order history: 14 rows before, 14 after; `SEARCH ... USING COVERING INDEX` becomes `SCAN orders`.
2. Click Failed, then expand Checkout total: 1 row before, 1 after; identical plan and a changed result.
3. Show `python -m plancanary demo` and the `--fail-on warning` CI switch.

## First week

- Ask a few SQLite application maintainers to try it against a scrubbed fixture. Ask which findings were noisy, and which changes they would have missed.
- Share the runnable demo once in a relevant community that permits project posts. Answer questions and fold feedback into the examples.
- Track real installations and reports as adoption signals, not just the star count. Don't add telemetry to collect them; use voluntary feedback and public mentions.
