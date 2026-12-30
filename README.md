# PlanCanary

**Same rows. Same tests. Suddenly a table scan.**

PlanCanary runs your SQLite migration on an in-memory copy and checks the queries your app depends on. It catches changed results *and* plan regressions that result-only tests miss.

[**Open interactive demo**](https://k1yr5.github.io/plancanary/) · [Download latest release](https://github.com/k1yr5/plancanary/releases/latest) · [MIT license](LICENSE)

[![CI](https://github.com/k1yr5/plancanary/actions/workflows/ci.yml/badge.svg)](https://github.com/k1yr5/plancanary/actions/workflows/ci.yml)

[![PlanCanary report showing 14 rows before and after an index drop, with SEARCH becoming SCAN](docs/preview.png)](https://k1yr5.github.io/plancanary/)

## Try it

From a checkout, run with Python 3.10 or later. No runtime dependencies or separate `sqlite3` command are needed.

```sh
python -m plancanary demo
python -m plancanary demo --format html --output plancanary-demo.html
```

The built-in demo uses synthetic data: one query loses its index, one returns a different checkout total without a plan change, and one is unaffected. Open the HTML file in a browser to compare the two plans side by side. The demo does not fail the gate, even when its report contains errors.

To install the `plancanary` console command, run `python -m pip install .` from the checkout. It accepts the same arguments as `python -m plancanary`.

## Rehearse a migration

Use a representative **fixture database**, the SQL migration scripts you want to test, and a catalog of deterministic read-only queries. To generate a runnable example:

```sh
python examples/make_fixture.py
python -m plancanary check --db examples/generated/shop.db --migration examples/generated/01-drop-index.sql --queries examples/generated/queries.json
```

The generator creates `examples/generated/` and refuses to overwrite an existing directory. The first check warns about a new scan and sort but exits `0` under the default gate. Add `--fail-on warning` to make warnings fail CI. To test both migrations and save a report:

```sh
python -m plancanary check --db examples/generated/shop.db --migration examples/generated/01-drop-index.sql --migration examples/generated/02-change-total.sql --queries examples/generated/queries.json --format html --output examples/generated/report.html
```

This check exits `1`: the checkout probe still returns one row, but the total in that row changed. The database on disk retains the original total and index. Migration files are applied in the order supplied; the comparison is between the original baseline and the final state, not each intermediate step.

Both `check` and `demo` support `--format text|json|html` (default: `text`). Output goes to stdout unless `--output` names a new file; existing files are not overwritten. A check still produces its report when the gate fails.

| Exit | Meaning |
| --- | --- |
| `0` | The selected gate passed, or a demo report was generated successfully. |
| `1` | The check found an error, or a warning under `--fail-on warning`. |
| `2` | The command could not run or write the report: invalid input, setup, migration, or output error. |

## Query catalog

Supply a UTF-8 JSON array of entries with unique `name` values and one read-only, row-returning SQL statement per `sql` field. Bind positional parameters with an array or named parameters with an object:

```json
[
  {
    "name": "Checkout total",
    "sql": "SELECT total_cents FROM orders WHERE id = :order_id",
    "params": { "order_id": 42 }
  },
  {
    "name": "Order history by total",
    "sql": "SELECT id, total_cents FROM orders WHERE customer_id = ? ORDER BY total_cents, id",
    "params": [7],
    "order": "ordered"
  }
]
```

- `params` defaults to an empty array. Use JSON scalars as values and omit the colon from named keys.
- `order` defaults to `"unordered"`: comparisons ignore row order but preserve duplicate rows and distinguish value types, such as integer `1` and real `1.0`.
- Use `"ordered"` when row order is part of the contract, with an `ORDER BY` that breaks ties. Avoid nondeterministic probes (`random()`, wall-clock expressions, or `LIMIT` without deterministic ordering).

Reports show row counts, not returned values. Review reports before sharing: they include query names, plan details, and database error messages, which may expose schema or other sensitive details.

## What it flags

| Severity | Signal |
| --- | --- |
| Error | A baseline or candidate query fails, or the result rows or column names/order change. |
| Warning | The candidate newly shows a recognized full table scan or a `USE TEMP B-TREE` plan operation. |
| Informational | Other plan changes are visible in the before/after plans and do not affect the gate. |

PlanCanary opens the source database read-only and takes an in-memory SQLite backup. The migrations run on a second in-memory copy, never on the source database. This is **not a sandbox**: only run trusted SQL and use synthetic or scrubbed fixtures, not production databases. Keep probes small (at most 10,000 rows and 16 MiB of values per result).

A scan can be the right plan, and a passing check says nothing about data or parameter combinations absent from the fixture. SQLite plans depend on the SQLite build, parameters, statistics, and schema. The plan warnings are heuristics over `EXPLAIN QUERY PLAN` text; they do not cover every plan change and do not measure latency. Use a consistent Python/SQLite environment in CI, and benchmark representative workloads when runtime matters.

## When to use something else

- Use SQLite's [`.eqp on` / `EXPLAIN QUERY PLAN`](https://sqlite.org/eqp.html) to inspect a single statement directly. The SQLite docs also explain `SCAN`, `SEARCH`, and temporary b-trees, and warn that the output format can change between releases.
- [`sqlite-plan-diff`](https://npmx.dev/package/sqlite-plan-diff) is a Node.js CLI for semantic plan diffs. It compares query variants and has a `whatif` mode that applies hypothetical DDL to a clone. Its documented plan diff includes index and covering-index changes. Use PlanCanary when the goal is to run the same catalog on both sides of a migration and gate on changed results as well as selected plan signals.

## Development

```sh
python -m unittest discover -s tests -v
```
