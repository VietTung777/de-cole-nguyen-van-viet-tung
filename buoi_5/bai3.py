
inventory = [
    ["SP01", "Chuot", 15, 250000],
    ["SP02", "Ban phim", 0, 600000],
    ["SP03", "Man hinh", 4, 3500000],
    ["SP04", "Tai nghe", 20, 400000]
]

out_of_stock = []
total_value = 0

max_name = ""
max_value = -1

for row in inventory:
    code, name, stock, price = row


    if stock == 0:
        out_of_stock.append(code)


    value = stock * price
    total_value += value

    if value > max_value:
        max_value = value
        max_name = name


print("San pham het hang:", out_of_stock)
print("Tong gia tri ton kho:", f"{total_value:,} VND")
print("San pham ton kho lon nhat:", max_name, f"({max_value:,} VND)")
