"""Unit tests cho Buổi 04 — Python 1: Nền tảng."""

import unittest
from decimal import Decimal
from pathlib import Path

from improved_fundamentals import (
    analyze_fundamentals,
    clean_unit_price,
    format_report,
    parse_bool_flag,
)


class TestPythonFundamentals(unittest.TestCase):
    """Kiểm thử các hàm xử lý nền tảng và dữ liệu thật raw_data/."""

    def test_parse_bool_flag_avoids_bool_false_trap(self) -> None:
        self.assertTrue(bool("false"))  # Bẫy mặc định của Python
        self.assertFalse(parse_bool_flag("false"))
        self.assertFalse(parse_bool_flag(" FALSE "))
        self.assertTrue(parse_bool_flag("true"))
        self.assertTrue(parse_bool_flag(" True "))
        with self.assertRaises(ValueError):
            parse_bool_flag("yes")

    def test_clean_unit_price_formats(self) -> None:
        self.assertEqual(clean_unit_price("49000"), (49000, "plain_digits"))
        self.assertEqual(clean_unit_price("199,000"), (199000, "comma_formatted"))
        self.assertEqual(clean_unit_price("2490000 VND"), (2490000, "vnd_suffix"))
        self.assertEqual(clean_unit_price(" 790000 "), (790000, "whitespace_padded"))
        with self.assertRaises(ValueError):
            clean_unit_price("   ")

    def test_decimal_avoids_float_drift(self) -> None:
        price_f, tax_f = 790000.0, 0.1
        price_d, tax_d = Decimal("790000"), Decimal("0.1")
        gross_f = price_f * (1.0 + tax_f)
        gross_d = price_d * (Decimal("1") + tax_d)
        self.assertNotEqual(Decimal.from_float(gross_f), gross_d)
        self.assertEqual(gross_d, Decimal("869000.0"))

    def test_raw_data_analysis_and_fstring_report(self) -> None:
        raw_dir = Path("raw_data")
        if not raw_dir.exists():
            self.skipTest("raw_data/ not present")
        summary = analyze_fundamentals(raw_dir)
        self.assertEqual(summary.total_products, 2000)
        self.assertEqual(summary.active_products_true, 1950)
        self.assertEqual(summary.inactive_products_false, 50)
        self.assertEqual(summary.naive_bool_active_count, 2000)
        self.assertEqual(summary.total_orders_raw, 50000)
        self.assertGreater(summary.catalog_tax_float_drift_count, 0)
        self.assertGreater(summary.order_tax_float_drift_count, 0)
        report = format_report(summary)
        self.assertIn("GLOBALMART", report)
        self.assertIn("1,950", report)


if __name__ == "__main__":
    unittest.main()
