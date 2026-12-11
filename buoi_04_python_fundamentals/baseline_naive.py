"""Buổi 04 — Phiên bản ban đầu (Baseline chưa cải thiện) trên dữ liệu GlobalMart.

Minh họa các lỗi Python nền tảng phổ biến khi chưa áp dụng chuẩn DE:
1. Làm sạch unit_price sơ sài -> rơi các dòng có chuỗi 'VND'.
2. Ép kiểu bool("false") trực tiếp -> đếm sai toàn bộ sản phẩm is_active='false'.
3. Tính toán tiền bằng float -> phát sinh sai số dấu phẩy động IEEE-754.
4. Không chặn quantity <= 0 hoặc discount_pct > 1.0 -> phát sinh doanh thu âm.
"""

import csv


def main():
    # 1. Bẫy bool("false") trên products.csv
    total_products = 0
    active_products = 0
    float_tax_sum = 0.0

    with open("raw_data/products.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            total_products += 1
            # LỖI: bool("false") luôn trả về True vì chuỗi khác rỗng
            if bool(row["is_active"]):
                active_products += 1
            price = float(row["unit_price_vnd"])
            tax = float(row["tax_rate"])
            float_tax_sum += price * (1.0 + tax)

    # 2. Lỗi làm sạch unit_price & tính doanh thu bằng float
    paid_count = 0
    skipped_price = 0
    total_net_float = 0.0
    total_gross_float = 0.0

    # Tra cứu tax_rate nhanh bằng dict
    tax_by_product = {}
    with open("raw_data/products.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tax_by_product[row["product_id"]] = float(row["tax_rate"])

    with open("raw_data/orders_raw.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["status"] != "PAID":
                continue
            try:
                # LỖI: không xử lý hậu tố 'VND' -> ValueError bị bỏ qua
                unit_price = float(row["unit_price"].replace(",", "").strip())
            except ValueError:
                skipped_price += 1
                continue

            qty = int(row["quantity"])
            disc = float(row["discount_pct"])
            # LỖI: không kiểm tra qty <= 0 và disc > 1.0
            net = qty * unit_price * (1.0 - disc)
            tax_rate = tax_by_product.get(row["product_id"], 0.0)
            gross = net * (1.0 + tax_rate)

            paid_count += 1
            total_net_float += net
            total_gross_float += gross

    print("Products:", total_products, "Active(bool):", active_products)
    print("Catalog sum w/ tax (float):", float_tax_sum)
    print("Orders PAID processed:", paid_count, "Skipped price:", skipped_price)
    print("Net revenue (float):", total_net_float)
    print("Gross revenue (float):", total_gross_float)


if __name__ == "__main__":
    main()
