"""PlanCanary command line."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .core import CanaryError, parse_queries, rehearse


VERSION = "0.1.1"
MAX_INPUT_BYTES = 8 * 1024 * 1024
DEMO_SEED = """
CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER, total_cents INTEGER);
WITH RECURSIVE seq(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM seq WHERE n<2000)
INSERT INTO orders SELECT n, n%150, 100+n FROM seq;
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT);
INSERT INTO customers VALUES (42, 'Bluebird Studio');
"""
DEMO_MIGRATION = """
DROP INDEX idx_orders_customer;
UPDATE orders SET total_cents = total_cents + 100 WHERE id = 42;
"""
DEMO_QUERIES = [
    {"name": "Order history", "sql": "SELECT id FROM orders WHERE customer_id = ?", "params": [42]},
    {"name": "Checkout total", "sql": "SELECT total_cents FROM orders WHERE id = ?", "params": [42]},
    {"name": "Customer profile", "sql": "SELECT name FROM customers WHERE id = ?", "params": [42]},
]


def read_input(path):
    with path.open("rb") as stream:
        data = stream.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise CanaryError(f"{path}: file exceeds 8 MiB")
    return data.decode("utf-8-sig")


def safe_text(value):
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def render_text(report):
    counts = report["counts"]
    lines = [f"PlanCanary | SQLite {report['sqlite_version']}",
             f"{counts['queries']} queries | {counts['failed']} failed | {counts['warnings']} warned", ""]
    for query in report["queries"]:
        lines.append(f"[{query['status'].upper()}] {safe_text(query['name'])}")
        for finding in query["findings"]:
            lines.append(f"  {safe_text(finding['message'])}")
        for key in ("before", "after"):
            snapshot = query[key]
            if snapshot["error"] is not None:
                lines.append(f"  {key:6} {safe_text(snapshot['error'])}")
            else:
                lines.append(f"  {key:6} {snapshot['rows']} rows")
                lines.extend(f"         {'  ' * node['depth']}{safe_text(node['detail'])}" for node in snapshot["plan"])
        lines.append("")
    return "\n".join(lines)


def render(report, format):
    if format == "json":
        return json.dumps(report, indent=2) + "\n"
    if format == "html":
        from .report import render_html
        return render_html(report)
    return render_text(report)


def parser():
    p = argparse.ArgumentParser(prog="plancanary", description="Rehearse SQLite migrations against your real queries.")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    commands = p.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="rehearse migrations on an in-memory copy")
    check.add_argument("--db", required=True, type=Path, help="baseline SQLite database (read-only)")
    check.add_argument("--migration", required=True, action="append", type=Path, help="SQL file; repeat in apply order")
    check.add_argument("--queries", required=True, type=Path, help="JSON query catalog")
    check.add_argument("--fail-on", choices=("warning", "error"), default="error", help="CI gate (default: error)")
    demo = commands.add_parser("demo", help="review the built-in synthetic migration")
    for command in (check, demo):
        command.add_argument("--format", choices=("text", "json", "html"), default="text")
        command.add_argument("--output", type=Path, help="write a new UTF-8 file (never overwrite)")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "demo":
            report = rehearse(parse_queries(DEMO_QUERIES), [("demo", DEMO_MIGRATION)], seed=DEMO_SEED)
        else:
            if not args.db.is_file():
                raise CanaryError(f"Database does not exist or is not a file: {args.db}")
            queries = parse_queries(json.loads(read_input(args.queries)))
            scripts = [(path.name, read_input(path)) for path in args.migration]
            report = rehearse(queries, scripts, path=args.db)
        output = render(report, args.format)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(output)
        else:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(errors="backslashreplace")
            sys.stdout.write(output)
        if args.command == "check" and (report["counts"]["failed"] or
                                       (args.fail_on == "warning" and report["counts"]["warnings"])):
            return 1
        return 0
    except (CanaryError, OSError, ValueError, sqlite3.Error) as exc:
        print(f"plancanary: {safe_text(str(exc))}", file=sys.stderr)
        return 2
