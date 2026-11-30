import os
import sys
import time
import math
import shutil
import subprocess
import json
import cv2
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

COLMAP_BIN = r"C:\tools\colmap_extracted\bin\colmap.exe"
EXTENDED_WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended"
RAW_MODEL_DIR = os.path.join(EXTENDED_WORKSPACE, "sparse", "extended")
IMAGES_DIR = os.path.join(EXTENDED_WORKSPACE, "images")
UNDIST_DIR = os.path.join(EXTENDED_WORKSPACE, "undistorted")
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

os.makedirs(UNDIST_DIR, exist_ok=True)

print("="*80)
print("STEP 1: RUNNING COLMAP IMAGE_UNDISTORTER ON RAW EXTENDED MODEL")
print("="*80)

cmd_undist = [
    COLMAP_BIN, "image_undistorter",
    "--image_path", IMAGES_DIR,
    "--input_path", RAW_MODEL_DIR,
    "--output_path", UNDIST_DIR,
    "--output_type", "COLMAP",
    "--max_image_size", "-1"
]
print("Running:", " ".join(cmd_undist), flush=True)
t0 = time.time()
res = subprocess.run(cmd_undist, capture_output=True, text=True)
print(f"Image undistorter completed in {time.time() - t0:.1f}s. Return code: {res.returncode}")
if res.returncode != 0:
    print("Stderr:", res.stderr)
    sys.exit(1)

# Convert undistorted model to text format
undist_sparse = os.path.join(UNDIST_DIR, "sparse")
cmd_conv = [
    COLMAP_BIN, "model_converter",
    "--input_path", undist_sparse,
    "--output_path", undist_sparse,
    "--output_type", "TXT"
]
subprocess.run(cmd_conv, capture_output=True, text=True)

print("\nVerifying files in undistorted/sparse:", os.listdir(undist_sparse))

# Parse undistorted camera and model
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

# Read cameras.txt
cam_params = None
with open(os.path.join(undist_sparse, "cameras.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        p = line.split()
        cam_params = {
            'id': int(p[0]),
            'model': p[1],
            'w': int(p[2]),
            'h': int(p[3]),
            'fx': float(p[4]),
            'fy': float(p[5]),
            'cx': float(p[6]),
            'cy': float(p[7])
        }
        break

print(f"Undistorted Camera: {cam_params['model']} {cam_params['w']}x{cam_params['h']} | fx={cam_params['fx']:.2f}, fy={cam_params['fy']:.2f}, cx={cam_params['cx']:.1f}, cy={cam_params['cy']:.1f}")

# Read points3D.txt
points3d = {}
with open(os.path.join(undist_sparse, "points3D.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        p = line.split()
        pid = int(p[0])
        xyz = np.array([float(p[1]), float(p[2]), float(p[3])])
        points3d[pid] = xyz

print(f"Loaded {len(points3d)} undistorted 3D points.")

# Read images.txt
images_data = {}
with open(os.path.join(undist_sparse, "images.txt")) as f:
    lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]

for i in range(0, len(lines), 2):
    p = lines[i].split()
    iid = int(p[0])
    qvec = np.array([float(x) for x in p[1:5]])
    tvec = np.array([float(x) for x in p[5:8]])
    name = p[9]
    R = qvec2rotmat(qvec)
    
    pts2d = lines[i+1].split()
    obs = []
    for k in range(0, len(pts2d), 3):
        x = float(pts2d[k])
        y = float(pts2d[k+1])
        pid = int(pts2d[k+2])
        if pid != -1:
            obs.append((x, y, pid))
    images_data[name] = {'id': iid, 'R': R, 't': tvec, 'obs': obs}

print(f"Loaded {len(images_data)} registered images in undistorted model.")

# Select 4 frames: 2 base, 2 tail
target_frames = ["v1_0011.jpg", "v2_0051.jpg", "v2_tail_0050.jpg", "v2_tail_0120.jpg"]
for f in target_frames:
    if f not in images_data:
        raise RuntimeError(f"Target frame {f} not found in undistorted model!")

print("\n--- EVALUATING REPROJECTIONS ON 4 UNDISTORTED FRAMES ---")
fig, axes = plt.subplots(2, 2, figsize=(16, 11))
axes = axes.flatten()

all_frame_errors = []
per_frame_stats = {}

undist_images_dir = os.path.join(UNDIST_DIR, "images")

for idx, fname in enumerate(target_frames):
    ax = axes[idx]
    img_path = os.path.join(undist_images_dir, fname)
    real_img = cv2.imread(img_path)
    overlay = real_img.copy()
    
    idata = images_data[fname]
    R = idata['R']
    t = idata['t']
    
    errs = []
    for x_obs, y_obs, pid in idata['obs']:
        if pid in points3d:
            pt_w = points3d[pid]
            pt_c = R @ pt_w + t
            if pt_c[2] > 0.05:
                # PINHOLE projection
                u = cam_params['fx'] * (pt_c[0] / pt_c[2]) + cam_params['cx']
                v = cam_params['fy'] * (pt_c[1] / pt_c[2]) + cam_params['cy']
                err = math.sqrt((u - x_obs)**2 + (v - y_obs)**2)
                errs.append(err)
                all_frame_errors.append(err)
                
                # Draw observed (green circle) and reprojected (red dot)
                cv2.circle(overlay, (int(round(x_obs)), int(round(y_obs))), 4, (0, 255, 0), 1)
                cv2.circle(overlay, (int(round(u)), int(round(v))), 2, (0, 0, 255), -1)
                
    mean_e = np.mean(errs) if errs else 0.0
    median_e = np.median(errs) if errs else 0.0
    f_type = "Base Frame" if "tail" not in fname else "Tail Frame"
    per_frame_stats[fname] = {'type': f_type, 'obs': len(errs), 'mean_err_px': mean_e, 'median_err_px': median_e}
    print(f"  [{f_type}] {fname:18s}: {len(errs):4d} obs | Mean Error = {mean_e:.3f} px | Median = {median_e:.3f} px")
    
    overlay_rgb = cv2.cvtColor(overlay, cv2.COLOR_BGR2RGB)
    ax.imshow(overlay_rgb)
    ax.set_title(f"[{f_type}] {fname}\nObs: {len(errs)} pts | Mean Error: {mean_e:.2f} px", fontsize=11, fontweight='bold')
    ax.axis('off')

overall_mean = np.mean(all_frame_errors)
overall_median = np.median(all_frame_errors)
print(f"\nOVERALL REPROJECTION ERROR (4 Frames): Mean = {overall_mean:.3f} px (Target: < 2.5 px)")
print(f"Median Error: {overall_median:.3f} px")

if overall_mean >= 2.5:
    raise RuntimeError(f"Reprojection error verification FAILED: Mean {overall_mean:.3f} px >= 2.5 px!")

plt.suptitle(f"Undistorted PINHOLE SfM Reprojection Overlays (Mean Error: {overall_mean:.2f} px < 2.5 px PASS)\nGreen: Observed 2D Point, Red: Reprojected 3D Point", fontsize=13, fontweight='bold')
plt.tight_layout()
reproj_path = os.path.join(UNDIST_DIR, "undistorted_reproj_overlays.png")
plt.savefig(reproj_path, dpi=160, bbox_inches='tight')
plt.close()
shutil.copy2(reproj_path, os.path.join(ARTIFACT_DIR, "undistorted_reproj_overlays.png"))
print("Saved undistorted reprojection overlays plot.")

# Save status JSON
with open(os.path.join(UNDIST_DIR, "undistort_report.json"), "w") as f:
    json.dump({
        'status': 'PASS',
        'overall_mean_px': overall_mean,
        'overall_median_px': overall_median,
        'camera': cam_params,
        'total_images': len(images_data),
        'total_points': len(points3d),
        'frame_stats': per_frame_stats
    }, f, indent=2)

print("\nSTEP 1 COMPLETED AND VERIFIED SUCCESSFULLY!")
