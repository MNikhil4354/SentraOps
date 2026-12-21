"""Regression tests for city-level delivery question matching and SQL semantics."""
import ast
import re
import sqlite3
import unittest
from datetime import date
from pathlib import Path

source = (Path(__file__).parents[2] / "src/nexusiq/agents/investigation_graph.py").read_text()
tree = ast.parse(source)
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {
    "is_fewest_deliveries_by_city", "fewest_city_deliveries_sql"
}]
namespace = {"re": re, "date": date}
exec(compile(ast.Module(body=functions, type_ignores=[]), "investigation_graph.py", "exec"), namespace)


class CityDeliveryTest(unittest.TestCase):
    def test_match_does_not_ignore_filters_or_other_measures(self):
        match = namespace["is_fewest_deliveries_by_city"]
        self.assertTrue(match("which city has least deliveries"))
        self.assertTrue(match("Which cities have the fewest delivered orders?"))
        self.assertFalse(match("which city has least deliveries in 2018"))
        self.assertFalse(match("which city has least late deliveries"))
        self.assertFalse(match("which city has most deliveries"))

    def test_sql_preserves_ties_and_excludes_undelivered_and_future_orders(self):
        sql = namespace["fewest_city_deliveries_sql"]("2018-08-31")
        # SQLite is used to check the aggregation; replace PostgreSQL's date expression.
        sql = sql.replace("DATE '2018-08-31' + INTERVAL '1 day'", "'2018-09-01'")
        db = sqlite3.connect(":memory:")
        db.executescript("""
            CREATE TABLE customers(customer_id TEXT, customer_city TEXT, customer_state TEXT);
            CREATE TABLE orders(order_id TEXT, customer_id TEXT, order_status TEXT, order_delivered_customer_date TEXT);
            INSERT INTO customers VALUES ('a','alpha','AA'),('b','beta','BB'),('c','ALPHA','AA');
            INSERT INTO orders VALUES ('1','a','delivered','2018-08-01'),
              ('2','b','delivered','2018-08-02'),('3','c','delivered','2018-09-01'),
              ('4','a','shipped',NULL);
        """)
        rows = db.execute(sql).fetchall()
        self.assertEqual(rows, [("alpha", "AA", 1, 2), ("beta", "BB", 1, 2)])


if __name__ == "__main__":
    unittest.main()
