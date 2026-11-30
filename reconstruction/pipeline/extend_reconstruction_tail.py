import os
import sys
import glob
import time
import math
import shutil
import sqlite3
import json
import subprocess
import cv2
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

os.environ['YOLO_CONFIG_DIR'] = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/scratch'

print("===============================================================")
print("EXTENDING 13TH FLOOR RECONSTRUCTION WITH VIDEO 2 TAIL FRAMES")
print("===============================================================")

COLMAP_BIN = r"C:\tools\colmap_extracted\bin\colmap.exe"
SRC_WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
NEW_WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"
RAW_V2_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\frames\v2"

# Ensure clean new workspace
os.makedirs(os.path.join(NEW_WORKSPACE, "images"), exist_ok=True)
os.makedirs(os.path.join(NEW_WORKSPACE, "masks"), exist_ok=True)
os.makedirs(os.path.join(NEW_WORKSPACE, "sparse", "input"), exist_ok=True)
os.makedirs(os.path.join(NEW_WORKSPACE, "sparse", "extended"), exist_ok=True)
os.makedirs(os.path.join(NEW_WORKSPACE, "alignment"), exist_ok=True)

# -------------------------------------------------------------
# STEP 1: SELECT TAIL FRAMES (t = 150.0s to 184.2s at ~5 fps)
# -------------------------------------------------------------
print("\n--- STEP 1: Selecting Tail Frames (t = 150.0s to 184.2s) ---", flush=True)

# Frames 1501 to 1842
start_frame = 1501
end_frame = 1842
blur_threshold = 15.0

print(f"Scanning raw frames {start_frame} to {end_frame} (duration: {(end_frame - start_frame + 1)/10.0:.1f}s)...", flush=True)

tail_selected = []
dropped_blur = []

for i in range(start_frame, end_frame + 1, 2):
    f1 = os.path.join(RAW_V2_DIR, f"frame_{i:05d}.webp")
    f2 = os.path.join(RAW_V2_DIR, f"frame_{i+1:05d}.webp") if i + 1 <= end_frame else None
    
    img1 = cv2.imread(f1, cv2.IMREAD_GRAYSCALE)
    s1 = cv2.Laplacian(img1, cv2.CV_64F).var() if img1 is not None else -1.0
    
    if f2 and os.path.exists(f2):
        img2 = cv2.imread(f2, cv2.IMREAD_GRAYSCALE)
        s2 = cv2.Laplacian(img2, cv2.CV_64F).var() if img2 is not None else -1.0
    else:
        s2 = -1.0
        
    best_idx, best_path, best_score = (i, f1, s1) if s1 >= s2 else (i+1, f2, s2)
    t_sec = (best_idx - 1) / 10.0
    
    if best_score < blur_threshold:
        dropped_blur.append({'frame': best_idx, 'time': t_sec, 'score': best_score})
    else:
        tail_selected.append({'frame': best_idx, 'path': best_path, 'time': t_sec, 'score': best_score})

print(f"Selected {len(tail_selected)} sharp tail frames out of {((end_frame - start_frame + 1) // 2)} consecutive pairs (~5 fps).")
print(f"Dropped {len(dropped_blur)} frames due to blur (Laplacian < {blur_threshold}): {[x['frame'] for x in dropped_blur]}")

# Export tail frames as high-quality JPEG (1920x1080, quality 96)
tail_image_names = []
tail_list_txt = os.path.join(NEW_WORKSPACE, "tail_images_list.txt")

for idx, item in enumerate(tail_selected, 1):
    c_name = f"v2_tail_{idx:04d}.jpg"
    item['curated_name'] = c_name
    tail_image_names.append(c_name)
    dst_path = os.path.join(NEW_WORKSPACE, "images", c_name)
    raw_img = cv2.imread(item['path'])
    cv2.imwrite(dst_path, raw_img, [cv2.IMWRITE_JPEG_QUALITY, 96])

with open(tail_list_txt, "w") as f:
    for name in tail_image_names:
        f.write(name + "\n")

# Save tail frames metadata
with open(os.path.join(NEW_WORKSPACE, "tail_frames_metadata.json"), "w") as f:
    json.dump({
        'total_selected': len(tail_selected),
        'dropped_blur': len(dropped_blur),
        'blur_threshold': blur_threshold,
        'frames': [{'curated': x['curated_name'], 'raw_frame': f"frame_{x['frame']:05d}.webp", 'time_sec': x['time'], 'lap_var': x['score']} for x in tail_selected]
    }, f, indent=2)

print(f"Exported {len(tail_image_names)} tail frames to {os.path.join(NEW_WORKSPACE, 'images')}")

# Copy existing 750 images from SRC_WORKSPACE to NEW_WORKSPACE/images
print("\nCopying existing 750 images from 13th_floor_rerun to new workspace...", flush=True)
src_img_dir = os.path.join(SRC_WORKSPACE, "images")
existing_images = os.listdir(src_img_dir)
for f in existing_images:
    src_f = os.path.join(src_img_dir, f)
    dst_f = os.path.join(NEW_WORKSPACE, "images", f)
    if not os.path.exists(dst_f):
        shutil.copy2(src_f, dst_f)
print(f"Total images now in new workspace: {len(os.listdir(os.path.join(NEW_WORKSPACE, 'images')))}")

# -------------------------------------------------------------
# STEP 2: COPY DATABASE & PERSON MASKING
# -------------------------------------------------------------
print("\n--- STEP 2: Database Copy & Person Masking ---", flush=True)

# Copy database.db
db_dst = os.path.join(NEW_WORKSPACE, "database.db")
shutil.copy2(os.path.join(SRC_WORKSPACE, "database.db"), db_dst)
print(f"Copied database.db to {db_dst}")

# Copy sparse/2 as input model
sparse_in_dst = os.path.join(NEW_WORKSPACE, "sparse", "input")
for fname in os.listdir(os.path.join(SRC_WORKSPACE, "sparse", "2")):
    shutil.copy2(os.path.join(SRC_WORKSPACE, "sparse", "2", fname), os.path.join(sparse_in_dst, fname))
print(f"Copied base sparse model (sparse/2) to {sparse_in_dst}")

# Run YOLOv8m person detector to mask pedestrians on tail frames
print("\nRunning YOLOv8m pedestrian detection on tail frames (masking)...", flush=True)
from ultralytics import YOLO

yolo_weights = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\yolov8m.pt"
model = YOLO(yolo_weights)

mask_dir = os.path.join(NEW_WORKSPACE, "masks")
masked_count = 0
total_boxes = 0

t_mask_start = time.time()
for item in tail_selected:
    c_name = item['curated_name']
    img_path = os.path.join(NEW_WORKSPACE, "images", c_name)
    img = cv2.imread(img_path)
    h, w = img.shape[:2]
    
    # Run YOLO (person class = 0)
    results = model(img, imgsz=640, conf=0.25, classes=[0], verbose=False)
    boxes = results[0].boxes
    
    # Create mask (255 = keep, 0 = ignore)
    mask = np.full((h, w), 255, dtype=np.uint8)
    
    if len(boxes) > 0:
        masked_count += 1
        total_boxes += len(boxes)
        for b in boxes:
            x1, y1, x2, y2 = b.xyxy[0].cpu().numpy().astype(int)
            # Dilate bbox by 25px
            x1 = max(0, x1 - 25)
            y1 = max(0, y1 - 25)
            x2 = min(w, x2 + 25)
            y2 = min(h, y2 + 25)
            mask[y1:y2, x1:x2] = 0
            
    # Save mask with COLMAP naming: <image_name>.png
    mask_out_path = os.path.join(mask_dir, f"{c_name}.png")
    cv2.imwrite(mask_out_path, mask)

print(f"Person masking complete in {time.time() - t_mask_start:.1f}s.")
print(f"  Tail frames with detected persons: {masked_count} / {len(tail_selected)}")
print(f"  Total person instances masked: {total_boxes}")

# Extract COLMAP features for tail frames
print("\nExtracting COLMAP SIFT features for tail frames...", flush=True)
cmd_extract = [
    COLMAP_BIN, "feature_extractor",
    "--database_path", db_dst,
    "--image_path", os.path.join(NEW_WORKSPACE, "images"),
    "--image_list_path", tail_list_txt,
    "--ImageReader.mask_path", mask_dir,
    "--ImageReader.camera_model", "OPENCV",
    "--ImageReader.single_camera", "1",
    "--ImageReader.existing_camera_id", "1",
    "--FeatureExtraction.use_gpu", "0"
]
print("Running:", " ".join(cmd_extract), flush=True)
t0 = time.time()
res = subprocess.run(cmd_extract, capture_output=True, text=True)
print(f"Feature extraction finished in {time.time() - t0:.1f}s. Return code: {res.returncode}")
if res.stderr and "ERROR" in res.stderr:
    print("Stderr:", res.stderr)

# Verify cameras in database
conn = sqlite3.connect(db_dst)
c = conn.cursor()
c.execute("SELECT count(*) FROM images")
total_db_images = c.fetchone()[0]
c.execute("SELECT DISTINCT camera_id FROM images")
db_cams = [r[0] for r in c.fetchall()]
conn.close()
print(f"Database now contains {total_db_images} images, assigned to camera IDs: {db_cams}")

# -------------------------------------------------------------
# STEP 3: MATCHING & REGISTRATION
# -------------------------------------------------------------
print("\n--- STEP 3: Pair Matching (Sequential 20 + Tail vs Last 150 V2) ---", flush=True)

# Last 150 registered Video 2 frames
# Video 2 had v2_0001 to v2_0400. Last 150 are v2_0251 to v2_0400
last_150_v2 = [f"v2_{i:04d}.jpg" for i in range(251, 401)]

pairs = set()

# 1. Sequential matching among tail frames (overlap 20)
for i in range(len(tail_image_names)):
    for j in range(i + 1, min(i + 21, len(tail_image_names))):
        pairs.add((tail_image_names[i], tail_image_names[j]))

# 2. Tail frames vs last 150 registered Video 2 frames
# Match each tail frame against the last 150 V2 frames
for tf in tail_image_names:
    for v2_f in last_150_v2:
        pairs.add((tf, v2_f))

pairs_file = os.path.join(NEW_WORKSPACE, "matching_pairs.txt")
with open(pairs_file, "w") as f:
    for f1, f2 in sorted(pairs):
        f.write(f"{f1} {f2}\n")

print(f"Generated {len(pairs)} matching pairs in {pairs_file}")

# Run matches_importer with guided matching
cmd_match = [
    COLMAP_BIN, "matches_importer",
    "--database_path", db_dst,
    "--match_list_path", pairs_file,
    "--match_type", "pairs",
    "--FeatureMatching.guided_matching", "1",
    "--FeatureMatching.use_gpu", "0"
]
print("Running:", " ".join(cmd_match), flush=True)
t0 = time.time()
res = subprocess.run(cmd_match, capture_output=True, text=True)
print(f"Matching finished in {time.time() - t0:.1f}s. Return code: {res.returncode}")
if res.stderr and "ERROR" in res.stderr:
    print("Stderr:", res.stderr)

# Register with mapper fixing existing poses
print("\n--- Registering New Tail Frames with Existing Poses FIXED ---", flush=True)
sparse_out = os.path.join(NEW_WORKSPACE, "sparse", "extended")

cmd_mapper = [
    COLMAP_BIN, "mapper",
    "--database_path", db_dst,
    "--image_path", os.path.join(NEW_WORKSPACE, "images"),
    "--input_path", sparse_in_dst,
    "--output_path", sparse_out,
    "--Mapper.fix_existing_frames", "1",
    "--Mapper.ba_refine_focal_length", "0",
    "--Mapper.ba_refine_extra_params", "0"
]
print("Running:", " ".join(cmd_mapper), flush=True)
t0 = time.time()
res = subprocess.run(cmd_mapper, capture_output=True, text=True)
print(f"Mapping finished in {time.time() - t0:.1f}s. Return code: {res.returncode}")

# Find dominant cluster and convert to TXT
clusters = [d for d in os.listdir(sparse_out) if os.path.isdir(os.path.join(sparse_out, d)) and d.isdigit()]
print(f"Mapper generated sub-clusters: {clusters}")
if not clusters:
    raise RuntimeError("Mapper produced no models!")

def get_model_size(c):
    p = os.path.join(sparse_out, c, "images.bin")
    return os.path.getsize(p) if os.path.exists(p) else 0

dominant_c = max(clusters, key=get_model_size)
dominant_path = os.path.join(sparse_out, dominant_c)
print(f"Promoting dominant cluster {dominant_c} ({dominant_path})")

# Convert dominant model to TXT
cmd_conv = [
    COLMAP_BIN, "model_converter",
    "--input_path", dominant_path,
    "--output_path", dominant_path,
    "--output_type", "TXT"
]
subprocess.run(cmd_conv, capture_output=True, text=True)

# -------------------------------------------------------------
# STEP 4: AUDIT RESULTS & POSE STABILITY
# -------------------------------------------------------------
print("\n--- STEP 4: Model Audit & Existing Pose Stability Check ---", flush=True)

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

def parse_model(txt_dir):
    cams = {}
    with open(os.path.join(txt_dir, "images.txt"), "r") as f:
        lines = [x.strip() for x in f if x.strip() and not x.startswith("#")]
    for i in range(0, len(lines), 2):
        p = lines[i].split()
        iid = int(p[0])
        qvec = np.array([float(x) for x in p[1:5]])
        tvec = np.array([float(x) for x in p[5:8]])
        name = p[9]
        R = qvec2rotmat(qvec)
        center = -R.T @ tvec
        
        pts2d = lines[i+1].split()
        obs = []
        for k in range(0, len(pts2d), 3):
            x = float(pts2d[k])
            y = float(pts2d[k+1])
            pid = int(pts2d[k+2])
            if pid != -1:
                obs.append((x, y, pid))
        cams[name] = {'id': iid, 'q': qvec, 't': tvec, 'R': R, 'center': center, 'obs': obs}
        
    pts3D = {}
    errors = []
    with open(os.path.join(txt_dir, "points3D.txt"), "r") as f:
        for l in f:
            if l.startswith("#"): continue
            p = l.strip().split()
            if len(p) >= 8:
                pid = int(p[0])
                xyz = np.array([float(p[1]), float(p[2]), float(p[3])])
                err = float(p[7])
                pts3D[pid] = {'xyz': xyz, 'err': err}
                errors.append(err)
    return cams, pts3D, np.mean(errors) if errors else 0.0

base_cams, base_pts, base_err = parse_model(sparse_in_dst)
ext_cams, ext_pts, ext_err = parse_model(dominant_path)

print(f"Base model registered cameras: {len(base_cams)}, points: {len(base_pts):,}, mean error: {base_err:.3f} px")
print(f"Extended model registered cameras: {len(ext_cams)}, points: {len(ext_pts):,}, mean error: {ext_err:.3f} px")

# Check existing pose changes
trans_diffs = []
rot_diffs = []
for name, b_cam in base_cams.items():
    if name in ext_cams:
        e_cam = ext_cams[name]
        d_trans = np.linalg.norm(e_cam['center'] - b_cam['center'])
        trans_diffs.append(d_trans)
        
        # Rotation difference: trace(R1 @ R2.T) = 1 + 2*cos(theta)
        R_rel = e_cam['R'] @ b_cam['R'].T
        tr = np.clip((np.trace(R_rel) - 1.0) / 2.0, -1.0, 1.0)
        theta_deg = math.degrees(math.acos(tr))
        rot_diffs.append(theta_deg)

max_trans_change = max(trans_diffs) if trans_diffs else 0.0
max_rot_change = max(rot_diffs) if rot_diffs else 0.0

print(f"\nEXISTING CAMERA POSE CHANGE (vs sparse/2 across {len(trans_diffs)} cameras):")
print(f"  Maximum Translation Change: {max_trans_change:.6f} units")
print(f"  Maximum Rotation Change:    {max_rot_change:.6f} degrees")

# Tail frames registered count
tail_reg = [t for t in tail_image_names if t in ext_cams]
print(f"\nTAIL FRAMES REGISTRATION:")
print(f"  Registered: {len(tail_reg)} / {len(tail_image_names)} ({len(tail_reg)/len(tail_image_names)*100:.1f}%)")

# Per-second coverage table for tail frames
sec_tail_cov = {}
for item in tail_selected:
    s = int(item['time'])
    is_reg = item['curated_name'] in ext_cams
    if s not in sec_tail_cov:
        sec_tail_cov[s] = {'total': 0, 'reg': 0}
    sec_tail_cov[s]['total'] += 1
    if is_reg:
        sec_tail_cov[s]['reg'] += 1

# -------------------------------------------------------------
# STEP 5: SIM3 ALIGNMENT & VISUALIZATIONS
# -------------------------------------------------------------
print("\n--- STEP 5: Sim3 Alignment & Visualizations ---", flush=True)

sim3_file = os.path.join(SRC_WORKSPACE, "alignment", "sim3d_transform.txt")
aligned_out = os.path.join(NEW_WORKSPACE, "alignment", "model_aligned_extended")
os.makedirs(aligned_out, exist_ok=True)

cmd_trans = [
    COLMAP_BIN, "model_transformer",
    "--input_path", dominant_path,
    "--output_path", aligned_out,
    "--transform_path", sim3_file
]
print("Running Sim3 alignment:", " ".join(cmd_trans), flush=True)
subprocess.check_call(cmd_trans)

# Convert aligned model to TXT
cmd_conv2 = [
    COLMAP_BIN, "model_converter",
    "--input_path", aligned_out,
    "--output_path", aligned_out,
    "--output_type", "TXT"
]
subprocess.run(cmd_conv2, capture_output=True, text=True)

# Parse aligned model
al_cams, al_pts, al_err = parse_model(aligned_out)
print(f"Aligned model loaded: {len(al_cams)} cameras, {len(al_pts):,} points, mean error: {al_err:.3f} px")

# Check camera heights (Y coordinate)
v2_tail_heights = [al_cams[t]['center'][1] for t in tail_reg]
v2_all_heights = [al_cams[k]['center'][1] for k in al_cams if k.startswith("v2_")]

print(f"\nCAMERA HEIGHT DISTRIBUTION (Aligned World Y):")
print(f"  Tail cameras Y: Min={min(v2_tail_heights):.3f}, Mean={np.mean(v2_tail_heights):.3f}, Max={max(v2_tail_heights):.3f} units")
print(f"  All V2 cameras Y: Min={min(v2_all_heights):.3f}, Mean={np.mean(v2_all_heights):.3f}, Max={max(v2_all_heights):.3f} units")

# 1. Top-Down Plot of Extended Camera Path Colored by Time
print("\nRendering top-down extended camera trajectory plot...", flush=True)
fig, ax = plt.subplots(figsize=(14, 11))

# Extract coordinates and times for V1, V2 base, and V2 tail
v1_coords = []
v1_t = []
v2_base_coords = []
v2_base_t = []
v2_tail_coords = []
v2_tail_t = []

tail_meta = {x['curated_name']: x['time'] for x in tail_selected}

# Map V1 and V2 base times from per_frame_reconstruction_status.csv
v_times = {}
with open(os.path.join(SRC_WORKSPACE, "per_frame_reconstruction_status.csv")) as f:
    for line in f:
        p = line.strip().split(",")
        if len(p) >= 4 and p[3] != 'true_timestamp_sec':
            v_times[p[0]] = float(p[3])

for name, c in al_cams.items():
    if name.startswith("v1_"):
        v1_coords.append(c['center'])
        v1_t.append(v_times.get(name, 0.0))
    elif name.startswith("v2_tail_"):
        v2_tail_coords.append(c['center'])
        v2_tail_t.append(tail_meta.get(name, 150.0))
    elif name.startswith("v2_"):
        v2_base_coords.append(c['center'])
        v2_base_t.append(v_times.get(name, 0.0))

v1_coords = np.array(v1_coords)
v2_base_coords = np.array(v2_base_coords)
v2_tail_coords = np.array(v2_tail_coords)

# Plot V1
sc1 = ax.scatter(v1_coords[:, 0], v1_coords[:, 2], c=v1_t, cmap='Blues', s=20, label="Video 1 (IMG_4099)")
ax.plot(v1_coords[:, 0], v1_coords[:, 2], color='#2980b9', alpha=0.3, lw=1)

# Plot V2 Base
sc2 = ax.scatter(v2_base_coords[:, 0], v2_base_coords[:, 2], c=v2_base_t, cmap='autumn_r', s=20, label="Video 2 Base (0-159.7s)")
ax.plot(v2_base_coords[:, 0], v2_base_coords[:, 2], color='#d35400', alpha=0.3, lw=1)

# Plot V2 Extended Tail
sc3 = ax.scatter(v2_tail_coords[:, 0], v2_tail_coords[:, 2], c=v2_tail_t, cmap='winter', s=35, label=f"EXTENDED Tail ({min(v2_tail_t):.1f}s - {max(v2_tail_t):.1f}s)", edgecolors='black', linewidths=0.5)
ax.plot(v2_tail_coords[:, 0], v2_tail_coords[:, 2], color='#16a085', lw=2.5, linestyle='--')

# Mark Old Stop Point
old_stop_c = al_cams['v2_0400.jpg']['center']
ax.plot(old_stop_c[0], old_stop_c[2], marker='*', markersize=18, color='magenta', markeredgecolor='black', label="OLD STOP POINT (v2_0400 @ 159.7s)")
ax.annotate(f"OLD STOP POINT\n[X={old_stop_c[0]:.2f}, Z={old_stop_c[2]:.2f}]",
            xy=(old_stop_c[0], old_stop_c[2]),
            xytext=(old_stop_c[0] - 2.8, old_stop_c[2] + 1.5),
            arrowprops=dict(facecolor='magenta', shrink=0.08, width=2, headwidth=7),
            fontweight='bold', fontsize=9, bbox=dict(boxstyle="round,pad=0.4", fc="yellow", alpha=0.9))

# Mark New Extended End Point
new_end_c = v2_tail_coords[-1]
new_end_t = max(v2_tail_t)
ax.plot(new_end_c[0], new_end_c[2], marker='D', markersize=12, color='lime', markeredgecolor='black', label=f"NEW EXTENDED END (t = {new_end_t:.1f}s)")
ax.annotate(f"EXTENDED END POINT\nt = {new_end_t:.1f}s\n[X={new_end_c[0]:.2f}, Z={new_end_c[2]:.2f}]",
            xy=(new_end_c[0], new_end_c[2]),
            xytext=(new_end_c[0] + 1.0, new_end_c[2] - 1.5),
            arrowprops=dict(facecolor='lime', shrink=0.08, width=2, headwidth=7),
            fontweight='bold', fontsize=9, bbox=dict(boxstyle="round,pad=0.4", fc="#d4edda", alpha=0.9))

ax.set_title(f"Extended 13th Floor Camera Path (Sim3 Aligned)\nTotal Cameras: {len(al_cams)} | Tail Registered: {len(tail_reg)}/{len(tail_image_names)}", fontsize=13, fontweight='bold')
ax.set_xlabel("Aligned World X (units)")
ax.set_ylabel("Aligned World Z (units)")
ax.grid(True, alpha=0.3)
ax.axis('equal')
ax.legend(loc='lower left', framealpha=0.9)

cb = plt.colorbar(sc3, ax=ax, fraction=0.03, pad=0.03)
cb.set_label("Extended Tail Video Timestamp (s)")

traj_plot_path = os.path.join(NEW_WORKSPACE, "extended_camera_trajectory.png")
plt.savefig(traj_plot_path, dpi=180, bbox_inches='tight')
plt.close()
shutil.copy2(traj_plot_path, os.path.join(ARTIFACT_DIR, "extended_camera_trajectory.png"))
print("Saved extended camera trajectory plot.")

# 2. Show Reprojection Overlays for 6 Tail Frames
print("\nGenerating reprojection overlays for 6 tail frames...", flush=True)

# Select 6 evenly spaced registered tail frames
sample_tail_indices = np.linspace(0, len(tail_reg) - 1, 6, dtype=int)
sample_tail_frames = [tail_reg[k] for k in sample_tail_indices]

# Load OPENCV camera params
cam_params = None
with open(os.path.join(aligned_out, "cameras.txt")) as f:
    for l in f:
        if l and not l.startswith("#"):
            p = l.split()
            cam_params = {
                'fx': float(p[4]), 'fy': float(p[5]),
                'cx': float(p[6]), 'cy': float(p[7]),
                'k1': float(p[8]), 'k2': float(p[9]),
                'p1': float(p[10]), 'p2': float(p[11])
            }
            break

fig, axes = plt.subplots(2, 3, figsize=(18, 11))
axes = axes.flatten()

for idx, tf_name in enumerate(sample_tail_frames):
    ax = axes[idx]
    img_path = os.path.join(NEW_WORKSPACE, "images", tf_name)
    real_img = cv2.imread(img_path)
    h, w = real_img.shape[:2]
    overlay = real_img.copy()
    
    c_info = al_cams[tf_name]
    R_cam = c_info['R']
    t_cam = c_info['t']
    
    errs = []
    # Plot observations and reprojected points
    for x_obs, y_obs, pid in c_info['obs']:
        if pid in al_pts:
            pt_w = al_pts[pid]['xyz']
            pt_c = R_cam @ pt_w + t_cam
            if pt_c[2] > 0.1:
                # Normalized coords
                xn = pt_c[0] / pt_c[2]
                yn = pt_c[1] / pt_c[2]
                # Distortion
                r2 = xn**2 + yn**2
                rad = 1.0 + cam_params['k1']*r2 + cam_params['k2']*(r2**2)
                xd = xn * rad + 2*cam_params['p1']*xn*yn + cam_params['p2']*(r2 + 2*xn**2)
                yd = yn * rad + cam_params['p1']*(r2 + 2*yn**2) + 2*cam_params['p2']*xn*yn
                u = cam_params['fx'] * xd + cam_params['cx']
                v = cam_params['fy'] * yd + cam_params['cy']
                
                err = math.sqrt((u - x_obs)**2 + (v - y_obs)**2)
                errs.append(err)
                
                # Draw observed (green circle) and reprojected (red dot)
                cv2.circle(overlay, (int(round(x_obs)), int(round(y_obs))), 4, (0, 255, 0), 1)
                cv2.circle(overlay, (int(round(u)), int(round(v))), 2, (0, 0, 255), -1)
                
    m_err = np.mean(errs) if errs else 0.0
    t_val = tail_meta.get(tf_name, 0.0)
    
    overlay_rgb = cv2.cvtColor(overlay, cv2.COLOR_BGR2RGB)
    ax.imshow(overlay_rgb)
    ax.set_title(f"{tf_name} (t = {t_val:.1f}s)\nObs: {len(errs)} pts | Mean Reproj: {m_err:.2f} px", fontsize=10, fontweight='bold')
    ax.axis('off')

plt.suptitle("Reprojection Overlays on 6 Registered Tail Frames (Green: Observed 2D, Red: Reprojected 3D)", fontsize=13, fontweight='bold')
plt.tight_layout()
reproj_plot_path = os.path.join(NEW_WORKSPACE, "tail_frames_reprojection_overlays.png")
plt.savefig(reproj_plot_path, dpi=160, bbox_inches='tight')
plt.close()
shutil.copy2(reproj_plot_path, os.path.join(ARTIFACT_DIR, "tail_frames_reprojection_overlays.png"))
print("Saved reprojection overlays plot.")

# Save final comprehensive summary JSON
summary_report = {
    'tail_frames': {
        'total_selected': len(tail_image_names),
        'registered': len(tail_reg),
        'registration_rate_pct': len(tail_reg) / len(tail_image_names) * 100.0,
        'per_second_coverage': sec_tail_cov
    },
    'existing_poses_stability': {
        'max_translation_change_units': max_trans_change,
        'max_rotation_change_deg': max_rot_change,
        'status': 'VERIFIED_FIXED' if max_trans_change < 1e-4 and max_rot_change < 1e-4 else 'CHANGED'
    },
    'model_metrics': {
        'total_registered_cameras': len(al_cams),
        'total_sparse_points': len(al_pts),
        'mean_reprojection_error_px': al_err,
        'camera_heights_y': {
            'min': float(min(v2_tail_heights)),
            'mean': float(np.mean(v2_tail_heights)),
            'max': float(max(v2_tail_heights))
        }
    },
    'extension_trajectory': {
        'old_stop_t': 159.7,
        'old_stop_coords': [float(x) for x in old_stop_c],
        'extended_end_t': float(new_end_t),
        'extended_end_coords': [float(x) for x in new_end_c],
        'additional_meters_covered': float(np.linalg.norm(new_end_c - old_stop_c))
    }
}

with open(os.path.join(NEW_WORKSPACE, "extension_report.json"), "w") as f:
    json.dump(summary_report, f, indent=2)

print("\n===============================================================")
print("EXTENSION PIPELINE COMPLETED SUCCESSFULLY!")
print("===============================================================")
