order = {
    "order_id": "ORD-01",
    "is_active_raw": "false",
    "status_raw": "paid",
    "price_raw": "1,250,000 VND",
    "qty": 2,
    "disc": 0.15
}


def process_order(order):
    order_id = order["order_id"]

    # 1 kiem tra dang hoat dong 
    active = str(order["is_active_raw"]).strip().lower()

    if active != "true":
        print(f"{order_id}: LOAI - don hang khong hoat dong")
        return

    status = str(order["status_raw"]).strip().lower()

    if status != "paid":
        print(f"{order_id}: LOAI - chua thanh toan")
        return

    #3 kiem tra quantity
    qty = order["qty"]

    if qty <= 0:
        print(f"{order_id}: LOAI - qty phai lon hon 0")
        return

    #4 kiemtra
    disc = order["disc"]

    if not 0 <= disc <= 1:
        print(f"{order_id}: LOAI - disc khong hop le")
        return
    #5 chuyen gia tien

    try:
        price = int(
            order["price_raw"].replace("VND", "").replace(",", "").strip()
        )
    except ValueError:
        print(f"{order_id}: LOAI - gia khong hop le")
        return

    # 6. Tính doanh thu
    revenue = round(qty * price * (1 - disc))

    print(f"{order_id}: HOP LE - {revenue:,} VND")


process_order(order)