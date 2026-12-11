"""Buổi 04 — Python 1: Nền tảng (Phiên bản cải thiện chuẩn Data Engineering).

Xử lý trọn vẹn 4 trọng tâm của Buổi 04 trên bộ dữ liệu GlobalMart (`raw_data/`):
1. Làm sạch giá trị `unit_price` (chuỗi có dấu phẩy, chữ 'VND', khoảng trắng) -> `int`.
2. Khắc phục bẫy ép kiểu `bool("false")` với cột `is_active` trong `products.csv`.
3. Tính toán doanh thu & thuế bằng `Decimal` / `int`, đối chiếu định lượng với `float`.
4. Định dạng báo cáo tổng hợp bằng `f-string` rõ ràng, sử dụng `logging` & `argparse`.
"""

from __future__ import annotations

import argparse
import csv
import logging
import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

PRICE_CLEAN_RE = re.compile(r"[^\d.]")
logger = logging.getLogger("globalmart.buoi04")


@dataclass(frozen=True)
class FundamentalsSummary:
    """Kết quả kiểm định và tính toán nền tảng Python trên raw_data/."""

    total_products: int
    active_products_true: int
    inactive_products_false: int
    naive_bool_active_count: int
    catalog_tax_float_drift_count: int
    catalog_sum_float: float
    catalog_sum_decimal: Decimal
    total_orders_raw: int
    dirty_price_format_counts: dict[str, int]
    paid_orders_valid: int
    paid_orders_invalid: int
    invalid_paid_breakdown: dict[str, int]
    net_revenue_decimal_vnd: int
    net_revenue_float_vnd: float
    gross_revenue_decimal_vnd: Decimal
    gross_revenue_float_vnd: float
    order_tax_float_drift_count: int


def parse_bool_flag(raw_value: str) -> bool:
    """Parse boolean string ('true'/'false') safely without falling into bool('false') == True.

    Args:
        raw_value: Raw string value from CSV (e.g., 'true', 'false').

    Returns:
        Parsed boolean value.

    Raises:
        ValueError: If raw_value is not a recognized boolean token.
    """
    normalized = (raw_value or "").strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise ValueError(f"Invalid boolean flag: {raw_value!r}")


def clean_unit_price(raw_price: str) -> tuple[int, str]:
    """Clean raw unit_price string into integer VND and classify its raw format.

    Args:
        raw_price: Raw price string (e.g., '49000', '199,000', '2490000 VND', ' 790000 ').

    Returns:
        Tuple of (cleaned_price_vnd, raw_format_category).

    Raises:
        ValueError: If the cleaned value is empty or negative.
    """
    raw = raw_price or ""
    stripped = raw.strip()

    if raw.isdigit():
        fmt = "plain_digits"
    elif "VND" in raw.upper():
        fmt = "vnd_suffix"
    elif "," in raw:
        fmt = "comma_formatted"
    elif raw != stripped:
        fmt = "whitespace_padded"
    else:
        fmt = "other"

    cleaned = PRICE_CLEAN_RE.sub("", stripped)
    if not cleaned:
        raise ValueError(f"Empty unit_price value: {raw_price!r}")

    try:
        value = int(Decimal(cleaned).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid unit_price value: {raw_price!r}") from exc

    if value < 0:
        raise ValueError(f"Negative unit_price value: {raw_price!r}")
    return value, fmt


def analyze_products(
    products_path: Path,
) -> tuple[dict[str, Decimal], dict[str, float], int, int, int, int, int, float, Decimal]:
    """Analyze products.csv for is_active boolean parsing and float vs Decimal tax drift."""
    tax_dec_by_id: dict[str, Decimal] = {}
    tax_flt_by_id: dict[str, float] = {}
    total = 0
    active_true = 0
    inactive_false = 0
    naive_bool_active = 0
    drift_count = 0
    sum_float = 0.0
    sum_decimal = Decimal("0")

    with products_path.open("r", encoding="utf-8", newline="") as fp:
        for row in csv.DictReader(fp):
            total += 1
            pid = row["product_id"].strip()
            raw_active = row["is_active"]

            if bool(raw_active):
                naive_bool_active += 1

            if parse_bool_flag(raw_active):
                active_true += 1
            else:
                inactive_false += 1

            unit_price_dec = Decimal(row["unit_price_vnd"].strip())
            tax_dec = Decimal(row["tax_rate"].strip())
            unit_price_flt = float(row["unit_price_vnd"].strip())
            tax_flt = float(row["tax_rate"].strip())

            tax_dec_by_id[pid] = tax_dec
            tax_flt_by_id[pid] = tax_flt

            with_tax_dec = unit_price_dec * (Decimal("1") + tax_dec)
            with_tax_flt = unit_price_flt * (1.0 + tax_flt)
            if Decimal.from_float(with_tax_flt) != with_tax_dec:
                drift_count += 1

            sum_decimal += with_tax_dec
            sum_float += with_tax_flt

    return (
        tax_dec_by_id,
        tax_flt_by_id,
        total,
        active_true,
        inactive_false,
        naive_bool_active,
        drift_count,
        sum_float,
        sum_decimal,
    )


def analyze_fundamentals(raw_dir: Path) -> FundamentalsSummary:
    """Run Buổi 04 Python fundamentals validation and float-vs-Decimal comparison."""
    products_path = raw_dir / "products.csv"
    orders_path = raw_dir / "orders_raw.csv"

    (
        tax_dec_by_id,
        tax_flt_by_id,
        total_products,
        active_true,
        inactive_false,
        naive_bool_active,
        catalog_drift,
        catalog_sum_float,
        catalog_sum_decimal,
    ) = analyze_products(products_path)

    total_orders_raw = 0
    price_fmt_counts: Counter[str] = Counter()
    invalid_paid_breakdown: Counter[str] = Counter()
    paid_valid = 0
    paid_invalid = 0
    net_dec_total = 0
    net_flt_total = 0.0
    gross_dec_total = Decimal("0")
    gross_flt_total = 0.0
    order_tax_drift = 0

    with orders_path.open("r", encoding="utf-8", newline="") as fp:
        for row in csv.DictReader(fp):
            total_orders_raw += 1
            unit_price, fmt = clean_unit_price(row["unit_price"])
            price_fmt_counts[fmt] += 1

            if row["status"].strip().upper() != "PAID":
                continue

            qty = int(row["quantity"].strip())
            disc_str = row["discount_pct"].strip()
            disc_dec = Decimal(disc_str)
            disc_flt = float(disc_str)

            row_errors: list[str] = []
            if qty <= 0:
                row_errors.append("quantity_non_positive")
            if disc_dec < Decimal("0") or disc_dec > Decimal("1"):
                row_errors.append("discount_out_of_range")

            if row_errors:
                paid_invalid += 1
                for err in row_errors:
                    invalid_paid_breakdown[err] += 1
                continue

            paid_valid += 1
            net_dec = (
                Decimal(qty) * Decimal(unit_price) * (Decimal("1") - disc_dec)
            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            net_flt = float(qty) * float(unit_price) * (1.0 - disc_flt)

            pid = row["product_id"].strip()
            tax_dec = tax_dec_by_id.get(pid, Decimal("0"))
            tax_flt = tax_flt_by_id.get(pid, 0.0)

            gross_dec = net_dec * (Decimal("1") + tax_dec)
            gross_flt = net_flt * (1.0 + tax_flt)

            if Decimal.from_float(gross_flt) != gross_dec:
                order_tax_drift += 1

            net_dec_total += int(net_dec)
            net_flt_total += net_flt
            gross_dec_total += gross_dec
            gross_flt_total += gross_flt

    return FundamentalsSummary(
        total_products=total_products,
        active_products_true=active_true,
        inactive_products_false=inactive_false,
        naive_bool_active_count=naive_bool_active,
        catalog_tax_float_drift_count=catalog_drift,
        catalog_sum_float=catalog_sum_float,
        catalog_sum_decimal=catalog_sum_decimal,
        total_orders_raw=total_orders_raw,
        dirty_price_format_counts=dict(price_fmt_counts),
        paid_orders_valid=paid_valid,
        paid_orders_invalid=paid_invalid,
        invalid_paid_breakdown=dict(invalid_paid_breakdown),
        net_revenue_decimal_vnd=net_dec_total,
        net_revenue_float_vnd=net_flt_total,
        gross_revenue_decimal_vnd=gross_dec_total,
        gross_revenue_float_vnd=gross_flt_total,
        order_tax_float_drift_count=order_tax_drift,
    )


def format_report(summary: FundamentalsSummary) -> str:
    """Format a clean multi-section report using Python f-strings."""
    active_ratio = summary.active_products_true / summary.total_products
    dirty_prices_total = (
        summary.total_orders_raw - summary.dirty_price_format_counts.get("plain_digits", 0)
    )
    gross_delta = float(summary.gross_revenue_decimal_vnd) - summary.gross_revenue_float_vnd

    lines = [
        "=" * 74,
        f"{'GLOBALMART — BÁO CÁO BUỔI 04: PYTHON NỀN TẢNG':^74}",
        "=" * 74,
        f"{'1. KIỂM TRA ÉP KIỂU bool(\"false\") TRÊN products.csv':<74}",
        f"  - Tổng sản phẩm             : {summary.total_products:>10,}",
        f"  - Chuẩn parse_bool_flag()   : {summary.active_products_true:>10,} active ({active_ratio:.2%})"
        f" | {summary.inactive_products_false:,} inactive",
        f"  - Bẫy bool(raw_active)      : {summary.naive_bool_active_count:>10,} active (SAI lệch {summary.inactive_products_false} sản phẩm)",
        "-" * 74,
        f"{'2. LÀM SẠCH ĐỊNH DẠNG unit_price TRÊN orders_raw.csv':<74}",
        f"  - Tổng dòng đơn hàng thô    : {summary.total_orders_raw:>10,}",
        f"  - Số dòng giá bẩn đã sửa    : {dirty_prices_total:>10,}",
    ]
    for fmt_name, cnt in sorted(summary.dirty_price_format_counts.items()):
        lines.append(f"    + {fmt_name:<24}: {cnt:>10,}")

    lines.extend(
        [
            "-" * 74,
            f"{'3. KIỂM ĐỊNH GIÁ TRỊ NỀN TẢNG & SO SÁNH float vs Decimal/int':<74}",
            f"  - Đơn PAID hợp lệ           : {summary.paid_orders_valid:>10,}",
            f"  - Đơn PAID lỗi bị chặn      : {summary.paid_orders_invalid:>10,} {summary.invalid_paid_breakdown}",
            f"  - Doanh thu thuần (Decimal) : {summary.net_revenue_decimal_vnd:>20,} VND",
            f"  - Doanh thu thuần (float)   : {summary.net_revenue_float_vnd:>20,.2f} VND",
            f"  - Sản phẩm dính float drift : {summary.catalog_tax_float_drift_count:>10,} / {summary.total_products:,} (khi nhân 1 + tax_rate)",
            f"  - Đơn hàng dính float drift : {summary.order_tax_float_drift_count:>10,} / {summary.paid_orders_valid:,} (khi tính gross sau thuế)",
            f"  - Doanh thu sau thuế Decimal: {summary.gross_revenue_decimal_vnd:>20,.2f} VND",
            f"  - Doanh thu sau thuế float  : {summary.gross_revenue_float_vnd:>20,.2f} VND (delta={gross_delta:+.8f})",
            "=" * 74,
        ]
    )
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="GlobalMart Buổi 04 — Python Fundamentals")
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path("raw_data"),
        help="Thư mục chứa dữ liệu thô (mặc định: raw_data)",
    )
    return parser.parse_args()


def main() -> None:
    """CLI entrypoint."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
    args = parse_args()
    summary = analyze_fundamentals(args.raw_dir)
    report = format_report(summary)
    logger.info("Completed Buoi 04 Python fundamentals analysis on %s", args.raw_dir)
    print(report)


if __name__ == "__main__":
    main()
