import os
import sys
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

COLMAP_BIN = r"C:\tools\colmap_extracted\bin\colmap.exe"
SRC_WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
NEW_WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

db_dst = os.path.join(NEW_WORKSPACE, "database.db")
sparse_in_dst = os.path.join(NEW_WORKSPACE, "sparse", "input")
sparse_out = os.path.join(NEW_WORKSPACE, "sparse", "extended")
os.makedirs(sparse_out, exist_ok=True)

# Load tail frames metadata
with open(os.path.join(NEW_WORKSPACE, "tail_frames_metadata.json")) as f:
    tail_meta_json = json.load(f)
tail_selected = tail_meta_json['frames']
tail_image_names = [x['curated'] for x in tail_selected]

# -------------------------------------------------------------
# STEP 3A: RESUME MATCHING REMAINING PAIRS
# -------------------------------------------------------------
print("--- RESUMING MATCHING FOR REMAINING PAIRS ---", flush=True)

conn = sqlite3.connect(db_dst)
c = conn.cursor()
c.execute("SELECT image_id, name FROM images")
name2id = {name: iid for iid, name in c.fetchall()}
c.execute("SELECT pair_id FROM two_view_geometries")
existing_pair_ids = set(r[0] for r in c.fetchall())
conn.close()

def get_pair_id(id1, id2):
    if id1 > id2: id1, id2 = id2, id1
    return 2147483647 * id1 + id2

pairs_file = os.path.join(NEW_WORKSPACE, "matching_pairs.txt")
with open(pairs_file) as f:
    target_pairs = [l.strip().split() for l in f if l.strip()]

remaining_pairs = []
for p in target_pairs:
    if len(p) == 2 and p[0] in name2id and p[1] in name2id:
        pid = get_pair_id(name2id[p[0]], name2id[p[1]])
        if pid not in existing_pair_ids:
            remaining_pairs.append((p[0], p[1]))

print(f"Total pairs: {len(target_pairs)} | Already verified: {len(target_pairs) - len(remaining_pairs)} | Remaining to match: {len(remaining_pairs)}", flush=True)

if remaining_pairs:
    rem_pairs_file = os.path.join(NEW_WORKSPACE, "remaining_pairs.txt")
    with open(rem_pairs_file, "w") as f:
        for f1, f2 in remaining_pairs:
            f.write(f"{f1} {f2}\n")
            
    cmd_match = [
        COLMAP_BIN, "matches_importer",
        "--database_path", db_dst,
        "--match_list_path", rem_pairs_file,
        "--match_type", "pairs",
        "--FeatureMatching.guided_matching", "1",
        "--FeatureMatching.use_gpu", "0"
    ]
    print("Running matches_importer on remaining pairs...", flush=True)
    t0 = time.time()
    res = subprocess.run(cmd_match, capture_output=True, text=True)
    print(f"Matches importer finished in {time.time() - t0:.1f}s. Return code: {res.returncode}", flush=True)

# -------------------------------------------------------------
# STEP 3B: REGISTRATION VIA MAPPER (FIXED EXISTING POSES)
# -------------------------------------------------------------
print("\n--- RUNNING MAPPER WITH EXISTING POSES FIXED ---", flush=True)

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
print(f"Mapper finished in {time.time() - t0:.1f}s. Return code: {res.returncode}", flush=True)

# Find dominant cluster and convert to TXT
clusters = [d for d in os.listdir(sparse_out) if os.path.isdir(os.path.join(sparse_out, d)) and d.isdigit()]
print(f"Mapper sub-clusters: {clusters}")
if not clusters:
    raise RuntimeError("Mapper produced no models!")

def get_model_size(c):
    p = os.path.join(sparse_out, c, "images.bin")
    return os.path.getsize(p) if os.path.exists(p) else 0

dominant_c = max(clusters, key=get_model_size)
dominant_path = os.path.join(sparse_out, dominant_c)
print(f"Promoting dominant cluster {dominant_c} ({dominant_path})", flush=True)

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
print("\n--- AUDITING MODEL & VERIFYING POSE STABILITY ---", flush=True)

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

print(f"Base model registered cameras: {len(base_cams)}, points: {len(base_pts):,}, mean reproj error: {base_err:.3f} px")
print(f"Extended model registered cameras: {len(ext_cams)}, points: {len(ext_pts):,}, mean reproj error: {ext_err:.3f} px")

# Check existing pose changes
trans_diffs = []
rot_diffs = []
for name, b_cam in base_cams.items():
    if name in ext_cams:
        e_cam = ext_cams[name]
        d_trans = np.linalg.norm(e_cam['center'] - b_cam['center'])
        trans_diffs.append(d_trans)
        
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
    s = int(item['time_sec'])
    is_reg = item['curated'] in ext_cams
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

v1_coords = []
v1_t = []
v2_base_coords = []
v2_base_t = []
v2_tail_coords = []
v2_tail_t = []

tail_meta = {x['curated']: x['time_sec'] for x in tail_selected}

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

sc1 = ax.scatter(v1_coords[:, 0], v1_coords[:, 2], c=v1_t, cmap='Blues', s=20, label="Video 1 (IMG_4099)")
ax.plot(v1_coords[:, 0], v1_coords[:, 2], color='#2980b9', alpha=0.3, lw=1)

sc2 = ax.scatter(v2_base_coords[:, 0], v2_base_coords[:, 2], c=v2_base_t, cmap='autumn_r', s=20, label="Video 2 Base (0-159.7s)")
ax.plot(v2_base_coords[:, 0], v2_base_coords[:, 2], color='#d35400', alpha=0.3, lw=1)

sc3 = ax.scatter(v2_tail_coords[:, 0], v2_tail_coords[:, 2], c=v2_tail_t, cmap='winter', s=35, label=f"EXTENDED Tail ({min(v2_tail_t):.1f}s - {max(v2_tail_t):.1f}s)", edgecolors='black', linewidths=0.5)
ax.plot(v2_tail_coords[:, 0], v2_tail_coords[:, 2], color='#16a085', lw=2.5, linestyle='--')

old_stop_c = al_cams['v2_0400.jpg']['center']
ax.plot(old_stop_c[0], old_stop_c[2], marker='*', markersize=18, color='magenta', markeredgecolor='black', label="OLD STOP POINT (v2_0400 @ 159.7s)")
ax.annotate(f"OLD STOP POINT\n[X={old_stop_c[0]:.2f}, Z={old_stop_c[2]:.2f}]",
            xy=(old_stop_c[0], old_stop_c[2]),
            xytext=(old_stop_c[0] - 2.8, old_stop_c[2] + 1.5),
            arrowprops=dict(facecolor='magenta', shrink=0.08, width=2, headwidth=7),
            fontweight='bold', fontsize=9, bbox=dict(boxstyle="round,pad=0.4", fc="yellow", alpha=0.9))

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
print("Saved extended camera trajectory plot.", flush=True)

# 2. Reprojection Overlays for 6 Tail Frames
print("\nGenerating reprojection overlays for 6 tail frames...", flush=True)
sample_tail_indices = np.linspace(0, len(tail_reg) - 1, 6, dtype=int)
sample_tail_frames = [tail_reg[k] for k in sample_tail_indices]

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
    overlay = real_img.copy()
    
    c_info = al_cams[tf_name]
    R_cam = c_info['R']
    t_cam = c_info['t']
    
    errs = []
    for x_obs, y_obs, pid in c_info['obs']:
        if pid in al_pts:
            pt_w = al_pts[pid]['xyz']
            pt_c = R_cam @ pt_w + t_cam
            if pt_c[2] > 0.1:
                xn = pt_c[0] / pt_c[2]
                yn = pt_c[1] / pt_c[2]
                r2 = xn**2 + yn**2
                rad = 1.0 + cam_params['k1']*r2 + cam_params['k2']*(r2**2)
                xd = xn * rad + 2*cam_params['p1']*xn*yn + cam_params['p2']*(r2 + 2*xn**2)
                yd = yn * rad + cam_params['p1']*(r2 + 2*yn**2) + 2*cam_params['p2']*xn*yn
                u = cam_params['fx'] * xd + cam_params['cx']
                v = cam_params['fy'] * yd + cam_params['cy']
                
                err = math.sqrt((u - x_obs)**2 + (v - y_obs)**2)
                errs.append(err)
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
print("Saved reprojection overlays plot.", flush=True)

# Save report JSON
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
print("RESUME PIPELINE FINISHED SUCCESSFULLY!")
print("===============================================================")
