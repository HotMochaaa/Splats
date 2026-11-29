import os
import sys
import math
import subprocess
import shutil
import numpy as np

COLMAP_BIN = r"C:\tools\colmap_extracted\bin\colmap.exe"
SPLAT_TRANSFORM = r"C:\Users\abhij\AppData\Roaming\npm\splat-transform.cmd"
BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
RAW_SPARSE = os.path.join(BASE_DIR, "undistorted_raw", "sparse", "0")
ALIGNED_SPARSE = os.path.join(BASE_DIR, "alignment", "model_aligned_sim3d")
TRANS_FILE = os.path.join(BASE_DIR, "alignment", "sim3d_transform.txt")
MAT_FILE = os.path.join(BASE_DIR, "alignment", "transform_matrix.txt")

IN_PLY = os.path.join(BASE_DIR, "splats", "gate2", "export_15000.ply")
ALIGNED_PLY = os.path.join(BASE_DIR, "splats", "gate2", "scene_gate2_aligned.ply")
ALIGNED_KSPLAT = os.path.join(BASE_DIR, "splats", "gate2", "scene_gate2_aligned.ksplat")
VIEWER_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer"
VIEWER_KSPLAT = os.path.join(VIEWER_DIR, "public", "scenes", "13th-floor", "scene_gate2_aligned.ksplat")
CONVERT_MJS = os.path.join(VIEWER_DIR, "convert-ksplat.mjs")
NODE_BIN = r"C:\Program Files\nodejs\node.exe"

print("="*80)
print("BUILDING VERIFIED ALIGNED GATE 2 SPLAT & SPARSE MODEL")
print("="*80)

# 1. Plane parameters from find_true_floor_plane.py
n = np.array([0.34220, -0.93878, -0.03985], dtype=np.float64)
n /= np.linalg.norm(n)
d = 1.28613

# Rotation aligning n to +Y [0, 1, 0]
target_up = np.array([0.0, 1.0, 0.0])
v = np.cross(n, target_up)
c = np.dot(n, target_up)
s = np.linalg.norm(v)

vx = np.array([
    [0, -v[2], v[1]],
    [v[2], 0, -v[0]],
    [-v[1], v[0], 0]
])
R_up = np.eye(3) + vx + (vx @ vx) * ((1.0 - c) / (s**2))

# Check normal after R_up
n_rot = R_up @ n
print(f"Normal after R_up: [{n_rot[0]:.6f}, {n_rot[1]:.6f}, {n_rot[2]:.6f}]")

# Determine corridor yaw rotation around Y axis
# Load camera centers to find corridor direction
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

cams_raw = []
cam_names = []
with open(os.path.join(RAW_SPARSE, "images.txt")) as f:
    for line in f:
        p = line.strip().split()
        if len(p) >= 10 and p[9].endswith(".jpg"):
            q = np.array([float(x) for x in p[1:5]])
            t = np.array([float(x) for x in p[5:8]])
            R = qvec2rotmat(q)
            cams_raw.append(-R.T @ t)
            cam_names.append(p[9])
cams_raw = np.array(cams_raw)

# Entrance is v1_0011, mid-corridor is v1_0051
idx_0011 = cam_names.index("v1_0011.jpg")
idx_0051 = cam_names.index("v1_0051.jpg")
c11 = R_up @ cams_raw[idx_0011]
c51 = R_up @ cams_raw[idx_0051]
walk_dir = c51 - c11
walk_dir[1] = 0.0  # project to horizontal plane
walk_dir /= np.linalg.norm(walk_dir)

# We want walk_dir to align with -Z [0, 0, -1] (walking forward into -Z)
target_dir = np.array([0.0, 0.0, -1.0])
yaw_angle = math.atan2(walk_dir[0] * target_dir[2] - walk_dir[2] * target_dir[0],
                       walk_dir[0] * target_dir[0] + walk_dir[2] * target_dir[2])
cos_y, sin_y = math.cos(yaw_angle), math.sin(yaw_angle)
R_yaw = np.array([
    [cos_y, 0, sin_y],
    [0, 1, 0],
    [-sin_y, 0, cos_y]
])

R_total = R_yaw @ R_up

# Translation
# 1. Floor point at Y=0: p0 = -d * n
p0 = -d * n
p0_trans = R_total @ p0
t_y = -p0_trans[1]

# 2. Entrance at X=0, Z=-3.0
c11_trans = R_total @ cams_raw[idx_0011]
t_x = -c11_trans[0]
t_z = -c11_trans[2] - 3.0

t_total = np.array([t_x, t_y, t_z])

print(f"Total Translation: [{t_total[0]:.4f}, {t_total[1]:.4f}, {t_total[2]:.4f}]")

# 2. Check all camera heights with R_total, t_total
aligned_cams = (R_total @ cams_raw.T).T + t_total
cam_y = aligned_cams[:, 1]
print(f"\nFinal Camera Heights above Y=0:")
print(f"  Min:    {np.min(cam_y):.4f} units (Expect ~1.1 - 1.5)")
print(f"  Max:    {np.max(cam_y):.4f} units")
print(f"  Mean:   {np.mean(cam_y):.4f} units")
print(f"  Median: {np.median(cam_y):.4f} units")
print(f"  All 749 > 0? {np.all(cam_y > 0)}")

# Check 3D points
points_raw = []
with open(os.path.join(RAW_SPARSE, "points3D.txt")) as f:
    for line in f:
        if line and not line.startswith("#"):
            p = line.split()
            points_raw.append([float(p[1]), float(p[2]), float(p[3])])
points_raw = np.array(points_raw)
aligned_pts = (R_total @ points_raw.T).T + t_total
pts_y = aligned_pts[:, 1]

# Floor and ceiling percentiles
near_walk = (aligned_pts[:, 0] >= np.min(aligned_cams[:, 0]) - 1.5) & \
            (aligned_pts[:, 0] <= np.max(aligned_cams[:, 0]) + 1.5) & \
            (aligned_pts[:, 2] >= np.min(aligned_cams[:, 2]) - 1.5) & \
            (aligned_pts[:, 2] <= np.max(aligned_cams[:, 2]) + 1.5)
walk_y = pts_y[near_walk]

print(f"\nScene Geometry Bounds:")
print(f"  Floor Level (5th percentile): {np.percentile(walk_y, 5):.3f} units (Expected ~0.00)")
print(f"  Floor Level (10th perc):      {np.percentile(walk_y, 10):.3f} units")
print(f"  Median Points Y:              {np.median(walk_y):.3f} units")
print(f"  Ceiling Level (90th perc):    {np.percentile(walk_y, 90):.3f} units")
print(f"  Ceiling Level (95th perc):    {np.percentile(walk_y, 95):.3f} units (Expected ~2.5 - 3.2)")

# 3. Convert R_total to PlayCanvas Euler angles
# Convert to quaternion (qw, qx, qy, qz)
tr = R_total[0, 0] + R_total[1, 1] + R_total[2, 2]
if tr > 0:
    S = math.sqrt(tr + 1.0) * 2
    qw = 0.25 * S
    qx = (R_total[2, 1] - R_total[1, 2]) / S
    qy = (R_total[0, 2] - R_total[2, 0]) / S
    qz = (R_total[1, 0] - R_total[0, 1]) / S
elif (R_total[0, 0] > R_total[1, 1]) and (R_total[0, 0] > R_total[2, 2]):
    S = math.sqrt(1.0 + R_total[0, 0] - R_total[1, 1] - R_total[2, 2]) * 2
    qw = (R_total[2, 1] - R_total[1, 2]) / S
    qx = 0.25 * S
    qy = (R_total[0, 1] + R_total[1, 0]) / S
    qz = (R_total[0, 2] + R_total[2, 0]) / S
elif R_total[1, 1] > R_total[2, 2]:
    S = math.sqrt(1.0 + R_total[1, 1] - R_total[0, 0] - R_total[2, 2]) * 2
    qw = (R_total[0, 2] - R_total[2, 0]) / S
    qx = (R_total[0, 1] + R_total[1, 0]) / S
    qy = 0.25 * S
    qz = (R_total[1, 2] + R_total[2, 1]) / S
else:
    S = math.sqrt(1.0 + R_total[2, 2] - R_total[0, 0] - R_total[1, 1]) * 2
    qw = (R_total[1, 0] - R_total[0, 1]) / S
    qx = (R_total[0, 2] + R_total[2, 0]) / S
    qy = (R_total[1, 2] + R_total[2, 1]) / S
    qz = 0.25 * S
q_norm = math.sqrt(qw*qw + qx*qx + qy*qy + qz*qz)
qw, qx, qy, qz = qw/q_norm, qx/q_norm, qy/q_norm, qz/q_norm

# Save Sim3d file for COLMAP: scale qw qx qy qz tx ty tz
scale = 1.0
with open(TRANS_FILE, "w") as f:
    f.write(f"{scale:.8f} {qw:.10f} {qx:.10f} {qy:.10f} {qz:.10f} {t_total[0]:.10f} {t_total[1]:.10f} {t_total[2]:.10f}\n")

# Run COLMAP model_transformer
print("\nRunning COLMAP model_transformer...")
os.makedirs(ALIGNED_SPARSE, exist_ok=True)
subprocess.run([
    COLMAP_BIN, "model_transformer",
    "--input_path", RAW_SPARSE,
    "--output_path", ALIGNED_SPARSE,
    "--transform_path", TRANS_FILE
], check=True)

# Convert COLMAP output to text
subprocess.run([
    COLMAP_BIN, "model_converter",
    "--input_path", ALIGNED_SPARSE,
    "--output_path", ALIGNED_SPARSE,
    "--output_type", "TXT"
], check=True)

# Compute PlayCanvas Euler angles via Node
node_euler_script = f"""
import {{ pathToFileURL }} from 'url';
const pcPath = 'C:\\\\Users\\\\abhij\\\\AppData\\\\Roaming\\\\npm\\\\node_modules\\\\@playcanvas\\\\splat-transform\\\\node_modules\\\\playcanvas\\\\build\\\\playcanvas.js';
await import(pathToFileURL(pcPath).href);
const pc = globalThis.pc;
const q = new pc.Quat({qx}, {qy}, {qz}, {qw});
const euler = new pc.Vec3();
q.getEulerAngles(euler);
console.log(euler.x + ',' + euler.y + ',' + euler.z);
"""
res_e = subprocess.check_output([NODE_BIN, "-e", node_euler_script], text=True).strip()
rx, ry, rz = [float(x) for x in res_e.split(",")]
print(f"\nPlayCanvas Euler Angles: -r {rx:.6f},{ry:.6f},{rz:.6f}")
print(f"PlayCanvas Translation:  -t {t_total[0]:.6f},{t_total[1]:.6f},{t_total[2]:.6f}")

# Run splat-transform
print("\nRunning splat-transform on export_15000.ply...")
subprocess.run([
    SPLAT_TRANSFORM,
    "-w",
    IN_PLY,
    "-r", f"{rx:.6f},{ry:.6f},{rz:.6f}",
    "-t", f"{t_total[0]:.6f},{t_total[1]:.6f},{t_total[2]:.6f}",
    ALIGNED_PLY
], check=True)
print(f"Created: {ALIGNED_PLY} ({os.path.getsize(ALIGNED_PLY)/(1024*1024):.1f} MB)")

# Convert to .ksplat
print("\nConverting to scene_gate2_aligned.ksplat...")
subprocess.run([
    NODE_BIN, CONVERT_MJS,
    ALIGNED_PLY, ALIGNED_KSPLAT,
    "1", "1", "15"
], check=True, cwd=VIEWER_DIR)

shutil.copy2(ALIGNED_KSPLAT, VIEWER_KSPLAT)
print(f"Deployed: {VIEWER_KSPLAT} ({os.path.getsize(VIEWER_KSPLAT)/(1024*1024):.1f} MB)")

# Print 3 viewpoint positions for screenshot capture:
print("\n--- 3 VIEWPOINT CAMERA POSITIONS FOR VIEWER SCREENSHOTS ---")
print(f"1. Entrance (v1_0011):     pos = [{aligned_cams[idx_0011,0]:.3f}, {aligned_cams[idx_0011,1]:.3f}, {aligned_cams[idx_0011,2]:.3f}]")
print(f"2. Mid-Corridor (v1_0051): pos = [{aligned_cams[idx_0051,0]:.3f}, {aligned_cams[idx_0051,1]:.3f}, {aligned_cams[idx_0051,2]:.3f}]")
idx_0351 = cam_names.index("v2_0351.jpg")
print(f"3. Balcony Gallery (v2_0351): pos = [{aligned_cams[idx_0351,0]:.3f}, {aligned_cams[idx_0351,1]:.3f}, {aligned_cams[idx_0351,2]:.3f}]")
