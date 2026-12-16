
unit_price = {
    "A01": 120000,
    "A02": 350000,
    "A03": 80000
}

sold_skus = ["A01", "A02", "A01", "A99", "A03", "A01", "A99"]

counts = {}
total_rev = 0
unknown = set()


for sku in sold_skus:

    if sku not in unit_price:
        unknown.add(sku)
        continue


    counts[sku] = counts.get(sku, 0) + 1

    total_rev += unit_price[sku]


print("So luot ban:", counts)
print("Tong doanh thu:", f"{total_rev:,} VND")
print("Ma khong ton tai:", unknown)
