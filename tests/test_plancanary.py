import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from plancanary.cli import DEMO_MIGRATION, DEMO_QUERIES, DEMO_SEED
from plancanary.core import CanaryError, parse_queries, rehearse


class EngineTests(unittest.TestCase):
    def check(self, seed, migration, sql="SELECT v FROM t", **options):
        queries = parse_queries([dict(name="case", sql=sql, **options)])
        return rehearse(queries, [("change.sql", migration)], seed=seed)["queries"][0]

    def codes(self, *args, **kwargs):
        return {f["code"] for f in self.check(*args, **kwargs)["findings"]}

    def test_demo_changes_are_independent(self):
        report = rehearse(parse_queries(DEMO_QUERIES), [("demo", DEMO_MIGRATION)], seed=DEMO_SEED)
        self.assertEqual(report["counts"], {"queries": 3, "failed": 1, "warnings": 1})
        self.assertEqual([q["status"] for q in report["queries"]], ["warn", "fail", "pass"])

    def test_reordered_multiset_default_and_ordered(self):
        seed = "CREATE TABLE t(v); INSERT INTO t VALUES (1),(2),(1);"
        reverse = "UPDATE t SET v = CASE rowid WHEN 2 THEN 1 WHEN 3 THEN 2 ELSE 1 END;"
        self.assertEqual(self.codes(seed, reverse, "SELECT v FROM t ORDER BY rowid"), set())
        self.assertIn("result_rows_changed", self.codes(seed, reverse, "SELECT v FROM t ORDER BY rowid", order="ordered"))

    def test_duplicates_and_dynamic_types(self):
        seed = "CREATE TABLE t(v); INSERT INTO t VALUES (1),(1),(2);"
        self.assertIn("result_rows_changed", self.codes(seed, "UPDATE t SET v=2 WHERE rowid=1;"))
        self.assertIn("result_rows_changed", self.codes(seed, "UPDATE t SET v=1.0 WHERE rowid=1;"))

    def test_empty_results_can_have_different_columns(self):
        self.assertIn("result_columns_changed", self.codes("CREATE TABLE t(v);", "ALTER TABLE t ADD x;", "SELECT * FROM t"))

    def test_new_sort_is_detected(self):
        seed = "CREATE TABLE t(v, x); CREATE INDEX t_v ON t(v); INSERT INTO t VALUES (2,1),(1,2);"
        codes = self.codes(seed, "DROP INDEX t_v;", "SELECT v, x FROM t ORDER BY v")
        self.assertEqual(codes, {"new_scan", "new_temp_btree"})

    def test_missing_table_only_fails_candidate(self):
        self.assertEqual(self.codes("CREATE TABLE t(v);", "DROP TABLE t;"), {"candidate_query_error"})

    def test_probe_is_read_only_and_limited_to_one_statement(self):
        for sql in ("DELETE FROM t RETURNING v", "SELECT v FROM t; SELECT v FROM t", "PRAGMA writable_schema"):
            with self.subTest(sql=sql):
                self.assertEqual(self.codes("CREATE TABLE t(v);", "", sql), {"baseline_query_error", "candidate_query_error"})

    def test_migration_cannot_attach_or_export(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp, "output.db")
            for sql in (f"ATTACH DATABASE '{target.as_posix()}' AS other;", f"VACUUM INTO '{target.as_posix()}';"):
                with self.subTest(sql=sql), self.assertRaisesRegex(CanaryError, "Migration"):
                    self.check("CREATE TABLE t(v);", sql)
                self.assertFalse(target.exists())

    def test_migration_cannot_leave_transaction_open(self):
        with self.assertRaisesRegex(CanaryError, "left a transaction open"):
            self.check("CREATE TABLE t(v);", "BEGIN; INSERT INTO t VALUES (1);")

    def test_report_never_contains_result_values_or_bound_params(self):
        case = self.check("CREATE TABLE t(v); INSERT INTO t VALUES ('row-secret');", "UPDATE t SET v='new-secret';",
                          "SELECT v FROM t WHERE :key IS NOT NULL", params={"key": "parameter-secret"})
        self.assertNotIn("secret", json.dumps(case))
        self.assertEqual(case["status"], "fail")

    def test_invalid_queries(self):
        stub = dict(name="test", sql="SELECT ?")
        for data in ([stub, stub], [], [{**stub, "params": [10**30]}], [{**stub, "order": "sort"}]):
            with self.subTest(data=data), self.assertRaises(CanaryError):
                parse_queries(data)

    def test_named_parameters(self):
        self.assertEqual(self.codes("CREATE TABLE t(v); INSERT INTO t VALUES (1);", "", "SELECT v FROM t WHERE v=:v", params={"v": 1}), set())

    def test_live_wal_is_seen_and_original_is_not_modified(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "db #1.sqlite")
            connection = sqlite3.connect(path)
            try:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.executescript("CREATE TABLE t(v); INSERT INTO t VALUES (42);")
                original = path.read_bytes()
                queries = parse_queries([dict(name="count", sql="SELECT v FROM t")])
                result = rehearse(queries, [("demo", "DELETE FROM t;")], path=path)["queries"][0]
                self.assertEqual((result["before"]["rows"], result["after"]["rows"]), (1, 0))
                self.assertEqual(connection.execute("SELECT v FROM t").fetchall(), [(42,)])
                self.assertEqual(path.read_bytes(), original)
            finally:
                connection.close()


class ReportTests(unittest.TestCase):
    def test_strings_cannot_inject_markup(self):
        from plancanary.report import render_html

        payload = '<img src=x onerror="alert(1)">'
        report = rehearse(parse_queries([dict(name=payload, sql="SELECT 1")]), [], seed="")
        report["queries"][0]["after"]["plan"][0]["detail"] = payload
        html = render_html(report)
        self.assertNotIn(payload, html)
        self.assertEqual(html.count("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;"), 2)


class CliTests(unittest.TestCase):
    def run_command(self, *args):
        return subprocess.run([sys.executable, "-m", "plancanary", *map(str, args)], capture_output=True, text=True)

    def test_demo_json(self):
        result = self.run_command("demo", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["schema_version"], 1)

    def test_demo_html_and_exclusive_write(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "report.html")
            args = ("demo", "--format", "html", "--output", path)
            result = self.run_command(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            html = path.read_text(encoding="utf-8")
            self.assertIn("Order history", html)
            self.assertIn("idx_orders_customer", html)
            self.assertEqual(self.run_command(*args).returncode, 2)
            self.assertEqual(path.read_text(encoding="utf-8"), html)

    def test_pipeline_gating_and_migration_order(self):
        with TemporaryDirectory() as tmp:
            db, catalog, first, second = [Path(tmp, name) for name in ("x.db", "queries.json", "1.sql", "2.sql")]
            con = sqlite3.connect(db)
            con.executescript("CREATE TABLE t(v); CREATE INDEX t_v ON t(v); INSERT INTO t VALUES (1);")
            con.close()
            catalog.write_text(json.dumps([dict(name="q", sql="SELECT v FROM t WHERE v=1")]), encoding="utf-8")
            first.write_text("DROP INDEX t_v;", encoding="utf-8")
            second.write_text("CREATE INDEX t_v ON t(v);", encoding="utf-8")
            args = ("check", "--db", db, "--queries", catalog, "--migration", first, "--format", "json")
            self.assertEqual(self.run_command(*args).returncode, 0)
            self.assertEqual(self.run_command(*args, "--fail-on", "warning").returncode, 1)
            self.assertEqual(self.run_command(*args, "--fail-on", "warning", "--migration", second).returncode, 0)
            first.write_text("DELETE FROM t;", encoding="utf-8")
            self.assertEqual(self.run_command(*args).returncode, 1)
            first.write_text("INVALID SQL;", encoding="utf-8")
            self.assertEqual(self.run_command(*args).returncode, 2)
