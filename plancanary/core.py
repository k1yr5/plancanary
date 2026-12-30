"""SQLite snapshot, probe and comparison engine."""

from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import dataclass
import math
from pathlib import Path
import sqlite3
from time import monotonic


MAX_ROWS = 10_000
MAX_RESULT_BYTES = 16 * 1024 * 1024
MAX_QUERIES = 200


class CanaryError(Exception):
    """Invalid inputs or a rehearsal that couldn't be completed."""


@dataclass(frozen=True)
class Query:
    name: str
    sql: str
    params: tuple | dict
    order: str


def parse_queries(raw):
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_QUERIES:
        raise CanaryError(f"Expected an array of 1–{MAX_QUERIES} queries")
    queries = []
    names = set()
    for index, entry in enumerate(raw, 1):
        if not isinstance(entry, dict) or entry.keys() - {"name", "sql", "params", "order"}:
            raise CanaryError(f"Query #{index}: expected name, sql, and optional params/order")
        name, sql = entry.get("name"), entry.get("sql")
        if not isinstance(name, str) or not name.strip() or len(name) > 160:
            raise CanaryError(f"Query #{index}: expected a nonblank name up to 160 characters")
        if name in names:
            raise CanaryError(f"Query #{index}: duplicate name {name!r}")
        if not isinstance(sql, str) or not sql.strip() or "\0" in sql:
            raise CanaryError(f"Query #{index}: expected nonempty SQL without NUL characters")
        order = entry.get("order", "unordered")
        if order not in ("ordered", "unordered"):
            raise CanaryError(f"Query #{index}: order must be ordered or unordered")
        params = entry.get("params", [])
        if not isinstance(params, (list, dict)):
            raise CanaryError(f"Query #{index}: params must be an array or an object")
        for value in params.values() if isinstance(params, dict) else params:
            if type(value) not in (str, int, float, bool, type(None)):
                raise CanaryError(f"Query #{index}: parameter values must be JSON scalars")
            if type(value) is int and not -(2**63) <= value < 2**63:
                raise CanaryError(f"Query #{index}: integer parameter is outside SQLite's range")
            if type(value) is float and not math.isfinite(value):
                raise CanaryError(f"Query #{index}: number parameter must be finite")
        names.add(name)
        queries.append(Query(name, sql, tuple(params) if isinstance(params, list) else params, order))
    return queries


def backup(source, destination, seconds=30):
    deadline = monotonic() + seconds

    def progress(*_):
        if monotonic() >= deadline:
            raise CanaryError("SQLite snapshot timed out")

    source.backup(destination, pages=256, progress=progress, sleep=0.05)


def open_snapshot(path, destination):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as source:
        backup(source, destination)


@contextmanager
def budget(db, seconds):
    deadline = monotonic() + seconds
    db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
    try:
        yield
    finally:
        db.set_progress_handler(None, 0)


def migration_authorizer(action, arg1, arg2, database, source):
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA and (arg1 or "").lower() in {
        "temp_store_directory", "data_store_directory", "writable_schema",
    }:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def allow_statement(*_):
    # Python 3.10 requires a callable when resetting the authorizer.
    return sqlite3.SQLITE_OK


def apply_migrations(db, migrations):
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA trusted_schema = OFF")
    db.set_authorizer(migration_authorizer)
    try:
        for name, sql in migrations:
            try:
                with budget(db, 30):
                    db.executescript(sql)
                if db.in_transaction:
                    raise CanaryError("script left a transaction open; add COMMIT or ROLLBACK")
            except (sqlite3.Error, ValueError, CanaryError) as exc:
                raise CanaryError(f"Migration {name!r}: {exc}") from exc
    finally:
        db.set_authorizer(allow_statement)


def read_authorizer(action, arg1, arg2, database, source):
    return sqlite3.SQLITE_OK if action in {
        sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE,
    } or (action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() != "load_extension") else sqlite3.SQLITE_DENY


def plan_tree(records):
    parents = {node: parent for node, parent, _, _ in records}
    result = []
    for node, parent, _, detail in records:
        seen = {node}
        depth = 0
        while parent in parents and parent not in seen:
            seen.add(parent)
            depth += 1
            parent = parents[parent]
        result.append({"depth": depth, "detail": detail})
    return result


def typed(value):
    if isinstance(value, float):
        return (float, value.hex())
    return (type(value), value)


def probe(db, query):
    view = {"plan": [], "rows": None, "error": None}
    db.execute("PRAGMA trusted_schema = OFF")
    db.execute("PRAGMA query_only = ON")
    db.set_authorizer(read_authorizer)
    try:
        with budget(db, 5):
            eqp = db.execute("EXPLAIN QUERY PLAN " + query.sql, query.params).fetchall()
            view["plan"] = plan_tree(eqp)
            cursor = db.execute(query.sql, query.params)
            if cursor.description is None:
                raise CanaryError("query must return rows")
            columns = tuple(column[0] for column in cursor.description)
            rows = []
            size = 0
            for row in cursor:
                size += sum(len(v.encode("utf-8")) if isinstance(v, str) else
                            len(v) if isinstance(v, bytes) else 8 for v in row)
                if len(rows) >= MAX_ROWS or size > MAX_RESULT_BYTES:
                    raise CanaryError("result exceeds 10,000 rows or 16 MiB of values; narrow the probe")
                rows.append(tuple(map(typed, row)))
            view["rows"] = len(rows)
            return view, (columns, rows if query.order == "ordered" else Counter(rows))
    except (sqlite3.Error, sqlite3.Warning, ValueError, OverflowError, CanaryError) as exc:
        view["error"] = str(exc) or type(exc).__name__
        return view, None
    finally:
        db.set_authorizer(allow_statement)


def warning_nodes(plan):
    scans, sorts = Counter(), Counter()
    for node in plan:
        detail = node["detail"]
        if detail.startswith("SCAN ") and " USING " not in detail and not detail.startswith(
            ("SCAN CONSTANT ROW", "SCAN SUBQUERY", "SCAN (subquery-")
        ):
            scans[detail] += 1
        if detail.startswith("USE TEMP B-TREE"):
            sorts[detail] += 1
    return scans, sorts


def compare(query, before, after):
    baseline, old_result = probe(before, query)
    candidate, new_result = probe(after, query)
    findings = []

    def add(code, severity, message):
        findings.append(dict(code=code, severity=severity, message=message))

    for side, view in (("baseline", baseline), ("candidate", candidate)):
        if view["error"] is not None:
            add(f"{side}_query_error", "error", f"The {side} query could not be evaluated.")

    if old_result is not None and new_result is not None:
        if old_result[0] != new_result[0]:
            add("result_columns_changed", "error", "Result column names or order changed.")
        if old_result[1] != new_result[1]:
            add("result_rows_changed", "error",
                f"{query.order.capitalize()} results changed ({baseline['rows']} -> {candidate['rows']} rows).")
        old_scans, old_sorts = warning_nodes(baseline["plan"])
        new_scans, new_sorts = warning_nodes(candidate["plan"])
        for code, diff in (("new_scan", new_scans - old_scans), ("new_temp_btree", new_sorts - old_sorts)):
            for detail, count in sorted(diff.items()):
                add(code, "warning", f"New plan operation ({count}x): {detail}")

    status = "fail" if any(f["severity"] == "error" for f in findings) else "warn" if findings else "pass"
    return dict(name=query.name, status=status, findings=findings, before=baseline, after=candidate)


def rehearse(queries, migrations, *, path=None, seed=None):
    if (path is None) == (seed is None):
        raise ValueError("provide exactly one database path or fixture seed")
    with closing(sqlite3.connect(":memory:")) as before, closing(sqlite3.connect(":memory:")) as after:
        if path is not None:
            open_snapshot(path, before)
        else:
            apply_migrations(before, [("fixture", seed)])
        backup(before, after)
        apply_migrations(after, migrations)
        results = [compare(query, before, after) for query in queries]
    return {
        "schema_version": 1,
        "sqlite_version": sqlite3.sqlite_version,
        "counts": {"queries": len(results), "failed": sum(r["status"] == "fail" for r in results),
                   "warnings": sum(r["status"] == "warn" for r in results)},
        "queries": results,
    }
