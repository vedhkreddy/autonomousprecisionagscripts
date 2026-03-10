"""
image_picker.py
Web-based image picker. Shows a scrollable grid of thumbnails — click to
toggle selection, then hit "Save" to copy selected images to an output folder.

Usage:
    python3 image_picker.py <input_folder> <output_folder> [--limit N]

Opens a browser at http://localhost:8777
"""

import os
import sys
import json
import shutil
import argparse
import threading
import webbrowser
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse, unquote

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Image Picker — {folder_name}</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #1a1a1a; color: #eee; font-family: -apple-system, system-ui, sans-serif; }
  .topbar {
    position: fixed; top: 0; left: 0; right: 0; z-index: 100;
    background: #111; border-bottom: 1px solid #333; padding: 12px 20px;
    display: flex; align-items: center; justify-content: space-between;
  }
  .topbar h1 { font-size: 16px; font-weight: 500; }
  .topbar .count { font-size: 20px; font-weight: 700; color: #4fc3f7; }
  .topbar button {
    background: #4fc3f7; color: #000; border: none; padding: 10px 24px;
    border-radius: 6px; font-size: 14px; font-weight: 600; cursor: pointer;
  }
  .topbar button:hover { background: #81d4fa; }
  .topbar button:disabled { background: #555; color: #888; cursor: default; }
  .topbar .controls { display: flex; gap: 12px; align-items: center; }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
    gap: 4px; padding: 70px 8px 20px;
  }
  .card {
    position: relative; cursor: pointer; border-radius: 4px;
    overflow: hidden; border: 3px solid transparent;
    transition: border-color 0.1s;
  }
  .card.selected { border-color: #4fc3f7; }
  .card img { width: 100%; display: block; aspect-ratio: 4/3; object-fit: cover; }
  .card .label {
    position: absolute; bottom: 0; left: 0; right: 0;
    background: rgba(0,0,0,0.7); font-size: 10px; padding: 3px 6px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .card .check {
    position: absolute; top: 6px; right: 6px; width: 24px; height: 24px;
    border-radius: 50%; border: 2px solid #fff; background: rgba(0,0,0,0.4);
    display: flex; align-items: center; justify-content: center;
    font-size: 14px; transition: background 0.1s;
  }
  .card.selected .check { background: #4fc3f7; border-color: #4fc3f7; }
  .done-overlay {
    position: fixed; inset: 0; background: rgba(0,0,0,0.85);
    display: flex; align-items: center; justify-content: center;
    z-index: 200; display: none;
  }
  .done-overlay.show { display: flex; }
  .done-box { text-align: center; }
  .done-box h2 { font-size: 28px; margin-bottom: 8px; }
  .done-box p { color: #aaa; }
</style>
</head>
<body>
<div class="topbar">
  <h1>{folder_name}</h1>
  <div class="controls">
    <span class="count"><span id="count">0</span> / {total} selected</span>
    <button id="saveBtn" onclick="save()" disabled>Save Selected</button>
  </div>
</div>
<div class="grid" id="grid"></div>
<div class="done-overlay" id="doneOverlay">
  <div class="done-box">
    <h2 id="doneMsg"></h2>
    <p>You can close this tab.</p>
  </div>
</div>
<script>
const images = {images_json};
const selected = new Set();

const grid = document.getElementById('grid');
images.forEach((name, i) => {
  const card = document.createElement('div');
  card.className = 'card';
  card.dataset.idx = i;
  card.innerHTML = `<img src="/img/${encodeURIComponent(name)}" loading="lazy">` +
    `<div class="check"></div>` +
    `<div class="label">${name}</div>`;
  card.onclick = () => toggle(i, card);
  grid.appendChild(card);
});

function toggle(i, card) {
  if (selected.has(i)) { selected.delete(i); card.classList.remove('selected'); }
  else { selected.add(i); card.classList.add('selected'); }
  document.getElementById('count').textContent = selected.size;
  document.getElementById('saveBtn').disabled = selected.size === 0;
}

function save() {
  const names = [...selected].sort((a,b) => a-b).map(i => images[i]);
  fetch('/save', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify(names)
  }).then(r => r.json()).then(data => {
    document.getElementById('doneMsg').textContent = data.message;
    document.getElementById('doneOverlay').classList.add('show');
  });
}
</script>
</body>
</html>"""


class PickerHandler(SimpleHTTPRequestHandler):
    input_dir = ""
    output_dir = ""
    images = []

    def log_message(self, format, *args):
        pass  # silence logs

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            html = HTML_TEMPLATE.replace("{folder_name}", os.path.basename(self.input_dir))
            html = html.replace("{total}", str(len(self.images)))
            html = html.replace("{images_json}", json.dumps(self.images))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(html.encode())
        elif parsed.path.startswith("/img/"):
            fname = unquote(parsed.path[5:])
            fpath = os.path.join(self.input_dir, fname)
            if os.path.exists(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/save":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            names = json.loads(body)
            os.makedirs(self.output_dir, exist_ok=True)
            copied = 0
            for name in names:
                src = os.path.join(self.input_dir, name)
                if os.path.exists(src):
                    shutil.copy2(src, os.path.join(self.output_dir, name))
                    copied += 1
            msg = f"{copied} images saved to {self.output_dir}"
            print(f"\n{msg}")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"message": msg}).encode())
        else:
            self.send_error(404)


def main():
    parser = argparse.ArgumentParser(description="Visual image picker")
    parser.add_argument("input_folder", help="Folder of images to pick from")
    parser.add_argument("output_folder", help="Folder to copy selected images into")
    parser.add_argument("--port", type=int, default=8777)
    args = parser.parse_args()

    input_dir = os.path.abspath(args.input_folder)
    output_dir = os.path.abspath(args.output_folder)

    images = sorted([
        f for f in os.listdir(input_dir)
        if f.lower().endswith((".jpg", ".jpeg", ".png"))
    ])

    print(f"Input:  {input_dir} ({len(images)} images)")
    print(f"Output: {output_dir}")

    PickerHandler.input_dir = input_dir
    PickerHandler.output_dir = output_dir
    PickerHandler.images = images

    server = HTTPServer(("127.0.0.1", args.port), PickerHandler)
    url = f"http://localhost:{args.port}"
    print(f"\nOpen in browser: {url}")
    threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
