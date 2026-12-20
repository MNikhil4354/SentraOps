"""Regression checks for order-level delivery and review aggregation."""
import ast
import re
import sqlite3
import unittest
from pathlib import Path


class StateDeliveryAggregationTest(unittest.TestCase):
    def test_multiple_reviews_do_not_duplicate_orders_or_bias_late_rate(self):
        source = (Path(__file__).parents[3] / "mcp_servers/olist_intel/server.py").read_text()
        tree = ast.parse(source)
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "get_delivery_performance_by_state")
        assignment = next(n for n in function.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "sql" for t in n.targets))
        sql = ast.literal_eval(assignment.value)
        # SQLite does not implement PostgreSQL EXTRACT or casts; these duration
        # columns are unrelated to the count, late rate and review assertions.
        sql = re.sub(r"ROUND\(\s*AVG\(\s*EXTRACT\(EPOCH FROM \(o\.order_delivered_carrier_date - o\.order_approved_at\)\).*?AS avg_seller_handoff_days,", "NULL AS avg_seller_handoff_days,", sql, flags=re.S)
        sql = re.sub(r"ROUND\(\s*AVG\(\s*EXTRACT\(\s*EPOCH FROM \(.*?AS avg_carrier_transit_days,", "NULL AS avg_carrier_transit_days,", sql, flags=re.S)
        sql = sql.replace("%s", "?")
        db = sqlite3.connect(":memory:")
        db.executescript("""
          CREATE TABLE customers(customer_id TEXT, customer_state TEXT);
          CREATE TABLE orders(order_id TEXT, customer_id TEXT, order_status TEXT,
            order_delivered_customer_date TEXT, order_estimated_delivery_date TEXT,
            order_delivered_carrier_date TEXT, order_approved_at TEXT);
          CREATE TABLE order_reviews(order_id TEXT, review_score INT);
          INSERT INTO customers VALUES ('a','SP'),('b','SP'),('c','SP');
          INSERT INTO orders VALUES
            ('1','a','delivered','2018-01-03','2018-01-02',NULL,NULL),
            ('2','b','delivered','2018-01-01','2018-01-02',NULL,NULL),
            ('3','c','delivered','2018-01-01',NULL,NULL,NULL);
          INSERT INTO order_reviews VALUES ('1',1),('1',3),('2',4);
        """)
        state, count, late_pct, _, _, score = db.execute(sql, (1,)).fetchone()
        self.assertEqual((state, count, late_pct, score), ("SP", 3, 50.0, 3.0))


if __name__ == "__main__":
    unittest.main()
