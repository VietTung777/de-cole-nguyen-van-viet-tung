
raw_scores = [85, -10, 92, 105, 70, 92, -5, 88]

clean_scores = []
seen = set()


for score in raw_scores:

    if score < 0 or score > 100:
        continue

    if score in seen:
        continue

    clean_scores.append(score)
    seen.add(score)


top3 = sorted(clean_scores, reverse=True)[:3]


print("Diem goc:", raw_scores)
print("Diem sach:", clean_scores)
print("Top 3:", top3)
