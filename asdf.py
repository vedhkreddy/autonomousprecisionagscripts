import csv, json, statistics

rows = []
with open('hsv_ranked_crops.csv', 'r') as f:
    for row in csv.DictReader(f):
        rows.append({'filename': row['filename'], 'hsv_score': float(row['hsv_score'])})

scores = [r['hsv_score'] for r in rows]
median = statistics.median(scores)

labels = {}
for r in rows:
    labels[r['filename']] = 'high' if r['hsv_score'] > median else 'moderate'

with open('bloom_labels.json', 'w') as f:
    json.dump(labels, f, indent=2)

mod = sum(1 for v in labels.values() if v == 'moderate')
high = sum(1 for v in labels.values() if v == 'high')
print(f"median hsv score: {median:.5f}")
print(f"moderate: {mod}  |  high: {high}")
print(f"written to bloom_labels.json")
