import os
import sys
import subprocess
import numpy as np

SPLAT_TRANSFORM = r"C:\Users\abhij\AppData\Roaming\npm\splat-transform.cmd"
BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
IN_PLY = os.path.join(BASE_DIR, "splats", "gate2", "export_15000.ply")
OUT_PLY = os.path.join(BASE_DIR, "splats", "gate2", "scene_gate2_aligned.ply")
OUT_KSPLAT = os.path.join(BASE_DIR, "splats", "gate2", "scene_gate2_aligned.ksplat")
VIEWER_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer"
VIEWER_KSPLAT = os.path.join(VIEWER_DIR, "public", "scenes", "13th-floor", "scene_gate2_aligned.ksplat")
CONVERT_MJS = os.path.join(VIEWER_DIR, "convert-ksplat.mjs")
NODE_BIN = r"C:\Program Files\nodejs\node.exe"

print("="*80)
print("APPLYING ALIGNMENT TO GATE 2 EXPORT_15000.PLY VIA SPLAT-TRANSFORM")
print("="*80)

# Step 1: Run splat-transform
# Rotation: rx=4.760045, ry=6.733817, rz=-109.519186
# Translation: tx=-0.480751, ty=0.900266, tz=0.180839
cmd_trans = [
    SPLAT_TRANSFORM,
    IN_PLY,
    "-r", "4.760045,6.733817,-109.519186",
    "-t", "-0.480751,0.900266,0.180839",
    OUT_PLY
]
print("Running:", " ".join(cmd_trans))
res = subprocess.run(cmd_trans, capture_output=True, text=True)
print("Exit code:", res.returncode)
if res.stdout:
    print(res.stdout)
if res.stderr:
    print(res.stderr)

if not os.path.exists(OUT_PLY):
    print("Error: OUT_PLY was not created!")
    sys.exit(1)

print(f"Created aligned PLY: {OUT_PLY} ({os.path.getsize(OUT_PLY)/(1024*1024):.1f} MB)")

# Step 2: Convert to .ksplat
print("\n" + "="*80)
print("CONVERTING ALIGNED PLY TO SCENE_GATE2_ALIGNED.KSPLAT")
print("="*80)

cmd_conv = [
    NODE_BIN,
    CONVERT_MJS,
    OUT_PLY,
    OUT_KSPLAT,
    "1", "1", "15"
]
print("Running:", " ".join(cmd_conv))
res_conv = subprocess.run(cmd_conv, capture_output=True, text=True, cwd=VIEWER_DIR)
print("Exit code:", res_conv.returncode)
if res_conv.stdout:
    print(res_conv.stdout)
if res_conv.stderr:
    print(res_conv.stderr)

# Copy to viewer public scene
import shutil
shutil.copy2(OUT_KSPLAT, VIEWER_KSPLAT)
print(f"Copied to viewer destination: {VIEWER_KSPLAT} ({os.path.getsize(VIEWER_KSPLAT)/(1024*1024):.1f} MB)")

# Step 3: Sanity-check the alignment (all 749 camera heights above Y=0)
print("\n" + "="*80)
print("SANITY CHECK: CAMERA HEIGHTS, FLOOR & CEILING BOUNDS")
print("="*80)

ALIGNED_SPARSE = os.path.join(BASE_DIR, "alignment", "model_aligned_sim3d")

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

cam_centers = []
with open(os.path.join(ALIGNED_SPARSE, "images.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        p = line.split()
        if len(p) >= 10:
            qvec = np.array([float(x) for x in p[1:5]])
            tvec = np.array([float(x) for x in p[5:8]])
            R = qvec2rotmat(qvec)
            C = -R.T @ tvec
            cam_centers.append(C)
cam_centers = np.array(cam_centers, dtype=np.float64)

cam_y = cam_centers[:, 1]
print(f"Total Registered Cameras in Aligned Model: {len(cam_y)}")
print(f"Camera Y (Heights above floor Y=0):")
print(f"  Min Height:    {np.min(cam_y):.4f} units (All positive? {np.all(cam_y > 0)})")
print(f"  Max Height:    {np.max(cam_y):.4f} units")
print(f"  Mean Height:   {np.mean(cam_y):.4f} units")
print(f"  Median Height: {np.median(cam_y):.4f} units")
print(f"  95% range:     [{np.percentile(cam_y, 2.5):.3f}, {np.percentile(cam_y, 97.5):.3f}] units")

# Check 3D points distribution in aligned model
points_y = []
with open(os.path.join(ALIGNED_SPARSE, "points3D.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        p = line.split()
        points_y.append(float(p[2]))  # Y is index 2 in points3D.txt (ID, X, Y, Z)
points_y = np.array(points_y, dtype=np.float64)

print(f"\nAligned 3D Points Y Distribution ({len(points_y):,} points):")
print(f"  Floor Level (1st percentile): {np.percentile(points_y, 1):.3f} units")
print(f"  Floor Level (5th percentile): {np.percentile(points_y, 5):.3f} units (Expect ~0.00)")
print(f"  Median Points Y:              {np.median(points_y):.3f} units")
print(f"  Ceiling Level (95th perc):    {np.percentile(points_y, 95):.3f} units (Expect ~2.5 - 3.5 units)")
print(f"  Ceiling Level (99th perc):    {np.percentile(points_y, 99):.3f} units")
