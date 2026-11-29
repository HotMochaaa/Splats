import os
import numpy as np

BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
RAW_SPARSE = os.path.join(BASE_DIR, "undistorted_raw", "sparse", "0")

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

cams = []
cam_downs = []
with open(os.path.join(RAW_SPARSE, "images.txt")) as f:
    for line in f:
        p = line.strip().split()
        if len(p) >= 10 and p[9].endswith(".jpg"):
            q = np.array([float(x) for x in p[1:5]])
            t = np.array([float(x) for x in p[5:8]])
            R = qvec2rotmat(q)
            C = -R.T @ t
            cams.append(C)
            cam_downs.append(R.T @ np.array([0.0, 1.0, 0.0]))

cams = np.array(cams)
cam_downs = np.array(cam_downs)

# Gravity is average camera down vector
gravity = np.mean(cam_downs, axis=0)
gravity /= np.linalg.norm(gravity)
up_vector = -gravity

print(f"Gravity:   [{gravity[0]:.5f}, {gravity[1]:.5f}, {gravity[2]:.5f}]")
print(f"World UP:  [{up_vector[0]:.5f}, {up_vector[1]:.5f}, {up_vector[2]:.5f}]")

# Load 3D points
points = []
with open(os.path.join(RAW_SPARSE, "points3D.txt")) as f:
    for line in f:
        if line and not line.startswith("#"):
            p = line.split()
            points.append([float(p[1]), float(p[2]), float(p[3])])
points = np.array(points)

# Project cameras and points onto UP vector
cam_h = cams @ up_vector
pts_h = points @ up_vector

median_cam_h = np.median(cam_h)
print(f"Cameras height projection on UP: min={np.min(cam_h):.3f}, median={median_cam_h:.3f}, max={np.max(cam_h):.3f}")

# Filter points within camera walkthrough envelope
# Look at points below cameras: h in [median_cam_h - 2.5, median_cam_h - 0.5]
floor_cand = pts_h[(pts_h >= median_cam_h - 2.0) & (pts_h <= median_cam_h - 0.5)]

# Find the floor plane peak in histogram
counts, bin_edges = np.histogram(floor_cand, bins=150)
peak_idx = np.argmax(counts)
floor_h = 0.5 * (bin_edges[peak_idx] + bin_edges[peak_idx + 1])
print(f"Floor height along UP axis: {floor_h:.4f} units (Histogram peak with {counts[peak_idx]} points)")

# Camera heights above floor:
rel_cam_h = cam_h - floor_h
print(f"\nCamera heights relative to floor:")
print(f"  Min:    {np.min(rel_cam_h):.3f} units")
print(f"  Max:    {np.max(rel_cam_h):.3f} units")
print(f"  Mean:   {np.mean(rel_cam_h):.3f} units")
print(f"  Median: {np.median(rel_cam_h):.3f} units (Expect ~1.1 - 1.5 units)")
print(f"  All positive? {np.all(rel_cam_h > 0)}")

# Refine floor plane with RANSAC constrained to be near up_vector (within 5 degrees)
floor_pts = points[(pts_h >= floor_h - 0.15) & (pts_h <= floor_h + 0.15)]
print(f"Floor points for refinement: {len(floor_pts):,}")

best_inliers = []
best_plane = None
np.random.seed(42)
for _ in range(5000):
    idx = np.random.choice(len(floor_pts), 3, replace=False)
    p1, p2, p3 = floor_pts[idx]
    v1 = p2 - p1
    v2 = p3 - p1
    n = np.cross(v1, v2)
    norm = np.linalg.norm(n)
    if norm < 1e-6: continue
    n /= norm
    if np.dot(n, up_vector) < 0.95:  # must be within ~18 deg of gravity UP
        continue
    d = -np.dot(n, p1)
    dists = np.abs(np.dot(floor_pts, n) + d)
    inl = np.where(dists < 0.03)[0]
    if len(inl) > len(best_inliers):
        best_inliers = inl
        best_plane = (n, d)

n_refined, d_refined = best_plane
print(f"\nRefined Floor Plane: normal = [{n_refined[0]:.5f}, {n_refined[1]:.5f}, {n_refined[2]:.5f}], d = {d_refined:.5f} (Inliers: {len(best_inliers):,})")

# Final verification of refined plane
cams_above_floor = np.dot(cams, n_refined) + d_refined
print(f"Final Camera Heights above Refined Floor Plane:")
print(f"  Min:    {np.min(cams_above_floor):.3f} units")
print(f"  Max:    {np.max(cams_above_floor):.3f} units")
print(f"  Mean:   {np.mean(cams_above_floor):.3f} units")
print(f"  Median: {np.median(cams_above_floor):.3f} units")
print(f"  All 749 > 0? {np.all(cams_above_floor > 0)}")
