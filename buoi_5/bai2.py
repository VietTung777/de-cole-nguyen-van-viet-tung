
amounts = [150000, -50000, 300000, 0, 450000, 9999999, 200000]
limit = 500000

total = 0
stop_idx = -1
i = 0

while i < len(amounts):
    amount = amounts[i]

    if amount <= 0:
        i += 1
        continue

    if amount >= limit:
        stop_idx = i
        break

    total += amount
    i += 1

print("WHILE:")
print("Total:", f"{total:,} VND")
print("Stop index:", stop_idx)

total = 0
stop_idx = -1

for i, amount in enumerate(amounts):

    if amount <= 0:
        continue

    if amount >= limit:
        stop_idx = i
        break

    total += amount

print("\nFOR:")
print("Total:", f"{total:,} VND")
print("Stop index:", stop_idx)
