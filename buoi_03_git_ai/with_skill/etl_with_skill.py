"""GlobalMart Vietnam — Skill-Augmented Mini ETL & Payment Reconciliation.

Follows `.agents/skills/` (`python-dev`, `building-ingestion-pipelines`,
`implementing-data-quality-checks`, `writing-idempotent-transformations`)
and `AGENTS.md` standards:
- O(1) `set` / `dict` lookups (< 0.5s on 50,000 orders)
- Deterministic Last-Write-Wins deduplication by `order_timestamp`
- Exact `Decimal` / `int` VND arithmetic (no float rounding drift)
- Explicit Quarantine isolation for dirty records (no silent drops)
- Streaming `JSONL` ingestion with malformed-line isolation & UTC -> UTC+7 normalization
- 3-bucket payment reconciliation: Missing Payment, Double Charge, Amount Mismatch
- Standard `logging` without hardcoded absolute paths
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

VN_TZ = timezone(timedelta(hours=7))
MAX_VALID_ORDER_DT = datetime(2026, 12, 31, 23, 59, 59)
PRICE_CLEAN_RE = re.compile(r"[^\d.]")
NON_DIGIT_RE = re.compile(r"\D+")

logger = logging.getLogger("globalmart.etl")


@dataclass(frozen=True)
class ETLReport:
    """Structured summary of pipeline execution and reconciliation metrics."""

    raw_orders: int
    unique_orders: int
    paid_to_cancelled_transitions: int
    quarantined_orders: int
    quarantine_breakdown: dict[str, int]
    blacklisted_orders: int
    valid_orders: int
    valid_paid_orders: int
    total_net_revenue_vnd: int
    payment_lines_total: int
    malformed_json_lines: int
    utc_z_events_converted: int
    missing_payment_count: int
    double_charge_count: int
    amount_mismatch_count: int
    elapsed_seconds: float


def normalize_phone(raw_phone: str) -> str:
    """Normalize Vietnamese phone number to 10-digit leading-zero format."""
    digits = NON_DIGIT_RE.sub("", raw_phone or "")
    if digits.startswith("84") and len(digits) >= 11:
        digits = "0" + digits[2:]
    return digits


def clean_unit_price(raw_price: str) -> int:
    """Clean dirty currency strings (e.g. '1,250,000', '2490000 VND') into integer VND."""
    s = raw_price.strip()
    if s.isdigit():
        return int(s)
    cleaned = PRICE_CLEAN_RE.sub("", s)
    if not cleaned:
        raise ValueError(f"Empty unit_price: {raw_price!r}")
    return int(Decimal(cleaned).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_order_timestamp(raw_ts: str) -> datetime | None:
    """Parse order timestamp and enforce <= 2026-12-31 23:59:59 business boundary."""
    ts = raw_ts.strip()
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if dt > MAX_VALID_ORDER_DT:
        return None
    return dt


def parse_paid_at_vn(raw_paid_at: str) -> tuple[datetime | None, bool]:
    """Parse ISO-8601 paid_at timestamp and convert to UTC+7 (Asia/Ho_Chi_Minh).

    Returns:
        Tuple of (converted datetime in UTC+7 or None, was_utc_z_format).
    """
    ts = (raw_paid_at or "").strip()
    if not ts:
        return None, False
    is_utc_z = ts.endswith("Z")
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None, is_utc_z
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=VN_TZ)
    else:
        dt = dt.astimezone(VN_TZ)
    return dt, is_utc_z


def load_blacklist(path: Path) -> set[str]:
    """Load blacklisted customer IDs into an O(1) lookup set."""
    with path.open("r", encoding="utf-8") as fp:
        return {line.strip() for line in fp if line.strip()}


def load_customers(path: Path) -> dict[str, dict[str, str]]:
    """Load customer profiles into a dict keyed by customer_id."""
    customers: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8", newline="") as fp:
        for row in csv.DictReader(fp):
            cid = row["customer_id"].strip()
            customers[cid] = {
                "customer_id": cid,
                "full_name": row["full_name"].strip(),
                "phone": normalize_phone(row["phone"]),
                "city": row["city"].strip(),
                "tier": row["tier"].strip().upper(),
            }
    return customers


def load_products(path: Path) -> dict[str, dict[str, str]]:
    """Load product catalog into a dict keyed by product_id."""
    products: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8", newline="") as fp:
        for row in csv.DictReader(fp):
            pid = row["product_id"].strip()
            products[pid] = {
                "product_id": pid,
                "category": row["category"].strip().lower(),
                "product_name": row["product_name"].strip(),
            }
    return products


def deduplicate_orders_lww(path: Path) -> tuple[int, dict[str, dict[str, str]], int]:
    """Deduplicate orders using Last-Write-Wins on order_timestamp.

    Returns:
        Tuple of (raw_row_count, latest_order_by_id, paid_to_cancelled_count).
    """
    raw_count = 0
    latest_by_id: dict[str, dict[str, str]] = {}
    seen_paid: set[str] = set()

    with path.open("r", encoding="utf-8", newline="") as fp:
        for idx, row in enumerate(csv.DictReader(fp)):
            raw_count += 1
            oid = row["order_id"].strip()
            ts = row["order_timestamp"].strip()
            if row["status"].strip().upper() == "PAID":
                seen_paid.add(oid)

            prev = latest_by_id.get(oid)
            if prev is None:
                row["_idx"] = idx  # type: ignore[assignment]
                latest_by_id[oid] = row
            elif (ts, idx) >= (prev["order_timestamp"].strip(), prev["_idx"]):  # type: ignore[operator]
                row["_idx"] = idx  # type: ignore[assignment]
                latest_by_id[oid] = row

    paid_to_cancelled = sum(
        1
        for oid, row in latest_by_id.items()
        if oid in seen_paid and row["status"].strip().upper() == "CANCELLED"
    )
    return raw_count, latest_by_id, paid_to_cancelled


def validate_order(
    row: dict[str, str],
    customers: dict[str, dict[str, str]],
    products: dict[str, dict[str, str]],
    blacklist: set[str],
) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Validate an order against GlobalMart business rules.

    Collects all rule violations for audit transparency instead of silent drops.
    """
    reasons: list[str] = []

    try:
        quantity = int(row["quantity"])
        if quantity <= 0:
            reasons.append("quantity_non_positive")
    except ValueError:
        quantity = 0
        reasons.append("invalid_quantity_format")

    try:
        discount_val = float(row["discount_pct"])
        if discount_val < 0.0 or discount_val > 1.0:
            reasons.append("discount_out_of_range")
    except ValueError:
        reasons.append("invalid_discount_format")

    order_dt = parse_order_timestamp(row["order_timestamp"])
    if order_dt is None:
        reasons.append("invalid_or_future_timestamp")

    cid = row["customer_id"].strip()
    if not cid or cid not in customers:
        reasons.append("missing_or_unknown_customer")
    elif cid in blacklist:
        reasons.append("blacklisted_customer")

    pid = row["product_id"].strip()
    if pid not in products:
        reasons.append("unknown_product")

    try:
        unit_price = clean_unit_price(row["unit_price"])
    except (ValueError, InvalidOperation):
        unit_price = 0
        reasons.append("invalid_unit_price")

    if reasons:
        return False, reasons, None

    # Exact financial calculation using Decimal only on validated rows
    discount_dec = Decimal(row["discount_pct"].strip())
    net_amount = int(
        (Decimal(quantity) * Decimal(unit_price) * (Decimal("1") - discount_dec)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )

    cleaned = {
        "order_id": row["order_id"].strip(),
        "customer_id": cid,
        "product_id": pid,
        "category": products[pid]["category"],
        "quantity": quantity,
        "unit_price": unit_price,
        "discount_pct": discount_dec,
        "net_amount": net_amount,
        "order_timestamp": order_dt,
        "status": row["status"].strip().upper(),
        "channel": row["channel"].strip().upper(),
    }
    return True, [], cleaned


def stream_payment_events(
    path: Path,
) -> tuple[int, dict[str, list[dict[str, Any]]], list[dict[str, Any]], int]:
    """Stream payment_events.jsonl line-by-line with error isolation and UTC+7 conversion."""
    total_lines = 0
    success_by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
    malformed_lines: list[dict[str, Any]] = []
    utc_z_count = 0

    with path.open("r", encoding="utf-8") as fp:
        for line_no, raw_line in enumerate(fp, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            total_lines += 1
            try:
                evt = json.loads(stripped)
            except json.JSONDecodeError as exc:
                malformed_lines.append({"line": line_no, "error": str(exc), "raw": stripped[:120]})
                continue

            paid_at_vn, is_utc_z = parse_paid_at_vn(evt.get("paid_at", ""))
            if is_utc_z:
                utc_z_count += 1

            if str(evt.get("payment_status", "")).upper() == "SUCCESS":
                success_by_order[str(evt["order_id"]).strip()].append(
                    {
                        "event_id": evt.get("event_id"),
                        "paid_amount": int(Decimal(str(evt["paid_amount"]))),
                        "paid_at_vn": paid_at_vn.isoformat() if paid_at_vn else None,
                        "gateway": evt.get("gateway"),
                    }
                )

    return total_lines, success_by_order, malformed_lines, utc_z_count


def reconcile_payments(
    valid_paid_orders: dict[str, dict[str, Any]],
    success_by_order: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Classify payment anomalies into Missing Payment, Double Charge, and Amount Mismatch."""
    missing_payment: list[dict[str, Any]] = []
    double_charge: list[dict[str, Any]] = []
    amount_mismatch: list[dict[str, Any]] = []

    for oid, order in valid_paid_orders.items():
        events = success_by_order.get(oid, [])
        expected = order["net_amount"]
        if not events:
            missing_payment.append(
                {"order_id": oid, "expected_vnd": expected, "reason": "NO_SUCCESS_PAYMENT"}
            )
            continue

        if len(events) >= 2:
            total_paid = sum(e["paid_amount"] for e in events)
            double_charge.append(
                {
                    "order_id": oid,
                    "event_count": len(events),
                    "expected_vnd": expected,
                    "total_paid_vnd": total_paid,
                }
            )
        else:
            paid = events[0]["paid_amount"]
            if paid != expected:
                amount_mismatch.append(
                    {
                        "order_id": oid,
                        "expected_vnd": expected,
                        "actual_paid_vnd": paid,
                        "delta_vnd": paid - expected,
                    }
                )

    return missing_payment, double_charge, amount_mismatch


def run_pipeline(raw_dir: Path) -> ETLReport:
    """Execute the full GlobalMart ETL & Payment Reconciliation pipeline."""
    start = time.perf_counter()

    blacklist = load_blacklist(raw_dir / "blacklist_customers.txt")
    customers = load_customers(raw_dir / "customers.csv")
    products = load_products(raw_dir / "products.csv")
    logger.info(
        "Loaded reference datasets: blacklist=%d, customers=%d, products=%d",
        len(blacklist),
        len(customers),
        len(products),
    )

    raw_orders, dedup_orders, paid_to_cancelled = deduplicate_orders_lww(
        raw_dir / "orders_raw.csv"
    )
    logger.info(
        "Deduplicated orders (LWW): raw=%d -> unique=%d (PAID->CANCELLED=%d)",
        raw_orders,
        len(dedup_orders),
        paid_to_cancelled,
    )

    quarantine_counts: Counter[str] = Counter()
    quarantined_non_bl = 0
    blacklisted_cnt = 0
    valid_orders: dict[str, dict[str, Any]] = {}
    valid_paid_orders: dict[str, dict[str, Any]] = {}
    total_net_revenue = 0

    for oid, row in dedup_orders.items():
        is_valid, reasons, cleaned = validate_order(row, customers, products, blacklist)
        if not is_valid or cleaned is None:
            for r in reasons:
                quarantine_counts[r] += 1
            if "blacklisted_customer" in reasons:
                blacklisted_cnt += 1
            if any(r != "blacklisted_customer" for r in reasons):
                quarantined_non_bl += 1
            continue
        valid_orders[oid] = cleaned
        if cleaned["status"] == "PAID":
            valid_paid_orders[oid] = cleaned
            total_net_revenue += cleaned["net_amount"]
    logger.info(
        "Validation complete: valid=%d, valid_paid=%d, blacklisted=%d, quarantined=%d %s",
        len(valid_orders),
        len(valid_paid_orders),
        blacklisted_cnt,
        quarantined_non_bl,
        dict(quarantine_counts),
    )

    payment_lines, success_by_order, malformed_json, utc_z_count = stream_payment_events(
        raw_dir / "payment_events.jsonl"
    )
    if malformed_json:
        logger.warning(
            "Isolated %d malformed JSON lines in payment_events.jsonl (pipeline unaffected)",
            len(malformed_json),
        )
    logger.info(
        "Streamed %d payment lines; converted %d UTC ('Z') timestamps to UTC+7",
        payment_lines,
        utc_z_count,
    )

    missing_pay, double_chg, mismatch = reconcile_payments(valid_paid_orders, success_by_order)
    elapsed = time.perf_counter() - start

    logger.info(
        "Reconciliation anomalies -> Missing=%d, DoubleCharge=%d, AmountMismatch=%d",
        len(missing_pay),
        len(double_chg),
        len(mismatch),
    )
    logger.info(
        "Total Net Revenue (Valid Non-Blacklisted PAID): %s VND | Elapsed: %.4fs",
        f"{total_net_revenue:,}",
        elapsed,
    )

    return ETLReport(
        raw_orders=raw_orders,
        unique_orders=len(dedup_orders),
        paid_to_cancelled_transitions=paid_to_cancelled,
        quarantined_orders=quarantined_non_bl,
        quarantine_breakdown=dict(quarantine_counts),
        blacklisted_orders=blacklisted_cnt,
        valid_orders=len(valid_orders),
        valid_paid_orders=len(valid_paid_orders),
        total_net_revenue_vnd=total_net_revenue,
        payment_lines_total=payment_lines,
        malformed_json_lines=len(malformed_json),
        utc_z_events_converted=utc_z_count,
        missing_payment_count=len(missing_pay),
        double_charge_count=len(double_chg),
        amount_mismatch_count=len(mismatch),
        elapsed_seconds=elapsed,
    )


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments with relative default raw_data path."""
    parser = argparse.ArgumentParser(description="GlobalMart ETL & Payment Reconciliation")
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path("raw_data"),
        help="Path to directory containing raw input files (default: raw_data)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity level",
    )
    return parser.parse_args()


def main() -> None:
    """CLI entrypoint."""
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
    run_pipeline(args.raw_dir)


if __name__ == "__main__":
    main()
