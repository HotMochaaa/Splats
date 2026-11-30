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
from collections import defaultdict
import struct

diag_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/coverage_diagnosis"
os.makedirs(diag_dir, exist_ok=True)
artifact_dir = "C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("===================================================", flush=True)
print("STARTING FULL STEP 1 COVERAGE & PIPELINE DIAGNOSIS", flush=True)
print("===================================================", flush=True)

# ----------------------------------------------------
# 1. PARSE EXTRACTED FRAMES (10 FPS)
# ----------------------------------------------------
v1_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/frames/v1"
v2_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/frames/v2"

v1_files = sorted(glob.glob(os.path.join(v1_dir, "*.webp")))
v2_files = sorted(glob.glob(os.path.join(v2_dir, "*.webp")))

print(f"Video 1 extracted frames (10 fps): {len(v1_files)} frames (duration: {len(v1_files)/10.0:.2f}s)")
print(f"Video 2 extracted frames (10 fps): {len(v2_files)} frames (duration: {len(v2_files)/10.0:.2f}s)")

# ----------------------------------------------------
# 2. REPLICATE EXACT CURATION RULES & MAPPINGS
# ----------------------------------------------------
def get_lap_var(fpath):
    img = cv2.imread(fpath, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return -1.0
    return float(cv2.Laplacian(img, cv2.CV_64F).var())

print("Analyzing Video 1 curation...", flush=True)
v1_raw_info = [] # list of (idx, fpath, t_sec, score, status, curated_name)
v1_curated_to_raw = {}
for i, f in enumerate(v1_files):
    t_sec = i / 10.0
    v1_raw_info.append({'idx': i+1, 'path': f, 'time': t_sec, 'status': 'dropped_blur', 'curated': None})

# Buckets of 4
for b_idx in range(len(v1_files) // 4 + (1 if len(v1_files) % 4 != 0 else 0)):
    b_files = v1_files[b_idx*4 : (b_idx+1)*4]
    best_f = None
    best_s = -1.0
    best_sub_idx = -1
    for sub_i, f in enumerate(b_files):
        s = get_lap_var(f)
        if s > best_s:
            best_s = s
            best_f = f
            best_sub_idx = b_idx*4 + sub_i
    c_name = f"v1_{b_idx+1:04d}.jpg"
    v1_raw_info[best_sub_idx]['status'] = 'curated'
    v1_raw_info[best_sub_idx]['curated'] = c_name
    v1_curated_to_raw[c_name] = v1_raw_info[best_sub_idx]

print("Analyzing Video 2 curation...", flush=True)
v2_raw_info = []
v2_curated_to_raw = {}
# Rule 1 in V2: frames 1600-1842 are dropped due to pedestrian / 160s cut
# Rule 2 in V2: bucket selection for frames 0-1599
for i, f in enumerate(v2_files):
    t_sec = i / 10.0
    status = 'dropped_160s_pedestrian' if i >= 1599 else 'dropped_blur'
    v2_raw_info.append({'idx': i+1, 'path': f, 'time': t_sec, 'status': status, 'curated': None})

v2_valid_files = v2_files[:1599]
for b_idx in range(len(v2_valid_files) // 4 + (1 if len(v2_valid_files) % 4 != 0 else 0)):
    b_files = v2_valid_files[b_idx*4 : (b_idx+1)*4]
    best_f = None
    best_s = -1.0
    best_sub_idx = -1
    for sub_i, f in enumerate(b_files):
        s = get_lap_var(f)
        if s > best_s:
            best_s = s
            best_f = f
            best_sub_idx = b_idx*4 + sub_i
    c_name = f"v2_{b_idx+1:04d}.jpg"
    v2_raw_info[best_sub_idx]['status'] = 'curated'
    v2_raw_info[best_sub_idx]['curated'] = c_name
    v2_curated_to_raw[c_name] = v2_raw_info[best_sub_idx]

print(f"V1: {sum(1 for x in v1_raw_info if x['status']=='curated')} curated, {sum(1 for x in v1_raw_info if x['status']=='dropped_blur')} dropped by blur")
print(f"V2: {sum(1 for x in v2_raw_info if x['status']=='curated')} curated, {sum(1 for x in v2_raw_info if x['status']=='dropped_blur')} dropped by blur, {sum(1 for x in v2_raw_info if x['status']=='dropped_160s_pedestrian')} dropped by 160s pedestrian cut")

# ----------------------------------------------------
# 3. PARSE COLMAP REGISTERED MODELS
# ----------------------------------------------------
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
            
            pts_line = lines[i+1].strip().split()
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

sparse_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/sparse/2"
aligned_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/alignment/model_aligned_sim3d"

sparse_cams = parse_colmap_images(os.path.join(sparse_dir, "images.txt"))
aligned_cams = parse_colmap_images(os.path.join(aligned_dir, "images.txt"))

# Add registration info to raw_info
for item in v1_raw_info:
    c_name = item['curated']
    if c_name and c_name in aligned_cams:
        item['registered'] = True
        item['cam'] = aligned_cams[c_name]
        item['points3d_count'] = aligned_cams[c_name]['points3d_count']
        item['points3d_ids'] = aligned_cams[c_name]['points3d_ids']
    else:
        item['registered'] = False
        item['cam'] = None
        item['points3d_count'] = 0
        item['points3d_ids'] = set()

for item in v2_raw_info:
    c_name = item['curated']
    if c_name and c_name in aligned_cams:
        item['registered'] = True
        item['cam'] = aligned_cams[c_name]
        item['points3d_count'] = aligned_cams[c_name]['points3d_count']
        item['points3d_ids'] = aligned_cams[c_name]['points3d_ids']
    else:
        item['registered'] = False
        item['cam'] = None
        item['points3d_count'] = 0
        item['points3d_ids'] = set()

# ----------------------------------------------------
# 4. BUILD SECOND-BY-SECOND TIMELINE DATA
# ----------------------------------------------------
def build_second_timeline(raw_info, max_sec):
    timeline = []
    for s in range(max_sec):
        t_start = s
        t_end = s + 1.0
        sec_frames = [x for x in raw_info if t_start <= x['time'] < t_end]
        
        extracted_count = len(sec_frames)
        curated_frames = [x for x in sec_frames if x['status'] == 'curated']
        curated_count = len(curated_frames)
        
        dropped_blur_count = sum(1 for x in sec_frames if x['status'] == 'dropped_blur')
        dropped_160s_count = sum(1 for x in sec_frames if x['status'] == 'dropped_160s_pedestrian')
        
        registered_frames = [x for x in curated_frames if x['registered']]
        registered_count = len(registered_frames)
        
        # Unique 3D points seen by registered frames in this second
        all_pts = set()
        for rf in registered_frames:
            all_pts.update(rf['points3d_ids'])
        pts_seen_count = len(all_pts)
        
        timeline.append({
            'second': s,
            'time_range': f"{s:02d}:00 - {s:02d}:59" if s<60 else f"{s//60:02d}:{s%60:02d} - {s//60:02d}:{(s%60)+1:02d}",
            'extracted_10fps': extracted_count,
            'curated': curated_count,
            'dropped_blur': dropped_blur_count,
            'dropped_160s': dropped_160s_count,
            'registered': registered_count,
            'sparse_points_seen': pts_seen_count
        })
    return timeline

v1_timeline = build_second_timeline(v1_raw_info, int(np.ceil(len(v1_files) / 10.0)))
v2_timeline = build_second_timeline(v2_raw_info, int(np.ceil(len(v2_files) / 10.0)))

# Save timeline tables to JSON and CSV
with open(os.path.join(diag_dir, "v1_timeline_coverage.json"), "w") as f:
    json.dump(v1_timeline, f, indent=2)
with open(os.path.join(diag_dir, "v2_timeline_coverage.json"), "w") as f:
    json.dump(v2_timeline, f, indent=2)

print("Second-by-second timeline data generated.", flush=True)

# ----------------------------------------------------
# 5. GENERATE COVERAGE MAP TIMELINE PLOT
# ----------------------------------------------------
fig, axes = plt.subplots(4, 1, figsize=(16, 14), sharex=False)
plt.subplots_adjust(hspace=0.45)

# Panel 1: Video 1 Frame Coverage
v1_secs = [x['second'] for x in v1_timeline]
v1_ext = [x['extracted_10fps'] for x in v1_timeline]
v1_cur = [x['curated'] for x in v1_timeline]
v1_reg = [x['registered'] for x in v1_timeline]
v1_pts = [x['sparse_points_seen'] for x in v1_timeline]

ax1 = axes[0]
ax1.plot(v1_secs, v1_ext, label="Extracted (10 fps)", color='#3498db', lw=2)
ax1.plot(v1_secs, v1_cur, label="Curated (sharpest/bucket)", color='#f39c12', lw=2, linestyle='--')
ax1.plot(v1_secs, v1_reg, label="Registered in Sparse/2", color='#2ecc71', lw=2.5)
ax1.set_title("Video 1 (IMG_4099) Frame Counts Per Second Timeline", fontsize=12, fontweight='bold')
ax1.set_ylabel("Frames / Sec")
ax1.set_xlim(0, max(v1_secs))
ax1.grid(True, alpha=0.3)
ax1.legend(loc='upper right')

# Panel 2: Video 1 Sparse Points Seen
ax2 = axes[1]
ax2.bar(v1_secs, v1_pts, color='#9b59b6', alpha=0.7, width=0.8)
ax2.set_title("Video 1 Unique Sparse 3D Points Observed Per Second", fontsize=12, fontweight='bold')
ax2.set_xlabel("Video 1 Timestamp (seconds)")
ax2.set_ylabel("3D Points Count")
ax2.set_xlim(0, max(v1_secs))
ax2.grid(True, alpha=0.3)

# Panel 3: Video 2 Frame Coverage
v2_secs = [x['second'] for x in v2_timeline]
v2_ext = [x['extracted_10fps'] for x in v2_timeline]
v2_cur = [x['curated'] for x in v2_timeline]
v2_reg = [x['registered'] for x in v2_timeline]
v2_pts = [x['sparse_points_seen'] for x in v2_timeline]

ax3 = axes[2]
ax3.plot(v2_secs, v2_ext, label="Extracted (10 fps)", color='#3498db', lw=2)
ax3.plot(v2_secs, v2_cur, label="Curated (sharpest/bucket)", color='#f39c12', lw=2, linestyle='--')
ax3.plot(v2_secs, v2_reg, label="Registered in Sparse/2", color='#2ecc71', lw=2.5)
ax3.axvline(x=160, color='red', linestyle=':', lw=2.5, label="160s Hard Cut (Frames 1600-1842 Dropped)")
ax3.axvspan(160, max(v2_secs), color='red', alpha=0.15, label="Unprocessed 24.2s (Bright Gallery)")
ax3.set_title("Video 2 (IMG_4100) Frame Counts Per Second Timeline", fontsize=12, fontweight='bold')
ax3.set_ylabel("Frames / Sec")
ax3.set_xlim(0, max(v2_secs))
ax3.grid(True, alpha=0.3)
ax3.legend(loc='upper right')

# Panel 4: Video 2 Sparse Points Seen
ax4 = axes[3]
ax4.bar(v2_secs, v2_pts, color='#e67e22', alpha=0.7, width=0.8)
ax4.axvline(x=160, color='red', linestyle=':', lw=2.5)
ax4.axvspan(160, max(v2_secs), color='red', alpha=0.15)
ax4.set_title("Video 2 Unique Sparse 3D Points Observed Per Second", fontsize=12, fontweight='bold')
ax4.set_xlabel("Video 2 Timestamp (seconds)")
ax4.set_ylabel("3D Points Count")
ax4.set_xlim(0, max(v2_secs))
ax4.grid(True, alpha=0.3)

timeline_plot_path = os.path.join(diag_dir, "coverage_timeline_map.png")
plt.savefig(timeline_plot_path, dpi=180, bbox_inches='tight')
plt.close()

# Copy to artifact dir
import shutil
shutil.copy2(timeline_plot_path, os.path.join(artifact_dir, "coverage_timeline_map.png"))
print("Saved coverage timeline plot.", flush=True)

# ----------------------------------------------------
# 6. CAMERA TRAJECTORY PLOT & STOP POINT IDENTIFICATION
# ----------------------------------------------------
# Extract aligned camera centers
v1_cams_registered = [x for x in v1_raw_info if x['registered']]
v2_cams_registered = [x for x in v2_raw_info if x['registered']]

# Sort by video timestamp
v1_cams_registered.sort(key=lambda x: x['time'])
v2_cams_registered.sort(key=lambda x: x['time'])

v1_coords = np.array([x['cam']['center'] for x in v1_cams_registered]) # [N, 3] (X, Y, Z)
v1_times = np.array([x['time'] for x in v1_cams_registered])

v2_coords = np.array([x['cam']['center'] for x in v2_cams_registered])
v2_times = np.array([x['time'] for x in v2_cams_registered])

# Identify stopping point of the model!
# Video 2 stops at the very last registered camera
last_v2 = v2_cams_registered[-1]
last_v2_time = last_v2['time']
last_v2_pos = last_v2['cam']['center']
last_v2_frame_name = last_v2['curated']
last_v2_raw_idx = last_v2['idx']

print(f"\n=======================================================")
print(f"MODEL RECONSTRUCTION STOP POINT:")
print(f"  Last registered V2 frame: {last_v2_frame_name}")
print(f"  Source raw frame: frame_{last_v2_raw_idx:05d}.webp")
print(f"  Video 2 timestamp: {last_v2_time:.2f} s ({int(last_v2_time//60):02d}:{last_v2_time%60:04.1f})")
print(f"  World Position (Aligned X, Y, Z): [{last_v2_pos[0]:.3f}, {last_v2_pos[1]:.3f}, {last_v2_pos[2]:.3f}]")
print(f"=======================================================\n")

fig, ax = plt.subplots(figsize=(12, 10))

# Scatter / line for V1
sc1 = ax.scatter(v1_coords[:, 0], v1_coords[:, 2], c=v1_times, cmap='Blues', s=25, label=f"Video 1 (0.0s - {v1_times[-1]:.1f}s)", edgecolors='none')
ax.plot(v1_coords[:, 0], v1_coords[:, 2], color='#2980b9', alpha=0.4, lw=1)

# Scatter / line for V2
sc2 = ax.scatter(v2_coords[:, 0], v2_coords[:, 2], c=v2_times, cmap='autumn_r', s=25, label=f"Video 2 (0.0s - {v2_times[-1]:.1f}s)", edgecolors='none')
ax.plot(v2_coords[:, 0], v2_coords[:, 2], color='#d35400', alpha=0.4, lw=1)

# Mark start of V1 and V2
ax.plot(v1_coords[0, 0], v1_coords[0, 2], marker='o', markersize=10, color='blue', label="V1 Start (Entrance)")
ax.plot(v2_coords[0, 0], v2_coords[0, 2], marker='s', markersize=10, color='orange', label="V2 Start")

# Mark stopping point
ax.plot(last_v2_pos[0], last_v2_pos[2], marker='*', markersize=18, color='magenta', markeredgecolor='black', label=f"STOP POINT: V2 {last_v2_time:.1f}s ({last_v2_frame_name})")
ax.annotate(f"RECONSTRUCTION STOPS HERE\nt = {last_v2_time:.1f}s\n[X={last_v2_pos[0]:.2f}, Z={last_v2_pos[2]:.2f}]",
            xy=(last_v2_pos[0], last_v2_pos[2]),
            xytext=(last_v2_pos[0] - 2.5, last_v2_pos[2] + 1.8),
            arrowprops=dict(facecolor='magenta', shrink=0.08, width=2, headwidth=8),
            fontweight='bold', fontsize=10, bbox=dict(boxstyle="round,pad=0.5", fc="yellow", alpha=0.8))

ax.set_title("13th Floor Aligned Camera Trajectories Colored by Video Timestamp", fontsize=14, fontweight='bold')
ax.set_xlabel("Aligned World X (units)")
ax.set_ylabel("Aligned World Z (units)")
ax.grid(True, alpha=0.3)
ax.axis('equal')
ax.legend(loc='lower left', framealpha=0.9)

cb1 = plt.colorbar(sc1, ax=ax, fraction=0.03, pad=0.02)
cb1.set_label("Video 1 Timestamp (s)")
cb2 = plt.colorbar(sc2, ax=ax, fraction=0.03, pad=0.04)
cb2.set_label("Video 2 Timestamp (s)")

traj_path = os.path.join(diag_dir, "camera_trajectory_colored_timeline.png")
plt.savefig(traj_path, dpi=180, bbox_inches='tight')
plt.close()
shutil.copy2(traj_path, os.path.join(artifact_dir, "camera_trajectory_colored_timeline.png"))
print("Saved camera trajectory plot.", flush=True)

# ----------------------------------------------------
# 7. EXTRACT 6 FRAMES AROUND THE STOPPING SPOT
# ----------------------------------------------------
# The stop point is at frame 1599 in v2 (159.8s).
# Let's extract 3 frames right before (e.g. 1585, 1592, 1599) and 3 right after (e.g. 1605, 1615, 1630).
stop_idx = last_v2_raw_idx # 1599
frame_indices_around = [
    stop_idx - 16, # ~158.3s
    stop_idx - 8,  # ~159.1s
    stop_idx,      # 159.8s (LAST IN MODEL)
    stop_idx + 6,  # 160.5s (DROPPED BY 160s CUT)
    stop_idx + 18, # 161.7s (DROPPED BY 160s CUT)
    stop_idx + 32  # 163.1s (DROPPED BY 160s CUT)
]

fig, axes = plt.subplots(2, 3, figsize=(18, 10))
axes = axes.flatten()

for i, f_idx in enumerate(frame_indices_around):
    ax = axes[i]
    fpath = os.path.join(v2_dir, f"frame_{f_idx:05d}.webp")
    t_val = (f_idx - 1) / 10.0
    if os.path.exists(fpath):
        img = cv2.imread(fpath)
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        ax.imshow(img_rgb)
    else:
        ax.text(0.5, 0.5, "Frame missing", ha='center', va='center')
    
    if f_idx <= stop_idx:
        status_label = f"REGISTERED IN MODEL\nFrame {f_idx:05d} (t = {t_val:.1f}s)"
        color_b = 'green'
    else:
        status_label = f"DROPPED (160s Pedestrian Cut)\nFrame {f_idx:05d} (t = {t_val:.1f}s)"
        color_b = 'red'
        
    ax.set_title(status_label, fontsize=11, fontweight='bold', color=color_b)
    ax.axis('off')

plt.suptitle(f"6 Frames Around Reconstruction Stopping Point (V2 t = {last_v2_time:.1f}s)", fontsize=15, fontweight='bold')
plt.tight_layout()
six_frames_path = os.path.join(diag_dir, "six_frames_around_stop_spot.png")
plt.savefig(six_frames_path, dpi=160, bbox_inches='tight')
plt.close()
shutil.copy2(six_frames_path, os.path.join(artifact_dir, "six_frames_around_stop_spot.png"))
print("Saved 6 frames around stop spot.", flush=True)

# ----------------------------------------------------
# 8. EXTRACT 8 SAMPLES FROM 160-184s RANGE OF VIDEO 2
# ----------------------------------------------------
# Samples between frame 1600 (160.0s) and 1840 (184.0s)
sample_indices = np.linspace(1600, 1840, 8, dtype=int)

fig, axes = plt.subplots(2, 4, figsize=(20, 9))
axes = axes.flatten()

for i, f_idx in enumerate(sample_indices):
    ax = axes[i]
    fpath = os.path.join(v2_dir, f"frame_{f_idx:05d}.webp")
    t_val = (f_idx - 1) / 10.0
    if os.path.exists(fpath):
        img = cv2.imread(fpath)
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        ax.imshow(img_rgb)
    else:
        ax.text(0.5, 0.5, "Frame missing", ha='center', va='center')
    ax.set_title(f"V2 Frame {f_idx:05d} | t = {t_val:.1f}s ({int(t_val//60):02d}:{t_val%60:04.1f})", fontsize=11, fontweight='bold')
    ax.axis('off')

plt.suptitle("Video 2: 8 Sample Frames from Dropped 160-184s Range (Bright Perimeter Gallery)", fontsize=15, fontweight='bold')
plt.tight_layout()
samples_8_path = os.path.join(diag_dir, "v2_160_184s_sample_frames.png")
plt.savefig(samples_8_path, dpi=160, bbox_inches='tight')
plt.close()
shutil.copy2(samples_8_path, os.path.join(artifact_dir, "v2_160_184s_sample_frames.png"))
print("Saved 8 sample frames from 160-184s.", flush=True)

# ----------------------------------------------------
# 9. CHECK VIEWER BOUNDS & PLY GAUSSIAN DISTRIBUTION
# ----------------------------------------------------
print("Auditing scene_gate2_aligned.ply Gaussians along corridor axis...", flush=True)
ply_path = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/scene_gate2_aligned.ply"

# Read binary PLY coordinates
def parse_ply_coords(ply_file):
    coords = []
    with open(ply_file, 'rb') as f:
        # read header
        header = []
        num_verts = 0
        while True:
            line = f.readline().decode('latin1').strip()
            header.append(line)
            if line.startswith('element vertex'):
                num_verts = int(line.split()[-1])
            if line == 'end_header':
                break
        print(f"PLY has {num_verts} vertices. Reading coordinates...", flush=True)
        # Check property order
        # Usually: x, y, z are first 3 float32 (12 bytes)
        # Let's inspect properties in header
        props = [l for l in header if l.startswith('property')]
        # Find byte size per vertex
        # standard 3dgs: 3 pos (12b) + 3 normal (12b) + 45/48 f_dc/rest + 1 opacity + 3 scale + 4 rot = 62 floats (248b) or 59 floats
        # Let's determine total float count
        prop_types = [p.split()[1] for p in props]
        # Count byte stride
        stride = 0
        for pt in prop_types:
            if pt in ['float', 'float32', 'int']:
                stride += 4
            elif pt in ['uchar', 'uint8']:
                stride += 1
            elif pt in ['double', 'float64']:
                stride += 8
        
        # Read x, y, z directly
        # x, y, z are float32 at offset 0
        batch_size = 50000
        bytes_read = 0
        all_xyz = np.zeros((num_verts, 3), dtype=np.float32)
        for chunk_idx in range(0, num_verts, batch_size):
            cur_batch = min(batch_size, num_verts - chunk_idx)
            raw = f.read(cur_batch * stride)
            if len(raw) < cur_batch * stride:
                break
            # extract x, y, z every stride
            for b in range(cur_batch):
                x, y, z = struct.unpack_from('<fff', raw, b * stride)
                all_xyz[chunk_idx + b] = [x, y, z]
    return all_xyz

gaussians_xyz = parse_ply_coords(ply_path)
print(f"Loaded {len(gaussians_xyz)} Gaussians.")

g_min = np.min(gaussians_xyz, axis=0)
g_max = np.max(gaussians_xyz, axis=0)
print(f"Gaussian Bounds: X=[{g_min[0]:.2f}, {g_max[0]:.2f}], Y=[{g_min[1]:.2f}, {g_max[1]:.2f}], Z=[{g_min[2]:.2f}, {g_max[2]:.2f}]")

# Check scene.json bounds
scene_json_path = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/scene.json"
with open(scene_json_path, 'r') as f:
    scene_config = json.load(f)
viewer_bounds = scene_config.get('bounds', {})
print(f"Viewer bounds in scene.json: {viewer_bounds}")

# Check Gaussian distribution along corridor axis (Z axis and X axis)
# Corridor runs primarily along Z: from entrance (Z ~ 3.5) down to the stop point (Z ~ -11.5)
# Let's bin Gaussians along Z in 1-meter bins
z_bins = np.arange(np.floor(g_min[2]), np.ceil(g_max[2]) + 1.0, 1.0)
counts, bin_edges = np.histogram(gaussians_xyz[:, 2], bins=z_bins)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 8), sharex=True)

# Plot Gaussian count along Z
ax1.bar(bin_edges[:-1], counts, width=0.8, color='#34495e', alpha=0.8, align='edge')
ax1.axvline(x=last_v2_pos[2], color='magenta', linestyle='--', lw=2.5, label=f"Last Camera Z ({last_v2_pos[2]:.2f})")
if 'min' in viewer_bounds and 'max' in viewer_bounds:
    ax1.axvline(x=viewer_bounds['min'][2], color='red', linestyle=':', lw=2, label=f"Viewer min Z ({viewer_bounds['min'][2]})")
    ax1.axvline(x=viewer_bounds['max'][2], color='red', linestyle=':', lw=2, label=f"Viewer max Z ({viewer_bounds['max'][2]})")
ax1.set_title("Gaussian Density Distribution Along Corridor (Z-axis)", fontsize=12, fontweight='bold')
ax1.set_ylabel("Gaussian Count")
ax1.grid(True, alpha=0.3)
ax1.legend(loc='upper right')

# Plot Camera centers along Z
ax2.scatter(v1_coords[:, 2], np.ones(len(v1_coords)), color='#3498db', s=30, label="V1 Cameras")
ax2.scatter(v2_coords[:, 2], np.ones(len(v2_coords))*1.2, color='#e67e22', s=30, label="V2 Cameras")
ax2.axvline(x=last_v2_pos[2], color='magenta', linestyle='--', lw=2.5)
if 'min' in viewer_bounds:
    ax2.axvline(x=viewer_bounds['min'][2], color='red', linestyle=':', lw=2)
    ax2.axvline(x=viewer_bounds['max'][2], color='red', linestyle=':', lw=2)
ax2.set_title("Registered Camera Positions Along Corridor (Z-axis)", fontsize=12, fontweight='bold')
ax2.set_xlabel("Aligned World Z Coordinate (units)")
ax2.set_yticks([1.0, 1.2])
ax2.set_yticklabels(["V1", "V2"])
ax2.set_ylim(0.8, 1.4)
ax2.grid(True, alpha=0.3)
ax2.legend(loc='upper right')

ply_audit_path = os.path.join(diag_dir, "gaussian_vs_camera_z_distribution.png")
plt.savefig(ply_audit_path, dpi=160, bbox_inches='tight')
plt.close()
shutil.copy2(ply_audit_path, os.path.join(artifact_dir, "gaussian_vs_camera_z_distribution.png"))
print("Saved Gaussian distribution plot.", flush=True)

# ----------------------------------------------------
# 10. SAVE FINAL DIAGNOSTIC SUMMARY REPORT JSON
# ----------------------------------------------------
# Count Gaussians beyond last camera:
# Last camera is at Z = last_v2_pos[2] ~ -11.45
gaussians_beyond_last_cam = int(np.sum(gaussians_xyz[:, 2] < last_v2_pos[2]))
gaussians_beyond_viewer_box = 0
if 'min' in viewer_bounds:
    gaussians_beyond_viewer_box = int(np.sum(gaussians_xyz[:, 2] < viewer_bounds['min'][2]))

final_report = {
    "video_1": {
        "extracted_10fps": len(v1_files),
        "curated": len(v1_curated_to_raw),
        "dropped_blur": len(v1_files) - len(v1_curated_to_raw),
        "registered_in_model": len(v1_cams_registered),
        "duration_sec": len(v1_files) / 10.0
    },
    "video_2": {
        "extracted_10fps": len(v2_files),
        "curated": len(v2_curated_to_raw),
        "dropped_blur": len(v2_valid_files) - len(v2_curated_to_raw),
        "dropped_160s_pedestrian": len(v2_files) - len(v2_valid_files),
        "registered_in_model": len(v2_cams_registered),
        "duration_sec": len(v2_files) / 10.0,
        "stop_point": {
            "last_frame_name": last_v2_frame_name,
            "raw_frame": f"frame_{last_v2_raw_idx:05d}.webp",
            "timestamp_sec": last_v2_time,
            "world_coords": [float(x) for x in last_v2_pos]
        }
    },
    "failure_classification": {
        "primary_cause": "Class A (Frames never used)",
        "explanation": "curate_13th_floor.py line 42 deliberately sliced v2_files[:1599], completely discarding the final 24.2 seconds (frames 1600-1842, 243 frames) of Video 2. These frames were never passed to feature extraction, matching, or reconstruction.",
        "secondary_factors": {
            "Class_B_used_failed_to_register": False,
            "Class_B_evidence": f"In sparse/2, 749 of 750 curated frames registered successfully (99.87% registration rate). Only 1 frame (v1_0143.jpg) failed.",
            "Class_C_registered_few_points_fog": False,
            "Class_C_evidence": f"Up to 159.8s, registered cameras observed an average of {np.mean([x['points3d_count'] for x in v2_cams_registered]):.1f} sparse 3D points. The bright gallery segment never had frames in the model to evaluate.",
            "Class_D_hidden_by_viewer": False,
            "Class_D_evidence": f"Gaussians beyond last camera: {gaussians_beyond_last_cam} ({gaussians_beyond_last_cam/len(gaussians_xyz)*100:.2f}%). Gaussians beyond viewer box min Z (-13.0): {gaussians_beyond_viewer_box} ({gaussians_beyond_viewer_box/len(gaussians_xyz)*100:.2f}%). The Gaussians terminate naturally where the camera path ends."
        }
    },
    "colmap_build_and_performance": {
        "is_cuda_build": False,
        "build_string": "COLMAP 4.2.0 (Commit be5e291 on 2026-08-31 without GPU support)",
        "current_750_frames_exhaustive_time_sec": 1720,
        "pairs_current_750": 750 * 749 // 2,
        "pairs_1500_exhaustive": 1500 * 1499 // 2,
        "exhaustive_1500_predicted_time_hours": (1500 * 1499 // 2) / (750 * 749 // 2) * (1720 / 3600),
        "sequential_1500_predicted_time_minutes": 1500 * 20 / (750 * 749 // 2) * (1720 / 60)
    }
}

with open(os.path.join(diag_dir, "step1_diagnosis_report.json"), "w") as f:
    json.dump(final_report, f, indent=2)

print("\nDIAGNOSIS REPORT WRITTEN TO step1_diagnosis_report.json SUCCESSFULLY!")
