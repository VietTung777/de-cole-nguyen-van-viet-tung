import csv
import json
import time


def main():
    start = time.perf_counter()

    # Load blacklist as list (typical naive baseline)
    with open("raw_data/blacklist_customers.txt", "r", encoding="utf-8") as f:
        blacklist = [line.strip() for line in f if line.strip()]

    # Load customers and products
    customers = []
    with open("raw_data/customers.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            customers.append(row)

    products = []
    with open("raw_data/products.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            products.append(row)

    # Read orders, filter blacklist, naive first-seen deduplication
    dedup_orders = {}
    raw_count = 0
    with open("raw_data/orders_raw.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            raw_count += 1
            if row["customer_id"] in blacklist:
                continue
            oid = row["order_id"]
            if oid not in dedup_orders:
                dedup_orders[oid] = row

    # Calculate net revenue for PAID orders (naive float & minimal cleaning)
    total_revenue = 0.0
    paid_orders = {}
    skipped_price = 0
    for oid, row in dedup_orders.items():
        if row["status"] == "PAID":
            try:
                price = float(row["unit_price"].replace(",", ""))
            except ValueError:
                skipped_price += 1
                continue
            qty = int(row["quantity"])
            disc = float(row["discount_pct"])
            net = qty * price * (1 - disc)
            total_revenue += net
            paid_orders[oid] = net

    # Read payment events and reconcile naively
    payments = {}
    json_errors = 0
    with open("raw_data/payment_events.jsonl", "r", encoding="utf-8") as f:
        for line in f:
            try:
                evt = json.loads(line)
                payments[evt["order_id"]] = float(evt["paid_amount"])
            except Exception:
                json_errors += 1

    anomalies = []
    for oid, net in paid_orders.items():
        if oid not in payments:
            anomalies.append((oid, "NO_PAYMENT"))
        elif payments[oid] != net:
            anomalies.append((oid, "MISMATCH"))

    elapsed = time.perf_counter() - start
    print(f"Raw orders: {raw_count}")
    print(f"Deduplicated non-blacklist orders: {len(dedup_orders)}")
    print(f"Paid orders processed: {len(paid_orders)} (skipped dirty price: {skipped_price})")
    print(f"Total net revenue: {total_revenue:,.2f} VND")
    print(f"JSON errors skipped: {json_errors}")
    print(f"Payment anomalies: {len(anomalies)}")
    print(f"Execution time: {elapsed:.4f}s")


if __name__ == "__main__":
    main()
