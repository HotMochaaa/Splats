import os
import sys
import math
import cv2
import numpy as np

DATASET_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\undistorted_raw"
IMAGES_DIR = os.path.join(DATASET_DIR, "images")
SPARSE_DIR = os.path.join(DATASET_DIR, "sparse")
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("="*80)
print("VERIFYING CLEAN UNDISTORTED DATASET (RAW SFM WITHOUT CORRUPTING TRANSFORMS)")
print("="*80)

# 1. Read cameras.txt
cam_txt = os.path.join(SPARSE_DIR, "cameras.txt")
with open(cam_txt) as f:
    cam_line = [l.strip() for l in f if not l.startswith("#") and l.strip()][0].split()
cam_id, cam_model, cam_w, cam_h = int(cam_line[0]), cam_line[1], int(cam_line[2]), int(cam_line[3])
fx, fy, cx, cy = float(cam_line[4]), float(cam_line[5]), float(cam_line[6]), float(cam_line[7])
print(f"Camera: {cam_model} {cam_w}x{cam_h} | fx={fx:.3f}, fy={fy:.3f}, cx={cx:.1f}, cy={cy:.1f}")

# 2. Read points3D.txt
points3d = {}
pts_txt = os.path.join(SPARSE_DIR, "points3D.txt")
with open(pts_txt) as f:
    for line in f:
        if line.startswith("#") or not line.strip(): continue
        tok = line.split()
        points3d[int(tok[0])] = {
            "xyz": np.array([float(tok[1]), float(tok[2]), float(tok[3])], dtype=np.float64),
            "rgb": (int(tok[4]), int(tok[5]), int(tok[6])),
            "err": float(tok[7])
        }
print(f"Loaded {len(points3d)} 3D points.")

# 3. Read images.txt
images_txt = os.path.join(SPARSE_DIR, "images.txt")
images_data = {}
with open(images_txt) as f:
    lines = [l.strip() for l in f if not l.startswith("#") and l.strip()]

for i in range(0, len(lines), 2):
    meta = lines[i].split()
    image_id = int(meta[0])
    qw, qx, qy, qz = float(meta[1]), float(meta[2]), float(meta[3]), float(meta[4])
    tx, ty, tz = float(meta[5]), float(meta[6]), float(meta[7])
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
print(f"Loaded {len(images_data)} registered images.")

def qvec2rotmat(qvec):
    w, x, y, z = qvec
    return np.array([
        [1 - 2 * y**2 - 2 * z**2, 2 * x * y - 2 * z * w, 2 * x * z + 2 * y * w],
        [2 * x * y + 2 * z * w, 1 - 2 * x**2 - 2 * z**2, 2 * y * z - 2 * x * w],
        [2 * x * z - 2 * y * w, 2 * y * z + 2 * x * w, 1 - 2 * x**2 - 2 * y**2]
    ])

# 4. Compute exact reprojection error across all images
all_errors = []
per_image_stats = {}

for iid, img in images_data.items():
    valid = img["p3d_ids"] != -1
    valid_ids = img["p3d_ids"][valid]
    pts2d = img["pts2d"][valid]

    R = qvec2rotmat(img["q"])
    t = np.array(img["t"])

    errs = []
    for (u, v), pid in zip(pts2d, valid_ids):
        if pid in points3d:
            X = points3d[pid]["xyz"]
            X_cam = R @ X + t
            if X_cam[2] > 0.001:
                u_p = fx * (X_cam[0] / X_cam[2]) + cx
                v_p = fy * (X_cam[1] / X_cam[2]) + cy
                e = math.sqrt((u_p - u)**2 + (v_p - v)**2)
                errs.append(e)
                all_errors.append(e)

    if errs:
        per_image_stats[iid] = {
            "name": img["name"],
            "mean": float(np.mean(errs)),
            "median": float(np.median(errs)),
            "p95": float(np.percentile(errs, 95)),
            "count": len(errs)
        }

all_errors = np.array(all_errors)
mean_err = float(np.mean(all_errors))
med_err = float(np.median(all_errors))
p95_err = float(np.percentile(all_errors, 95))
max_err = float(np.max(all_errors))

print(f"\n==================================================================")
print(f"CLEAN UNDISTORTED REPROJECTION BENCHMARK (Total Observations: {len(all_errors):,})")
print(f"Mean Reprojection Error:     {mean_err:.3f} px (Target < 2.5 px)")
print(f"Median Reprojection Error:   {med_err:.3f} px")
print(f"95th Percentile Error:       {p95_err:.3f} px")
print(f"Max Error:                   {max_err:.3f} px")
print(f"Passed Target (< 2.5 px):    {mean_err < 2.5}")
print(f"==================================================================")

# Worst 10 Images
sorted_worst = sorted(per_image_stats.items(), key=lambda x: x[1]["mean"], reverse=True)[:10]
print("\nWorst 10 Images by Mean Reprojection Error:")
for iid, s in sorted_worst:
    print(f"  ID {iid:4d} ({s['name']:20s}): Mean = {s['mean']:.3f} px | Median = {s['median']:.3f} px | 95th = {s['p95']:.3f} px | Pts = {s['count']}")

# 5. Render verified reprojection overlays for the 6 landmark views
target_frames = ["v1_0011.jpg", "v1_0051.jpg", "v1_0101.jpg", "v2_0051.jpg", "v2_0151.jpg", "v2_0351.jpg"]
name_to_iid = {v["name"]: k for k, v in images_data.items()}

for tf in target_frames:
    if tf not in name_to_iid: continue
    iid = name_to_iid[tf]
    img = images_data[iid]

    img_path = os.path.join(IMAGES_DIR, tf)
    raw = cv2.imread(img_path)
    h, w = raw.shape[:2]

    R = qvec2rotmat(img["q"])
    t = np.array(img["t"])

    valid = img["p3d_ids"] != -1
    valid_ids = img["p3d_ids"][valid]
    pts2d = img["pts2d"][valid]

    overlay = raw.copy()
    count_pts = 0
    for (u, v), pid in zip(pts2d, valid_ids):
        if pid in points3d:
            X = points3d[pid]["xyz"]
            X_cam = R @ X + t
            if X_cam[2] > 0.001:
                u_p = int(round(fx * (X_cam[0] / X_cam[2]) + cx))
                v_p = int(round(fy * (X_cam[1] / X_cam[2]) + cy))
                u_g = int(round(u))
                v_g = int(round(v))
                if 0 <= u_p < w and 0 <= v_p < h:
                    cv2.circle(overlay, (u_g, v_g), 4, (0, 255, 0), -1)      # Green: Ground Truth 2D
                    cv2.circle(overlay, (u_p, v_p), 2, (0, 0, 255), -1)      # Red: Projected 3D Point
                    count_pts += 1

    stats = per_image_stats[iid]
    cv2.putText(overlay, f"{tf} | Mean Reproj: {stats['mean']:.2f}px | Med: {stats['median']:.2f}px (Points: {count_pts})",
                (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
    cv2.putText(overlay, "VERIFIED CLEAN UNDISTORTED MODEL (Green: GT Keypoints, Red: Projected 3D)",
                (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

    out_name = f"verified_reproj_overlay_{tf.replace('.jpg', '')}.png"
    out_path = os.path.join(ARTIFACT_DIR, out_name)
    cv2.imwrite(out_path, overlay)
    print(f"Saved verified overlay: {out_name}")

print("\nVerification complete.")
