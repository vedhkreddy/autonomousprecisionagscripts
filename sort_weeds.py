"""
Web-based weed sorter.
Run: python sort_weeds.py
Opens at http://localhost:5001

Click Weed / Clean / Delete for each image. Uses keyboard shortcuts too:
  1 = Weed, 2 = Clean, 3 = Delete, Z = Undo
"""

from flask import Flask, render_template_string, request, jsonify, send_from_directory
import os
import json

# === EDIT THIS ===
CROPS_DIR = '/Users/vedh/Projects/farmscripts/data/clean_dataset/weeds'
# =================

OUTPUT_FILE = '/Users/vedh/Projects/farmscripts/data/clean_dataset/weeds/weed_labels.json'

app = Flask(__name__)

# Load existing labels if resuming
if os.path.exists(OUTPUT_FILE):
    with open(OUTPUT_FILE, 'r') as f:
        labels = json.load(f)
else:
    labels = {}

# Get all crop images
crops = sorted([f for f in os.listdir(CROPS_DIR) if f.endswith('.jpg') or f.endswith('.png')])
print(f"Found {len(crops)} images to sort")
print(f"Already labeled: {len(labels)}")

HTML = """
<!DOCTYPE html>
<html>
<head>
<title>Weed Sorter</title>
<style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
        font-family: -apple-system, sans-serif;
        background: #1a1a1a;
        color: white;
        display: flex;
        flex-direction: column;
        align-items: center;
        height: 100vh;
        padding: 20px;
    }
    .progress {
        font-size: 18px;
        margin-bottom: 10px;
        color: #aaa;
    }
    .progress-bar {
        width: 600px;
        height: 6px;
        background: #333;
        border-radius: 3px;
        margin-bottom: 20px;
        overflow: hidden;
    }
    .progress-fill {
        height: 100%;
        background: #4CAF50;
        transition: width 0.3s;
    }
    .image-container {
        flex: 1;
        display: flex;
        align-items: center;
        justify-content: center;
        max-height: 60vh;
    }
    .image-container img {
        max-height: 55vh;
        max-width: 80vw;
        object-fit: contain;
        border-radius: 8px;
    }
    .buttons {
        display: flex;
        gap: 20px;
        margin-top: 20px;
    }
    .btn {
        padding: 16px 48px;
        font-size: 20px;
        border: none;
        border-radius: 8px;
        cursor: pointer;
        font-weight: bold;
        transition: transform 0.1s;
    }
    .btn:hover { transform: scale(1.05); }
    .btn:active { transform: scale(0.95); }
    .btn-weed { background: #e74c3c; color: white; }
    .btn-clean { background: #27ae60; color: white; }
    .btn-delete { background: #95a5a6; color: white; }
    .btn-undo { background: #555; color: white; padding: 10px 24px; font-size: 14px; }
    .hint { color: #666; margin-top: 12px; font-size: 14px; }
    .filename { color: #555; margin-top: 8px; font-size: 12px; }
    .done { font-size: 36px; color: #4CAF50; margin-top: 100px; }
</style>
</head>
<body>
    <div class="progress">
        <span id="count">0</span> / <span id="total">0</span> sorted
    </div>
    <div class="progress-bar"><div class="progress-fill" id="bar"></div></div>

    <div class="image-container">
        <img id="crop" src="" />
    </div>
    <div id="fname" class="filename"></div>

    <div class="buttons">
        <button class="btn btn-weed" onclick="classify('weed')">Weed (1)</button>
        <button class="btn btn-clean" onclick="classify('clean')">Clean (2)</button>
        <button class="btn btn-delete" onclick="classify('delete')">Delete (3)</button>
        <button class="btn btn-undo" onclick="undo()">Undo (Z)</button>
    </div>
    <div class="hint">Keyboard: 1=Weed  2=Clean  3=Delete  Z=Undo</div>

<script>
let crops = [];
let current = 0;
let history = [];

async function init() {
    const res = await fetch('/api/status');
    const data = await res.json();
    crops = data.remaining;
    document.getElementById('total').textContent = data.total;
    document.getElementById('count').textContent = data.labeled;
    current = 0;
    showCurrent();
}

function showCurrent() {
    if (current >= crops.length) {
        document.querySelector('.image-container').innerHTML = '<div class="done">All done!</div>';
        document.getElementById('fname').textContent = '';
        return;
    }
    document.getElementById('crop').src = '/crops/' + crops[current];
    document.getElementById('fname').textContent = crops[current];
}

async function classify(level) {
    if (current >= crops.length) return;
    const name = crops[current];

    await fetch('/api/label', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: name, label: level})
    });

    history.push({name: name, index: current});
    current++;

    const count = parseInt(document.getElementById('count').textContent) + 1;
    const total = parseInt(document.getElementById('total').textContent);
    document.getElementById('count').textContent = count;
    document.getElementById('bar').style.width = (count/total*100) + '%';

    showCurrent();
}

async function undo() {
    if (history.length === 0) return;
    const last = history.pop();

    await fetch('/api/unlabel', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: last.name})
    });

    current = last.index;
    const count = parseInt(document.getElementById('count').textContent) - 1;
    const total = parseInt(document.getElementById('total').textContent);
    document.getElementById('count').textContent = count;
    document.getElementById('bar').style.width = (count/total*100) + '%';

    showCurrent();
}

document.addEventListener('keydown', (e) => {
    if (e.key === '1') classify('weed');
    if (e.key === '2') classify('clean');
    if (e.key === '3') classify('delete');
    if (e.key === 'z' || e.key === 'Z') undo();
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

@app.route('/api/status')
def status():
    remaining = [c for c in crops if c not in labels]
    return jsonify({
        'total': len(crops),
        'labeled': len(labels),
        'remaining': remaining
    })

@app.route('/api/label', methods=['POST'])
def label():
    data = request.json
    labels[data['name']] = data['label']
    with open(OUTPUT_FILE, 'w') as f:
        json.dump(labels, f, indent=2)
    return jsonify({'ok': True})

@app.route('/api/unlabel', methods=['POST'])
def unlabel():
    data = request.json
    labels.pop(data['name'], None)
    with open(OUTPUT_FILE, 'w') as f:
        json.dump(labels, f, indent=2)
    return jsonify({'ok': True})

if __name__ == '__main__':
    print(f"\nWeed Sorter running at http://localhost:5001")
    print(f"   Keyboard: 1=Weed  2=Clean  3=Delete  Z=Undo\n")
    app.run(port=5001, debug=False)
