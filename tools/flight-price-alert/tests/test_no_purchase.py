from __future__ import annotations

import ast
import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "flight_price_alert"

FORBIDDEN_MODULES = {
    "selenium",
    "playwright",
    "undetected_chromedriver",
    "pyppeteer",
}
FORBIDDEN_FUNCS = {
    "place_order",
    "create_order",
    "submit_payment",
    "bypass_captcha",
    "auto_checkout",
    "auto_buy",
    "fill_checkout",
}


def _iter_python_files() -> list[Path]:
    return sorted(PACKAGE_ROOT.rglob("*.py"))


class NoPurchasePathTests(unittest.TestCase):
    def test_package_does_not_import_browser_automation(self) -> None:
        imported: set[str] = set()
        for path in _iter_python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
        self.assertTrue(FORBIDDEN_MODULES.isdisjoint(imported), imported)

    def test_package_has_no_checkout_or_payment_helpers(self) -> None:
        names: set[str] = set()
        for path in _iter_python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.add(node.name)
        overlap = names & FORBIDDEN_FUNCS
        self.assertFalse(overlap, overlap)


if __name__ == "__main__":
    unittest.main()
