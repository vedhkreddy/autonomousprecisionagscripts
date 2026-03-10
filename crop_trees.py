"""
Step 1: Run YOLOv8 canopy model on all images and extract tree crops.
Run: pip install ultralytics pillow
Then: python crop_trees.py
"""

from ultralytics import YOLO
from PIL import Image
from pathlib import Path
import os
import json

# === EDIT THESE ===
MODEL_PATH = '/Users/vedh/Projects/farmscripts/canopy_best.pt'  # Downloaded from Colab
IMAGES_DIR = '/Users/vedh/Projects/farmscripts/data/clean_dataset/canopy'
OUTPUT_DIR = '/Users/vedh/Projects/farmscripts/data/crops'
# ==================

os.makedirs(OUTPUT_DIR, exist_ok=True)

model = YOLO(MODEL_PATH)

image_exts = {'.jpg', '.jpeg', '.png'}
images = [f for f in Path(IMAGES_DIR).iterdir() if f.suffix.lower() in image_exts]
print(f"Found {len(images)} images")

metadata = []
crop_count = 0

for img_path in images:
    results = model(str(img_path), conf=0.25, verbose=False)
    
    for r in results:
        boxes = r.boxes
        for j in range(len(boxes)):
            cls_id = int(boxes.cls[j])
            conf = float(boxes.conf[j])
            
            if cls_id == 0:  # tree_canopy
                x1, y1, x2, y2 = boxes.xyxy[j].cpu().numpy().astype(int)
                img = Image.open(img_path)
                crop = img.crop((x1, y1, x2, y2))
                
                crop_name = f"crop_{crop_count:04d}.jpg"
                crop.save(os.path.join(OUTPUT_DIR, crop_name))
                
                metadata.append({
                    'crop_name': crop_name,
                    'source': img_path.name,
                    'confidence': round(conf, 4),
                })
                crop_count += 1
    
    if crop_count % 50 == 0:
        print(f"  Processed... {crop_count} crops so far")

# Save metadata
with open(os.path.join(OUTPUT_DIR, 'metadata.json'), 'w') as f:
    json.dump(metadata, f, indent=2)

print(f"\nDone! {crop_count} crops saved to {OUTPUT_DIR}")
print("Now run: python sort_blooms.py")
