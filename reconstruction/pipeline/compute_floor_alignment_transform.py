import os
import sys
import numpy as np

DATASET_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\undistorted_raw"
SPARSE_DIR = os.path.join(DATASET_DIR, "sparse", "0")
OUTPUT_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\alignment"
os.makedirs(OUTPUT_DIR, exist_ok=True)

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

print("="*80)
print("COMPUTING FLOOR PLANE & RIGID ALIGNMENT TRANSFORM (SE(3), SCALE=1)")
print("="*80)

# 1. Load points3D
points = []
with open(os.path.join(SPARSE_DIR, "points3D.txt"), "r") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        points.append([float(parts[1]), float(parts[2]), float(parts[3])])
points = np.array(points, dtype=np.float64)
print(f"Loaded {len(points):,} 3D points.")

# 2. Load camera centers
cam_centers = []
with open(os.path.join(SPARSE_DIR, "images.txt"), "r") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 10:
            qvec = np.array([float(x) for x in parts[1:5]])
            tvec = np.array([float(x) for x in parts[5:8]])
            R = qvec2rotmat(qvec)
            C = -R.T @ tvec
            cam_centers.append(C)
cam_centers = np.array(cam_centers, dtype=np.float64)
print(f"Loaded {len(cam_centers):,} camera positions.")

# 3. Fit floor plane using RANSAC on points below camera trajectory
# In COLMAP raw coordinates, let's look at camera elevation distribution
median_cam = np.median(cam_centers, axis=0)
print(f"Median camera position: [{median_cam[0]:.3f}, {median_cam[1]:.3f}, {median_cam[2]:.3f}]")

# RANSAC plane fitting
best_inliers = []
best_plane = None
np.random.seed(42)
num_pts = len(points)

# Subsample candidate floor points (dense points near bottom of camera bbox)
# Filter points within bounds of trajectory
min_c = np.min(cam_centers, axis=0) - 2.0
max_c = np.max(cam_centers, axis=0) + 2.0
mask = (points[:, 0] >= min_c[0]) & (points[:, 0] <= max_c[0]) & \
       (points[:, 1] >= min_c[1]) & (points[:, 1] <= max_c[1]) & \
       (points[:, 2] >= min_c[2]) & (points[:, 2] <= max_c[2])
cand_pts = points[mask]
print(f"Candidate scene points near trajectory: {len(cand_pts):,}")

# Fit RANSAC plane
thresh = 0.04  # 4cm plane tolerance
for it in range(3000):
    idx = np.random.choice(len(cand_pts), 3, replace=False)
    p1, p2, p3 = cand_pts[idx]
    v1 = p2 - p1
    v2 = p3 - p1
    n = np.cross(v1, v2)
    norm = np.linalg.norm(n)
    if norm < 1e-6:
        continue
    n = n / norm
    d = -np.dot(n, p1)

    # Distances
    dists = np.abs(np.dot(cand_pts, n) + d)
    inliers = np.where(dists < thresh)[0]
    if len(inliers) > len(best_inliers):
        best_inliers = inliers
        best_plane = (n, d)

n, d = best_plane
# Ensure normal points UP (towards camera centers)
cam_dists = np.dot(cam_centers, n) + d
if np.median(cam_dists) < 0:
    n = -n
    d = -d
print(f"RANSAC Floor Plane: normal = [{n[0]:.4f}, {n[1]:.4f}, {n[2]:.4f}], d = {d:.4f} (Inliers: {len(best_inliers):,})")
print(f"Camera height above floor: median = {np.median(np.dot(cam_centers, n) + d):.3f} units")

# Gravity direction is opposite floor normal
gravity = -n
print(f"Gravity direction vector: [{gravity[0]:.4f}, {gravity[1]:.4f}, {gravity[2]:.4f}]")

# 4. Construct rotation matrix R aligning floor normal n with +Y [0, 1, 0]
target_up = np.array([0.0, 1.0, 0.0])
v = np.cross(n, target_up)
c = np.dot(n, target_up)
s = np.linalg.norm(v)

if s < 1e-6:
    R_align = np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
else:
    # Rodrigues formula
    vx = np.array([
        [0, -v[2], v[1]],
        [v[2], 0, -v[0]],
        [-v[1], v[0], 0]
    ])
    R_align = np.eye(3) + vx + (vx @ vx) * ((1.0 - c) / (s**2))

# Check floor normal after rotation
n_rot = R_align @ n
print(f"Rotated floor normal: [{n_rot[0]:.6f}, {n_rot[1]:.6f}, {n_rot[2]:.6f}] (Target: [0, 1, 0])")

# 5. Translation: set floor plane to Y = 0
# Point on floor plane: p0 = -d * n
p0 = -d * n
p0_rot = R_align @ p0
# We want p0_rot + t to have Y = 0
t_y = -p0_rot[1]

# Center the corridor entrance (v1_0011) at X=0, Z=-3.0
c_v1_0011 = cam_centers[10]  # approximate entrance
c_rot = R_align @ c_v1_0011
t_x = -c_rot[0]
t_z = -c_rot[2] - 3.0

t_vec = np.array([t_x, t_y, t_z])
print(f"Translation vector: [{t_vec[0]:.4f}, {t_vec[1]:.4f}, {t_vec[2]:.4f}]")

# 6. Assemble 4x4 matrix
# colmap model_transformer format: 4 rows of 4 numbers
T_4x4 = np.eye(4, dtype=np.float64)
T_4x4[:3, :3] = R_align
T_4x4[:3, 3] = t_vec

mat_path = os.path.join(OUTPUT_DIR, "transform_matrix.txt")
with open(mat_path, "w") as f:
    for row in T_4x4:
        f.write(" ".join(f"{x:.10f}" for x in row) + "\n")

print(f"\nSaved 4x4 transformation matrix to: {mat_path}")
print("Matrix contents:")
for r in T_4x4:
    print("  " + "  ".join(f"{x:12.6f}" for x in r))

# Verify pure SE(3) properties:
det = np.linalg.det(R_align)
ortho_err = np.max(np.abs(R_align @ R_align.T - np.eye(3)))
print(f"\nVerification of SE(3) properties:")
print(f"  det(R) = {det:.8f} (Must be exactly +1.0)")
print(f"  Max orthogonality error: {ortho_err:.2e} (Must be ~0)")
print(f"  Scale: 1.000000 (preserved)")
