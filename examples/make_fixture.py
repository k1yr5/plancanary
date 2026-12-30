"""Generate a synthetic SQLite fixture and two sample migrations."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3


SEED = """
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    total_cents INTEGER NOT NULL
);
WITH RECURSIVE seq(n) AS (
    VALUES (1)
    UNION ALL SELECT n + 1 FROM seq WHERE n < 2000
)
INSERT INTO orders SELECT n, n % 150, 100 + n FROM seq;
CREATE INDEX idx_orders_customer_total ON orders(customer_id, total_cents);

CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
INSERT INTO customers VALUES (7, 'Kestrel Studio'), (42, 'Bluebird Studio');
"""

QUERIES = [
    {
        "name": "Order history by total",
        "sql": "SELECT id, total_cents FROM orders WHERE customer_id = ? ORDER BY total_cents, id",
        "params": [7],
        "order": "ordered",
    },
    {
        "name": "Checkout total",
        "sql": "SELECT total_cents FROM orders WHERE id = :order_id",
        "params": {"order_id": 42},
    },
    {
        "name": "Customer profile",
        "sql": "SELECT name FROM customers WHERE id = :customer_id",
        "params": {"customer_id": 42},
    },
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent / "generated",
                        help="new directory for the example files (default: examples/generated)")
    output = parser.parse_args().output_dir
    try:
        output.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"output directory already exists: {output}")

    with closing(sqlite3.connect(output / "shop.db")) as db:
        db.executescript(SEED)

    (output / "01-drop-index.sql").write_text(
        "DROP INDEX idx_orders_customer_total;\n", encoding="utf-8",
    )
    (output / "02-change-total.sql").write_text(
        "UPDATE orders SET total_cents = total_cents + 100 WHERE id = 42;\n", encoding="utf-8",
    )
    (output / "queries.json").write_text(json.dumps(QUERIES, indent=2) + "\n", encoding="utf-8")
    print(f"Created fixture, migrations and query catalog in {output}")


if __name__ == "__main__":
    main()
