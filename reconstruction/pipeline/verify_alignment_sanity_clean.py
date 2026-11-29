import os
import numpy as np

BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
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

# 1. Parse camera positions properly
cam_centers = []
cam_names = []
with open(os.path.join(ALIGNED_SPARSE, "images.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 10 and (parts[9].endswith(".jpg") or parts[9].endswith(".png")):
            qvec = np.array([float(x) for x in parts[1:5]])
            tvec = np.array([float(x) for x in parts[5:8]])
            R = qvec2rotmat(qvec)
            C = -R.T @ tvec
            cam_centers.append(C)
            cam_names.append(parts[9])

cam_centers = np.array(cam_centers, dtype=np.float64)
print(f"Total Registered Cameras in Aligned Model: {len(cam_centers)}")

cam_x = cam_centers[:, 0]
cam_y = cam_centers[:, 1]
cam_z = cam_centers[:, 2]

print("\n--- CAMERA HEIGHT (Y) SANITY CHECK ---")
print(f"  Min Height above Y=0:    {np.min(cam_y):.4f} units")
print(f"  Max Height above Y=0:    {np.max(cam_y):.4f} units")
print(f"  Mean Height:             {np.mean(cam_y):.4f} units")
print(f"  Median Height:           {np.median(cam_y):.4f} units (Expected ~1.1 - 1.5)")
print(f"  95% range (2.5% - 97.5%): [{np.percentile(cam_y, 2.5):.3f}, {np.percentile(cam_y, 97.5):.3f}] units")
print(f"  All 749 heights > 0?     {np.all(cam_y > 0)} (Strictly positive above floor Y=0)")

# 2. Parse 3D points
points = []
with open(os.path.join(ALIGNED_SPARSE, "points3D.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = line.split()
        points.append([float(p[1]), float(p[2]), float(p[3])])
points = np.array(points, dtype=np.float64)
pts_y = points[:, 1]

# Filter points in the walkthrough envelope (within 2m of camera trajectory in X and Z)
min_x, max_x = np.min(cam_x) - 1.5, np.max(cam_x) + 1.5
min_z, max_z = np.min(cam_z) - 1.5, np.max(cam_z) + 1.5
near_walk = (points[:, 0] >= min_x) & (points[:, 0] <= max_x) & (points[:, 2] >= min_z) & (points[:, 2] <= max_z)
walk_pts_y = pts_y[near_walk]

print(f"\n--- SCENE GEOMETRY (Y) BOUNDS ---")
print(f"Total Scene Points: {len(pts_y):,}")
print(f"Walkthrough Corridor Points: {len(walk_pts_y):,}")
print(f"  Floor Level (Corridor 5th percentile): {np.percentile(walk_pts_y, 5):.3f} units (Target: ~0.00)")
print(f"  Floor Level (Corridor 10th percentile): {np.percentile(walk_pts_y, 10):.3f} units")
print(f"  Ceiling Level (Corridor 90th perc):     {np.percentile(walk_pts_y, 90):.3f} units")
print(f"  Ceiling Level (Corridor 95th perc):     {np.percentile(walk_pts_y, 95):.3f} units (Expected ~2.5 - 3.2)")

# Print 3 key camera positions for viewer screenshots
# 1. Entrance (v1_0011)
idx_ent = cam_names.index("v1_0011.jpg")
c_ent = cam_centers[idx_ent]

# 2. Mid-corridor (v1_0051)
idx_mid = cam_names.index("v1_0051.jpg")
c_mid = cam_centers[idx_mid]

# 3. Off-path (e.g. corner / room / balcony gallery)
idx_off = cam_names.index("v2_0351.jpg")
c_off = cam_centers[idx_off]

print(f"\n--- 3 VIEWPOINT CAMERA POSITIONS FOR VIEWER SCREENSHOTS ---")
print(f"1. Entrance (v1_0011):     pos = [{c_ent[0]:.3f}, {c_ent[1]:.3f}, {c_ent[2]:.3f}]")
print(f"2. Mid-Corridor (v1_0051): pos = [{c_mid[0]:.3f}, {c_mid[1]:.3f}, {c_mid[2]:.3f}]")
print(f"3. Balcony Gallery (v2_0351): pos = [{c_off[0]:.3f}, {c_off[1]:.3f}, {c_off[2]:.3f}]")
