"""Tests for dataset limitations and provider-outage handling."""
import ast
import asyncio
import importlib.util
import unittest
from pathlib import Path

root = Path(__file__).parents[2] / "src/nexusiq/agents"
spec = importlib.util.spec_from_file_location("question_limits", root / "question_limits.py")
assert spec and spec.loader
limits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(limits)


class QuestionLimitsTest(unittest.TestCase):
    def test_profit_question_matches_screenshot_with_smart_quotes(self):
        self.assertTrue(limits.is_category_profit_question(
            '“What was the profit for each product category in August 2018?”'
        ))
        self.assertTrue(limits.is_category_profit_question("What is the profit margin by each category?"))

    def test_multi_part_and_revenue_questions_are_not_short_circuited(self):
        self.assertFalse(limits.is_category_profit_question("What was the revenue for each product category?"))
        self.assertFalse(limits.is_category_profit_question("What was the profit for each category and revenue in August 2018?"))
        self.assertFalse(limits.is_category_profit_question("What is profit?"))

    def test_missing_data_response_has_no_invented_profit(self):
        graph = ast.parse((root / "investigation_graph.py").read_text())
        builder = next(n for n in graph.body if isinstance(n, ast.FunctionDef) and n.name == "build_investigation_graph")
        node = next(n for n in builder.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "missing_profit_data_node")
        module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), node], type_ignores=[])
        namespace = {}
        exec(compile(ast.fix_missing_locations(module), "graph", "exec"), namespace)
        result = asyncio.run(namespace["missing_profit_data_node"]({}))
        self.assertIn("cannot be calculated", result["report"]["executive_summary"])
        self.assertIn("not profit", result["report"]["executive_summary"])
        self.assertEqual(result["analytics_summary"], {})

    def test_only_transient_provider_errors_are_mapped(self):
        GoogleError = type("GoogleAPIError", (Exception,), {"__module__": "langchain_google_genai.chat_models"})
        provider = GoogleError("503 UNAVAILABLE. high demand")
        wrapper = RuntimeError("wrapped")
        wrapper.__cause__ = provider
        self.assertTrue(limits.is_provider_unavailable(provider))
        self.assertTrue(limits.is_provider_unavailable(wrapper))
        self.assertFalse(limits.is_provider_unavailable(GoogleError("401 invalid credentials")))
        self.assertFalse(limits.is_provider_unavailable(RuntimeError("503 unrelated database error")))


if __name__ == "__main__":
    unittest.main()
