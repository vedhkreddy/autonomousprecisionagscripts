"""
Step 3: HSV-based bloom density scoring + human review UI.
Computes bloom density per crop, splits at median, then lets you
review and reclassify in a side-by-side web UI.

Run: python review_blooms.py
Opens at http://localhost:5000
"""

from flask import Flask, render_template_string, request, jsonify, send_from_directory
import cv2
import numpy as np
import os
import json

# === EDIT THESE ===
CROPS_DIR = '/Users/vedh/Projects/farmscripts/data/crops'
OUTPUT_FILE = '/Users/vedh/Projects/farmscripts/data/crops/bloom_labels_reviewed.json'
# ==================

app = Flask(__name__)


def compute_bloom_score(img_path):
    """Compute bloom density as % of white/bright pixels in HSV space."""
    img = cv2.imread(img_path)
    if img is None:
        return 0.0
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    # White/bright bloom pixels: high value, low saturation
    bloom_mask = (v > 180) & (s < 80)
    return float(np.sum(bloom_mask)) / bloom_mask.size * 100


# Scan crops and compute scores
print("Computing bloom density scores...")
crops = sorted([f for f in os.listdir(CROPS_DIR) if f.lower().endswith(('.jpg', '.png'))])
scores = {}
for i, name in enumerate(crops):
    scores[name] = compute_bloom_score(os.path.join(CROPS_DIR, name))
    if (i + 1) % 100 == 0:
        print(f"  Scored {i + 1}/{len(crops)}")
print(f"Scored {len(crops)} crops")

# Split at median
median_score = float(np.median(list(scores.values())))
print(f"Median bloom score: {median_score:.2f}%")

labels = {}
for name, score in scores.items():
    labels[name] = "high" if score >= median_score else "moderate"

high_count = sum(1 for v in labels.values() if v == "high")
print(f"Initial split: {high_count} high, {len(labels) - high_count} moderate")

# Load existing reviewed labels if resuming
if os.path.exists(OUTPUT_FILE):
    with open(OUTPUT_FILE, 'r') as f:
        saved = json.load(f)
    for name in labels:
        if name in saved:
            labels[name] = saved[name]
    print(f"Loaded {len(saved)} previously reviewed labels")


HTML = """
<!DOCTYPE html>
<html>
<head>
<title>Bloom Density Review</title>
<style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
        font-family: -apple-system, sans-serif;
        background: #1a1a1a;
        color: white;
    }
    .header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 16px 24px;
        background: #222;
        border-bottom: 1px solid #333;
        position: sticky;
        top: 0;
        z-index: 100;
    }
    .header h1 { font-size: 20px; }
    .stats { color: #aaa; font-size: 14px; }
    .save-btn {
        padding: 10px 28px;
        font-size: 16px;
        background: #4CAF50;
        color: white;
        border: none;
        border-radius: 6px;
        cursor: pointer;
        font-weight: bold;
    }
    .save-btn:hover { background: #45a049; }
    .save-btn.saved { background: #666; }
    .columns {
        display: flex;
        height: calc(100vh - 65px);
    }
    .column {
        flex: 1;
        overflow-y: auto;
        padding: 16px;
    }
    .column:first-child { border-right: 2px solid #333; }
    .col-header {
        text-align: center;
        padding: 10px;
        margin-bottom: 12px;
        border-radius: 6px;
        font-size: 16px;
        font-weight: bold;
        position: sticky;
        top: 0;
        z-index: 10;
    }
    .col-high { background: #27ae60; }
    .col-moderate { background: #f39c12; }
    .grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
        gap: 8px;
    }
    .crop {
        position: relative;
        cursor: pointer;
        border-radius: 6px;
        overflow: hidden;
        border: 3px solid transparent;
        transition: border-color 0.2s, transform 0.1s;
    }
    .crop:hover {
        border-color: #fff;
        transform: scale(1.05);
        z-index: 5;
    }
    .crop img {
        width: 100%;
        aspect-ratio: 1;
        object-fit: cover;
        display: block;
    }
    .crop .score {
        position: absolute;
        bottom: 0;
        left: 0;
        right: 0;
        background: rgba(0,0,0,0.7);
        font-size: 10px;
        padding: 2px 4px;
        text-align: center;
        color: #ccc;
    }
    .toast {
        position: fixed;
        bottom: 24px;
        right: 24px;
        background: #4CAF50;
        color: white;
        padding: 12px 24px;
        border-radius: 6px;
        font-size: 14px;
        opacity: 0;
        transition: opacity 0.3s;
        z-index: 200;
    }
    .toast.show { opacity: 1; }
</style>
</head>
<body>
    <div class="header">
        <h1>Bloom Density Review</h1>
        <div class="stats">
            <span id="high-count">0</span> high &nbsp;|&nbsp;
            <span id="mod-count">0</span> moderate &nbsp;|&nbsp;
            <span id="total">0</span> total
        </div>
        <button class="save-btn" onclick="save()">Save Labels (S)</button>
    </div>
    <div class="columns">
        <div class="column">
            <div class="col-header col-high">High Bloom Density</div>
            <div class="grid" id="high-grid"></div>
        </div>
        <div class="column">
            <div class="col-header col-moderate">Moderate Bloom Density</div>
            <div class="grid" id="mod-grid"></div>
        </div>
    </div>
    <div class="toast" id="toast"></div>

<script>
let data = {};

async function init() {
    const res = await fetch('/api/data');
    data = await res.json();
    render();
}

function render() {
    const highGrid = document.getElementById('high-grid');
    const modGrid = document.getElementById('mod-grid');
    highGrid.innerHTML = '';
    modGrid.innerHTML = '';

    let hc = 0, mc = 0;
    const sorted = Object.entries(data).sort((a, b) => b[1].score - a[1].score);

    for (const [name, info] of sorted) {
        const div = document.createElement('div');
        div.className = 'crop';
        div.innerHTML = `<img src="/crops/${name}" loading="lazy" />
            <div class="score">${info.score.toFixed(1)}%</div>`;
        div.onclick = () => toggle(name);
        if (info.label === 'high') {
            highGrid.appendChild(div);
            hc++;
        } else {
            modGrid.appendChild(div);
            mc++;
        }
    }
    document.getElementById('high-count').textContent = hc;
    document.getElementById('mod-count').textContent = mc;
    document.getElementById('total').textContent = hc + mc;
}

function toggle(name) {
    data[name].label = data[name].label === 'high' ? 'moderate' : 'high';
    render();
}

async function save() {
    const labels = {};
    for (const [name, info] of Object.entries(data)) {
        labels[name] = info.label;
    }
    const res = await fetch('/api/save', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(labels)
    });
    const result = await res.json();
    showToast(`Saved ${result.count} labels`);
}

function showToast(msg) {
    const t = document.getElementById('toast');
    t.textContent = msg;
    t.classList.add('show');
    setTimeout(() => t.classList.remove('show'), 2000);
}

document.addEventListener('keydown', (e) => {
    if (e.key === 's' || e.key === 'S') save();
});

init();
</script>
</body>
</html>
"""


@app.route('/')
def index():
    return render_template_string(HTML)


@app.route('/crops/<path:filename>')
def serve_crop(filename):
    return send_from_directory(CROPS_DIR, filename)


@app.route('/api/data')
def get_data():
    return jsonify({name: {"label": labels[name], "score": scores[name]} for name in crops if name in labels})


@app.route('/api/save', methods=['POST'])
def save_labels():
    data = request.json
    labels.update(data)
    with open(OUTPUT_FILE, 'w') as f:
        json.dump(labels, f, indent=2)
    return jsonify({"ok": True, "count": len(labels)})


if __name__ == '__main__':
    print(f"\nBloom Review running at http://localhost:5001")
    print(f"  Click any image to move it between groups")
    print(f"  Press S to save\n")
    app.run(port=5001, debug=False)
