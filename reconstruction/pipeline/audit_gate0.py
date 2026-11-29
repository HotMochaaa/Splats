import os
import sys
import math
import glob
import cv2
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
DATASET_DIR = os.path.join(WORKSPACE, "undistorted")
IMAGES_DIR = os.path.join(DATASET_DIR, "images")
SPARSE_DIR = os.path.join(DATASET_DIR, "sparse", "0")
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("="*80)
print("GATE 0 AUDIT - DATASET INTEGRITY & GEOMETRIC VERIFICATION")
print(f"Dataset Folder: {DATASET_DIR}")
print("="*80)

# -------------------------------------------------------------
# GATE 0.a: Verify image names, count, and camera intrinsics
# -------------------------------------------------------------
print("\n--- [GATE 0.a] Images & Intrinsics Verification ---")
img_files = sorted([f for f in os.listdir(IMAGES_DIR) if f.lower().endswith(('.jpg', '.jpeg', '.png'))])
print(f"Total images on disk in images/: {len(img_files)}")

# Check image size on disk
sample_img = cv2.imread(os.path.join(IMAGES_DIR, img_files[0]))
h_actual, w_actual = sample_img.shape[:2]
print(f"Sample image ({img_files[0]}) actual dimensions: {w_actual} x {h_actual}")

# Read cameras.txt
cam_txt = os.path.join(SPARSE_DIR, "cameras.txt")
with open(cam_txt, "r") as f:
    cam_lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
print(f"cameras.txt contents: {cam_lines}")
cam_parts = cam_lines[0].split()
cam_id, cam_model, cam_w, cam_h = int(cam_parts[0]), cam_parts[1], int(cam_parts[2]), int(cam_parts[3])
fx, fy, cx, cy = float(cam_parts[4]), float(cam_parts[5]), float(cam_parts[6]), float(cam_parts[7])

print(f"Camera Model: {cam_model} (PINHOLE: {cam_model == 'PINHOLE'})")
print(f"Intrinsics size: {cam_w} x {cam_h} | Matches Disk Image: {cam_w == w_actual and cam_h == h_actual}")
print(f"fx={fx:.3f}, fy={fy:.3f}, cx={cx:.1f}, cy={cy:.1f}")

# Read images.txt
images_txt_path = os.path.join(SPARSE_DIR, "images.txt")
images_data = {}
with open(images_txt_path, "r") as f:
    lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]

for i in range(0, len(lines), 2):
    meta = lines[i].split()
    image_id = int(meta[0])
    qw, qx, qy, qz = float(meta[1]), float(meta[2]), float(meta[3]), float(meta[4])
    tx, ty, tz = float(meta[5]), float(meta[6]), float(meta[7])
    cam_id_ref = int(meta[8])
    img_name = meta[9]

    pts2d_raw = lines[i+1].split()
    pts2d = []
    p3d_ids = []
    for k in range(0, len(pts2d_raw), 3):
        pts2d.append((float(pts2d_raw[k]), float(pts2d_raw[k+1])))
        p3d_ids.append(int(pts2d_raw[k+2]))

    images_data[image_id] = {
        "id": image_id, "name": img_name,
        "q": (qw, qx, qy, qz), "t": (tx, ty, tz),
        "pts2d": np.array(pts2d, dtype=np.float64),
        "p3d_ids": np.array(p3d_ids, dtype=np.int64)
    }

print(f"Images registered in images.txt: {len(images_data)}")
txt_names = set(v["name"] for v in images_data.values())
disk_names = set(img_files)
missing_in_txt = disk_names - txt_names
missing_on_disk = txt_names - disk_names
print(f"Images in images/ missing in images.txt: {len(missing_in_txt)}")
print(f"Images in images.txt missing on disk: {len(missing_on_disk)}")
print(f"1:1 Exact Match: {len(missing_in_txt) == 0 and len(missing_on_disk) == 0 and len(images_data) == 749}")

# -------------------------------------------------------------
# Read points3D.txt
# -------------------------------------------------------------
points3d_txt_path = os.path.join(SPARSE_DIR, "points3D.txt")
points3d = {}
with open(points3d_txt_path, "r") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p_parts = line.split()
        pid = int(p_parts[0])
        px, py, pz = float(p_parts[1]), float(p_parts[2]), float(p_parts[3])
        r, g, b = int(p_parts[4]), int(p_parts[5]), int(p_parts[6])
        err = float(p_parts[7])
        points3d[pid] = {
            "xyz": np.array([px, py, pz], dtype=np.float64),
            "rgb": (r, g, b),
            "err": err
        }
print(f"Total 3D Points in points3D.txt: {len(points3d)}")

# -------------------------------------------------------------
# GATE 0.b: Reprojection & Floor Alignment Verification
# -------------------------------------------------------------
print("\n--- [GATE 0.b] Reprojection & Floor Alignment Verification ---")

def qvec2rotmat(qvec):
    w, x, y, z = qvec
    return np.array([
        [1 - 2 * y**2 - 2 * z**2, 2 * x * y - 2 * z * w, 2 * x * z + 2 * y * w],
        [2 * x * y + 2 * z * w, 1 - 2 * x**2 - 2 * z**2, 2 * y * z - 2 * x * w],
        [2 * x * z - 2 * y * w, 2 * y * z + 2 * x * w, 1 - 2 * x**2 - 2 * y**2]
    ])

# Check floor plane levelness: lowest Y of camera trajectory and points
cam_centers = []
for iid in sorted(images_data.keys()):
    img = images_data[iid]
    R = qvec2rotmat(img["q"])
    t = np.array(img["t"])
    C = -R.T @ t
    cam_centers.append(C)
cam_centers = np.array(cam_centers)

p_xyz = np.array([p["xyz"] for p in points3d.values()])
print(f"Points3D Y bounds: [{p_xyz[:, 1].min():.3f}, {p_xyz[:, 1].max():.3f}] (Floor should be at Y ~ 0.0)")
print(f"Camera Y bounds: [{cam_centers[:, 1].min():.3f}, {cam_centers[:, 1].max():.3f}] (Eye level ~ 1.2 - 1.4 units)")

# Reprojection error computation across all images
per_image_errors = {}
all_errors = []

for iid, img in images_data.items():
    valid_mask = img["p3d_ids"] != -1
    valid_p3d_ids = img["p3d_ids"][valid_mask]
    pts2d = img["pts2d"][valid_mask]

    R = qvec2rotmat(img["q"])
    t = np.array(img["t"])

    errs = []
    for (u, v), pid in zip(pts2d, valid_p3d_ids):
        if pid in points3d:
            X = points3d[pid]["xyz"]
            X_cam = R @ X + t
            if X_cam[2] > 1e-4:
                u_proj = fx * (X_cam[0] / X_cam[2]) + cx
                v_proj = fy * (X_cam[1] / X_cam[2]) + cy
                e = math.sqrt((u - u_proj)**2 + (v - v_proj)**2)
                errs.append(e)
                all_errors.append(e)

    if errs:
        per_image_errors[iid] = {
            "name": img["name"],
            "mean": float(np.mean(errs)),
            "median": float(np.median(errs)),
            "count": len(errs)
        }

all_errors = np.array(all_errors)
print(f"Global Reprojection Error: Mean = {np.mean(all_errors):.3f} px | Median = {np.median(all_errors):.3f} px | 95th Percentile = {np.percentile(all_errors, 95):.3f} px")

# Sort worst 10 images
sorted_by_err = sorted(per_image_errors.items(), key=lambda x: x[1]["mean"], reverse=True)
print("\nWorst 10 Images by Mean Reprojection Error:")
for iid, stats in sorted_by_err[:10]:
    print(f"  ID {iid:4d} ({stats['name']}): Mean Error = {stats['mean']:.3f} px | Median = {stats['median']:.3f} px | Points = {stats['count']}")

# Project and save 6 overlay images (entrance, corridor, turn, lobby, window, balcony)
target_fids = ["v1_0011.jpg", "v1_0051.jpg", "v1_0101.jpg", "v2_0051.jpg", "v2_0151.jpg", "v2_0351.jpg"]
name_to_iid = {v["name"]: k for k, v in images_data.items()}

for tfid in target_fids:
    if tfid not in name_to_iid:
        continue
    iid = name_to_iid[tfid]
    img_entry = images_data[iid]
    raw_img = cv2.imread(os.path.join(IMAGES_DIR, tfid))
    h, w = raw_img.shape[:2]

    R = qvec2rotmat(img_entry["q"])
    t = np.array(img_entry["t"])

    # Draw ground truth 2D keypoints in green, projected 3D points in red
    overlay = raw_img.copy()
    valid_mask = img_entry["p3d_ids"] != -1
    valid_p3d_ids = img_entry["p3d_ids"][valid_mask]
    pts2d = img_entry["pts2d"][valid_mask]

    for (u, v), pid in zip(pts2d, valid_p3d_ids):
        if pid in points3d:
            X = points3d[pid]["xyz"]
            X_cam = R @ X + t
            if X_cam[2] > 1e-4:
                u_proj = int(round(fx * (X_cam[0] / X_cam[2]) + cx))
                v_proj = int(round(fy * (X_cam[1] / X_cam[2]) + cy))
                u_gt = int(round(u))
                v_gt = int(round(v))
                if 0 <= u_proj < w and 0 <= v_proj < h:
                    cv2.circle(overlay, (u_gt, v_gt), 3, (0, 255, 0), -1)      # Green: GT 2D feature
                    cv2.circle(overlay, (u_proj, v_proj), 2, (0, 0, 255), -1)  # Red: Projected 3D point
                    if abs(u_gt - u_proj) + abs(v_gt - v_proj) > 2:
                        cv2.line(overlay, (u_gt, v_gt), (u_proj, v_proj), (0, 255, 255), 1)

    mean_e = per_image_errors[iid]["mean"]
    med_e = per_image_errors[iid]["median"]
    cv2.putText(overlay, f"{tfid} | Reproj Mean: {mean_e:.2f}px Med: {med_e:.2f}px", (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
    cv2.putText(overlay, "Green: Detected Keypoints | Red: Projected 3D Points", (20, 80),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    out_name = f"reprojection_overlay_{tfid.replace('.jpg', '')}.png"
    out_path = os.path.join(ARTIFACT_DIR, out_name)
    cv2.imwrite(out_path, overlay)
    print(f"Saved reprojection overlay: {out_name}")

# -------------------------------------------------------------
# GATE 0.c: Camera trajectory sequence & pose jumps
# -------------------------------------------------------------
print("\n--- [GATE 0.c] Camera Sequence & Pose Jump Audit ---")
# Order images by file name sequence
sorted_images = sorted(images_data.values(), key=lambda x: x["name"])
seq_positions = []
seq_rotations = []
seq_names = []

for entry in sorted_images:
    R = qvec2rotmat(entry["q"])
    t = np.array(entry["t"])
    C = -R.T @ t
    seq_positions.append(C)
    seq_rotations.append(R)
    seq_names.append(entry["name"])

seq_positions = np.array(seq_positions)

step_distances = np.linalg.norm(seq_positions[1:] - seq_positions[:-1], axis=1)
angular_jumps_deg = []
for k in range(len(seq_rotations) - 1):
    R_rel = seq_rotations[k+1] @ seq_rotations[k].T
    trace = np.clip((np.trace(R_rel) - 1.0) / 2.0, -1.0, 1.0)
    ang_deg = math.degrees(math.acos(trace))
    angular_jumps_deg.append(ang_deg)
angular_jumps_deg = np.array(angular_jumps_deg)

print(f"Step Distances (units): Mean = {np.mean(step_distances):.3f} | Max = {np.max(step_distances):.3f} | Median = {np.median(step_distances):.3f}")
print(f"Angular Changes (deg): Mean = {np.mean(angular_jumps_deg):.2f}° | Max = {np.max(angular_jumps_deg):.2f}° | Median = {np.median(angular_jumps_deg):.2f}°")

# Flag large jumps (excluding transition between v1 and v2)
jump_indices = []
for idx, (dist, ang) in enumerate(zip(step_distances, angular_jumps_deg)):
    name1 = seq_names[idx]
    name2 = seq_names[idx+1]
    is_video_boundary = name1.startswith("v1_") and name2.startswith("v2_")
    if not is_video_boundary and (dist > 0.40 or ang > 25.0):
        jump_indices.append((idx, name1, name2, dist, ang))

print(f"Intra-video Pose Jumps Flagged (>0.40 units or >25°): {len(jump_indices)}")
for idx, n1, n2, d, a in jump_indices:
    print(f"  Jump between {n1} -> {n2}: Dist = {d:.3f} units, Angle = {a:.1f}°")

# Plot trajectory and jumps
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
ax1.plot(seq_positions[:, 0], seq_positions[:, 2], 'b.-', alpha=0.6, markersize=3, label='Camera Path')
for idx, n1, n2, d, a in jump_indices:
    ax1.plot([seq_positions[idx, 0], seq_positions[idx+1, 0]],
             [seq_positions[idx, 2], seq_positions[idx+1, 2]], 'r-', linewidth=2)
ax1.set_xlabel('X (units)')
ax1.set_ylabel('Z (units)')
ax1.set_title('Top-down Camera Trajectory (X vs Z)')
ax1.grid(True)
ax1.axis('equal')
ax1.legend()

ax2.plot(step_distances, label='Step Distance (units)')
ax2.plot(angular_jumps_deg / 100.0, label='Angular Delta (x100 deg)')
ax2.set_xlabel('Frame Index in Sequence')
ax2.set_ylabel('Delta')
ax2.set_title('Frame-to-Frame Positional & Angular Velocity')
ax2.grid(True)
ax2.legend()

traj_plot_path = os.path.join(ARTIFACT_DIR, "gate0_camera_trajectory_audit.png")
plt.tight_layout()
plt.savefig(traj_plot_path, dpi=150)
plt.close()
print(f"Saved trajectory audit plot: gate0_camera_trajectory_audit.png")

# -------------------------------------------------------------
# GATE 0.d: Image Quality, Blur Score & Exposure Audit
# -------------------------------------------------------------
print("\n--- [GATE 0.d] Blur Score & Exposure Audit ---")
blur_scores = []
brightness_vals = []
frame_times = []

for idx, fname in enumerate(sorted_images):
    fpath = os.path.join(IMAGES_DIR, fname["name"])
    img = cv2.imread(fpath)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = cv2.Laplacian(gray, cv2.CV_64F).var()
    mean_b = float(np.mean(gray))

    blur_scores.append(blur)
    brightness_vals.append(mean_b)
    frame_times.append(idx)

blur_scores = np.array(blur_scores)
brightness_vals = np.array(brightness_vals)

print(f"Blur Score (Laplacian Var): Mean = {np.mean(blur_scores):.1f} | Min = {np.min(blur_scores):.1f} | Max = {np.max(blur_scores):.1f} | 10th Percentile = {np.percentile(blur_scores, 10):.1f}")
print(f"Brightness (0-255): Mean = {np.mean(brightness_vals):.1f} | Min = {np.min(brightness_vals):.1f} | Max = {np.max(brightness_vals):.1f}")

# Check exposure jumps in log2 space (stops): delta_stops = log2(b2 / b1)
exposure_stops_delta = np.abs(np.diff(np.log2(np.clip(brightness_vals, 1.0, 255.0))))
exposure_jumps = []
for idx, d_stops in enumerate(exposure_stops_delta):
    n1 = sorted_images[idx]["name"]
    n2 = sorted_images[idx+1]["name"]
    is_video_boundary = n1.startswith("v1_") and n2.startswith("v2_")
    if not is_video_boundary and d_stops > 1.5:
        exposure_jumps.append((n1, n2, d_stops, brightness_vals[idx], brightness_vals[idx+1]))

print(f"Exposure jumps > 1.5 stops (intra-video): {len(exposure_jumps)}")
for n1, n2, stops, b1, b2 in exposure_jumps:
    print(f"  Jump between {n1} -> {n2}: {stops:.2f} stops ({b1:.1f} -> {b2:.1f})")

# Plot blur and exposure
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 8), sharex=True)
ax1.plot(frame_times, blur_scores, 'g-', alpha=0.8)
ax1.axhline(50.0, color='r', linestyle='--', label='Severe Blur Threshold (<50)')
ax1.set_ylabel('Laplacian Variance')
ax1.set_title('Image Sharpness / Blur Score per Frame')
ax1.grid(True)
ax1.legend()

ax2.plot(frame_times, brightness_vals, 'orange', alpha=0.8)
ax2.set_ylabel('Mean Luma (0-255)')
ax2.set_xlabel('Frame Index in Walkthrough')
ax2.set_title('Mean Brightness / Exposure Consistency per Frame')
ax2.grid(True)

quality_plot_path = os.path.join(ARTIFACT_DIR, "gate0_image_quality_audit.png")
plt.tight_layout()
plt.savefig(quality_plot_path, dpi=150)
plt.close()
print(f"Saved quality audit plot: gate0_image_quality_audit.png")

print("\nGATE 0 AUDIT COMPLETE.")
