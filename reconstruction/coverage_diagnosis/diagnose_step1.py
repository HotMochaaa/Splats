import os
import sys
import glob
import json
import numpy as np
import cv2
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec

diag_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/coverage_diagnosis"
os.makedirs(diag_dir, exist_ok=True)
artifact_dir = "C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("--- Step 1 Diagnosis Script Starting ---", flush=True)

# 1. Inspect extracted frames
v1_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/frames/v1"
v2_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/frames/v2"

v1_files = sorted(glob.glob(os.path.join(v1_dir, "*.webp")))
v2_files = sorted(glob.glob(os.path.join(v2_dir, "*.webp")))

print(f"Extracted frames at 10 fps: V1={len(v1_files)}, V2={len(v2_files)}", flush=True)

# 2. Replicate selection in curate_13th_floor.py to map each raw frame
# We need to know which raw frame mapped to which curated file
v1_scores = {}
v2_scores = {}

# Compute or load laplacian scores
# To be fast, let's compute laplacian variance
print("Scoring frames for exact bucket mapping...", flush=True)
def get_lap_var(fpath):
    img = cv2.imread(fpath, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return -1.0
    return float(cv2.Laplacian(img, cv2.CV_64F).var())

# V1 bucket selection
v1_selected_raw = {} # v1_0001.jpg -> raw_file
v1_raw_to_curated = {}
for idx in range(len(v1_files) // 4 + (1 if len(v1_files) % 4 != 0 else 0)):
    bucket = v1_files[idx*4 : (idx+1)*4]
    best_f = None
    best_s = -1.0
    for f in bucket:
        s = get_lap_var(f)
        if s > best_s:
            best_s = s
            best_f = f
    c_name = f"v1_{idx+1:04d}.jpg"
    v1_selected_raw[c_name] = best_f
    v1_raw_to_curated[best_f] = c_name

# V2 bucket selection
# Rule: v2_valid_files = v2_files[:1599]
v2_valid_files = v2_files[:1599]
v2_dropped_160s = v2_files[1599:]
v2_selected_raw = {}
v2_raw_to_curated = {}
for idx in range(len(v2_valid_files) // 4 + (1 if len(v2_valid_files) % 4 != 0 else 0)):
    bucket = v2_valid_files[idx*4 : (idx+1)*4]
    best_f = None
    best_s = -1.0
    for f in bucket:
        s = get_lap_var(f)
        if s > best_s:
            best_s = s
            best_f = f
    c_name = f"v2_{idx+1:04d}.jpg"
    v2_selected_raw[c_name] = best_f
    v2_raw_to_curated[best_f] = c_name

print(f"Curation mapped: V1 curated={len(v1_selected_raw)}, V2 curated={len(v2_selected_raw)}", flush=True)
print(f"V2 hard dropped at 160s: {len(v2_dropped_160s)} frames ({1600} to {1842})", flush=True)

# 3. Read registered models in sparse/2 and model_aligned_sim3d
sparse_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/sparse/2"
aligned_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/alignment/model_aligned_sim3d"

def qvec2rotmat(qvec):
    return np.array([
        [1 - 2 * qvec[2]**2 - 2 * qvec[3]**2,
         2 * qvec[1] * qvec[2] - 2 * qvec[0] * qvec[3],
         2 * qvec[3] * qvec[1] + 2 * qvec[0] * qvec[2]],
        [2 * qvec[1] * qvec[2] + 2 * qvec[0] * qvec[3],
         1 - 2 * qvec[1]**2 - 2 * qvec[3]**2,
         2 * qvec[2] * qvec[3] - 2 * qvec[0] * qvec[1]],
        [2 * qvec[3] * qvec[1] - 2 * qvec[0] * qvec[2],
         2 * qvec[2] * qvec[3] + 2 * qvec[0] * qvec[1],
         1 - 2 * qvec[1]**2 - 2 * qvec[2]**2]
    ])

def parse_colmap_images(images_txt_path):
    # returns dict: name -> {id, qvec, tvec, center, num_points3d, points3d_ids}
    cams = {}
    with open(images_txt_path, 'r') as f:
        lines = f.readlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or line.startswith('#'):
            i += 1
            continue
        parts = line.split()
        if len(parts) >= 10:
            img_id = int(parts[0])
            qvec = np.array([float(x) for x in parts[1:5]])
            tvec = np.array([float(x) for x in parts[5:8]])
            cam_id = int(parts[8])
            name = parts[9]
            R = qvec2rotmat(qvec)
            center = -np.dot(R.T, tvec)
            
            # Next line has points2d
            pts_line = lines[i+1].strip().split()
            # every 3rd token starting at index 2 is POINT3D_ID
            p3d_ids = [int(pts_line[k]) for k in range(2, len(pts_line), 3) if pts_line[k] != '-1']
            cams[name] = {
                'id': img_id,
                'qvec': qvec,
                'tvec': tvec,
                'center': center,
                'points3d_count': len(p3d_ids),
                'points3d_ids': set(p3d_ids)
            }
            i += 2
        else:
            i += 1
    return cams

sparse_cams = parse_colmap_images(os.path.join(sparse_dir, "images.txt"))
aligned_cams = parse_colmap_images(os.path.join(aligned_dir, "images.txt"))
print(f"Loaded {len(sparse_cams)} cameras from sparse/2, {len(aligned_cams)} from model_aligned_sim3d", flush=True)

# Also check 102 turn frames mapping
# Turn frames like v1_t1_5fps_00101.jpg -> frame 101 in v1, timestamp (101-1)/10 = 10.0s (or 5fps frame 101 -> 101/5 = 20.2s)
# Let's inspect turn frames in images/
rerun_images = os.listdir("c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/images")
turn_images = [f for f in rerun_images if "5fps" in f]

# Save intermediate mapping data
out_json = {
    'total_v1_10fps': len(v1_files),
    'total_v2_10fps': len(v2_files),
    'v1_curated': len(v1_selected_raw),
    'v2_curated': len(v2_selected_raw),
    'v2_dropped_160s': len(v2_dropped_160s),
    'sparse2_registered': len(sparse_cams),
    'aligned_registered': len(aligned_cams)
}
with open(os.path.join(diag_dir, "summary_counts.json"), "w") as f:
    json.dump(out_json, f, indent=2)

print("Mapping complete and saved to summary_counts.json", flush=True)
