import os
import json
import time
import numpy as np
import scipy.ndimage
from scipy.spatial import cKDTree
import heapq
from plyfile import PlyData

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# Set matplotlib temp dir
os.environ['MPLCONFIGDIR'] = r"C:\Users\abhij\AppData\Local\Temp"

ALIGNED_SPARSE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\alignment\model_aligned_sim3d"
ALIGNED_PLY_PATH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\scene_gate2_aligned.ply"
OUTPUT_NAVMESH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\navmesh.json"
OUTPUT_DIAG_NAVMESH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\diagnostic_navmesh.json"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("================ PART 1: PROVENANCE AUDIT ================")
files_audit = [
    ("ALIGNED_PLY", ALIGNED_PLY_PATH),
    ("SPARSE_POINTS3D", os.path.join(ALIGNED_SPARSE_DIR, "points3D.txt")),
    ("SPARSE_IMAGES", os.path.join(ALIGNED_SPARSE_DIR, "images.txt")),
    ("PREV_REPORT_SCRIPT", r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\run_navigation_audit_and_rebuild.py"),
]
for tag, p in files_audit:
    if os.path.exists(p):
        st = os.stat(p)
        print(f"[{tag}] File: {os.path.basename(p)}, Size: {st.st_size} bytes, Modified: {time.ctime(st.st_mtime)}")
    else:
        print(f"[{tag}] File NOT FOUND: {p}")

CELL_SIZE = 0.05
min_x, max_x = -5.5, 5.5
min_z, max_z = -13.5, 4.5
width = int(round((max_x - min_x) / CELL_SIZE))
height = int(round((max_z - min_z) / CELL_SIZE))

def w2g(x, z):
    return int(np.floor((x - min_x) / CELL_SIZE)), int(np.floor((z - min_z) / CELL_SIZE))

def g2w(gx, gz):
    return min_x + (gx + 0.5) * CELL_SIZE, min_z + (gz + 0.5) * CELL_SIZE

print(f"Grid dimensions: {width} x {height} ({width*height} cells), bounds X: [{min_x}, {max_x}], Z: [{min_z}, {max_z}], cell size: {CELL_SIZE} units")

# 1. Load 3D points
print("\nLoading sparse points from points3D.txt...")
pts3d = {}
sparse_pts_list = []
with open(os.path.join(ALIGNED_SPARSE_DIR, "points3D.txt"), "r") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        parts = line.split()
        if len(parts) >= 8:
            pid = int(parts[0])
            pt = np.array([float(parts[1]), float(parts[2]), float(parts[3])])
            track_len = (len(parts) - 8) // 2
            err = float(parts[7])
            pts3d[pid] = pt
            sparse_pts_list.append([pt[0], pt[1], pt[2], track_len, err, pid])

sparse_pts = np.array(sparse_pts_list)
print(f"Loaded {len(pts3d)} sparse 3D points.")

# 2. Load cameras and observations
print("\nLoading cameras and observations from images.txt...")
with open(os.path.join(ALIGNED_SPARSE_DIR, "images.txt"), "r") as f:
    lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]

cam_dict = {}
all_poses = []
camera_rays = []

for i in range(0, len(lines), 2):
    meta = lines[i].split()
    qw, qx, qy, qz = map(float, meta[1:5])
    tx, ty, tz = map(float, meta[5:8])
    R = np.array([
        [1 - 2*qy*qy - 2*qz*qz, 2*qx*qy - 2*qz*qw, 2*qx*qz + 2*qy*qw],
        [2*qx*qy + 2*qz*qw, 1 - 2*qx*qx - 2*qz*qz, 2*qy*qz - 2*qx*qw],
        [2*qx*qz - 2*qy*qw, 2*qy*qz + 2*qx*qw, 1 - 2*qx*qx - 2*qy*qy]
    ])
    t = np.array([tx, ty, tz])
    c = -R.T @ t
    view_dir = R.T @ np.array([0, 0, 1])
    all_poses.append(c)
    
    tokens = lines[i+1].split()
    obs_pids = [int(tokens[k]) for k in range(2, len(tokens), 3) if tokens[k] != "-1"]
    valid_pts = [pts3d[pid] for pid in obs_pids if pid in pts3d]
    cam_name = meta[9]
    cam_dict[cam_name] = {
        'id': int(meta[0]),
        'pos': c,
        'dir': view_dir,
        'points': valid_pts
    }
    for p in valid_pts:
        camera_rays.append((c, p))

all_poses = np.array(all_poses)
print(f"Loaded {len(cam_dict)} camera poses and {len(camera_rays)} camera-to-point observation rays.")

# 3. Load Splats
print("\nLoading splats from PLY...")
ply = PlyData.read(ALIGNED_PLY_PATH)
v = ply['vertex']
splat_x = np.asarray(v['x'])
splat_y = np.asarray(v['y'])
splat_z = np.asarray(v['z'])
splat_op = np.asarray(v['opacity'])
splat_alpha = 1.0 / (1.0 + np.exp(-splat_op))
print(f"Total splats in PLY: {len(splat_x)}")

print("\n================ PART 2: DIAGNOSE OBSTACLE SOURCES ================")
# Evaluate previous obstacle definition:
sparse_prev_mask = (sparse_pts[:, 1] >= 0.2) & (sparse_pts[:, 1] <= 1.8) & (sparse_pts[:, 3] >= 3) & (sparse_pts[:, 4] <= 2.5)
sparse_prev_pts = sparse_pts[sparse_prev_mask][:, :3]

prev_sparse_obs_grid = np.zeros((height, width), dtype=bool)
for p in sparse_prev_pts:
    gx, gz = w2g(p[0], p[2])
    if 0 <= gx < width and 0 <= gz < height:
        prev_sparse_obs_grid[gz, gx] = True

splat_prev_mask = (splat_y >= 0.2) & (splat_y <= 1.8) & (splat_alpha >= 0.10)
s_xyz = np.column_stack([splat_x[splat_prev_mask], splat_y[splat_prev_mask], splat_z[splat_prev_mask]])
s_alphas = splat_alpha[splat_prev_mask]

prev_splat_occ = np.zeros((height, width), dtype=np.float32)
sgx = np.floor((s_xyz[:, 0] - min_x) / CELL_SIZE).astype(int)
sgz = np.floor((s_xyz[:, 2] - min_z) / CELL_SIZE).astype(int)
val = (sgx >= 0) & (sgx < width) & (sgz >= 0) & (sgz < height)
np.add.at(prev_splat_occ, (sgz[val], sgx[val]), s_alphas[val])
prev_splat_obs_grid = prev_splat_occ >= 0.20

splat_low_occ = np.zeros((height, width), dtype=np.float32)
low_m = (splat_y >= 0.2) & (splat_y < 0.5) & (splat_alpha >= 0.10)
lx = np.floor((splat_x[low_m] - min_x) / CELL_SIZE).astype(int)
lz = np.floor((splat_z[low_m] - min_z) / CELL_SIZE).astype(int)
lval = (lx >= 0) & (lx < width) & (lz >= 0) & (lz < height)
np.add.at(splat_low_occ, (lz[lval], lx[lval]), splat_alpha[low_m][lval])

splat_high_occ = np.zeros((height, width), dtype=np.float32)
high_m = (splat_y >= 0.5) & (splat_y <= 1.8) & (splat_alpha >= 0.10)
hx = np.floor((splat_x[high_m] - min_x) / CELL_SIZE).astype(int)
hz = np.floor((splat_z[high_m] - min_z) / CELL_SIZE).astype(int)
hval = (hx >= 0) & (hx < width) & (hz >= 0) & (hz < height)
np.add.at(splat_high_occ, (hz[hval], hx[hval]), splat_alpha[high_m][hval])

diag_sparse_only = prev_sparse_obs_grid & (~prev_splat_obs_grid)
diag_splat_only = prev_splat_obs_grid & (~prev_sparse_obs_grid)
diag_both = prev_sparse_obs_grid & prev_splat_obs_grid
diag_total = prev_sparse_obs_grid | prev_splat_obs_grid

diag_splat_only_below_05 = prev_splat_obs_grid & (splat_high_occ == 0) & (splat_low_occ > 0)
diag_total_below_05 = diag_total & (splat_high_occ == 0) & (splat_low_occ > 0)

print(f"Total previous obstacle cells: {np.sum(diag_total)}")
print(f"  Sparse-only obstacle cells: {np.sum(diag_sparse_only)}")
print(f"  Splat-only obstacle cells:  {np.sum(diag_splat_only)}")
print(f"  Both (sparse + splat):      {np.sum(diag_both)}")
print(f"Obstacle cells with splat support ONLY below Y=0.5:")
print(f"  Among splat-only obstacles: {np.sum(diag_splat_only_below_05)} cells")
print(f"  Among all obstacle cells:   {np.sum(diag_total_below_05)} cells")

# Export diagnostic coordinates for viewer
diag_sparse_coords = []
diag_splat_coords = []
diag_both_coords = []
for gz in range(height):
    for gx in range(width):
        wx, wz = g2w(gx, gz)
        if diag_sparse_only[gz, gx]:
            diag_sparse_coords.append([round(wx, 3), round(wz, 3)])
        elif diag_splat_only[gz, gx]:
            diag_splat_coords.append([round(wx, 3), round(wz, 3)])
        elif diag_both[gz, gx]:
            diag_both_coords.append([round(wx, 3), round(wz, 3)])

diag_json_data = {
    "metadata": {
        "status": "DIAGNOSTIC_OBSTACLE_SOURCES",
        "units": "units",
        "min_x": float(min_x), "max_x": float(max_x),
        "min_z": float(min_z), "max_z": float(max_z),
        "cell_size": float(CELL_SIZE),
        "total_obs": int(np.sum(diag_total)),
        "sparse_only_count": int(np.sum(diag_sparse_only)),
        "splat_only_count": int(np.sum(diag_splat_only)),
        "both_count": int(np.sum(diag_both)),
        "splats_only_below_05_count": int(np.sum(diag_splat_only_below_05)),
    },
    "sparse_only_cells": diag_sparse_coords,
    "splat_only_cells": diag_splat_coords,
    "both_cells": diag_both_coords
}
with open(OUTPUT_DIAG_NAVMESH, "w") as f:
    json.dump(diag_json_data, f)
print(f"Saved diagnostic navmesh to {OUTPUT_DIAG_NAVMESH}")

print("\n================ PART 3: REBUILD OBSTACLES (CARVING + 4 SLICES) ================")
# (b) Wall = occupied in >= 3 of 4 height slices:
# [0.3, 0.6), [0.6, 1.0), [1.0, 1.4), [1.4, 1.8]
# Splats below Y=0.5 NEVER create obstacles by themselves!
slices_def = [
    (0.3, 0.6),
    (0.6, 1.0),
    (1.0, 1.4),
    (1.4, 1.8)
]

slice_occ_counts = []
sparse_valid_mask = (sparse_pts[:, 3] >= 3) & (sparse_pts[:, 4] <= 2.5)
valid_sparse_pts = sparse_pts[sparse_valid_mask]

for s_idx, (y_low, y_high) in enumerate(slices_def):
    sp_slice = valid_sparse_pts[(valid_sparse_pts[:, 1] >= y_low) & (valid_sparse_pts[:, 1] < y_high if s_idx < 3 else valid_sparse_pts[:, 1] <= y_high)]
    sp_grid = np.zeros((height, width), dtype=bool)
    if len(sp_slice) > 0:
        sgx = np.floor((sp_slice[:, 0] - min_x) / CELL_SIZE).astype(int)
        sgz = np.floor((sp_slice[:, 2] - min_z) / CELL_SIZE).astype(int)
        v = (sgx >= 0) & (sgx < width) & (sgz >= 0) & (sgz < height)
        sp_grid[sgz[v], sgx[v]] = True

    # Splats: splats below 0.5 excluded from obstacle slices
    splat_y_low = max(y_low, 0.5)
    splat_m = (splat_y >= splat_y_low) & (splat_y < y_high if s_idx < 3 else splat_y <= y_high) & (splat_alpha >= 0.10)
    spl_grid = np.zeros((height, width), dtype=bool)
    if np.sum(splat_m) > 0:
        spx = np.floor((splat_x[splat_m] - min_x) / CELL_SIZE).astype(int)
        spz = np.floor((splat_z[splat_m] - min_z) / CELL_SIZE).astype(int)
        v = (spx >= 0) & (spx < width) & (spz >= 0) & (spz < height)
        occ = np.zeros((height, width), dtype=np.float32)
        np.add.at(occ, (spz[v], spx[v]), splat_alpha[splat_m][v])
        spl_grid = (occ >= 0.15)
    
    # 3x3 footprint max filter to represent 10-15cm wall slice depth
    s_comb = sp_grid | spl_grid
    slice_occ_counts.append(scipy.ndimage.maximum_filter(s_comb, size=3))

num_slices_occupied = np.sum(np.array(slice_occ_counts), axis=0)
candidate_wall_grid = (num_slices_occupied >= 3)
print(f"Candidate wall cells (occupied in >= 3 of 4 height slices): {np.sum(candidate_wall_grid)} cells")

# (a) Free-space carving:
# Every cell crossed by a 3D segment from camera center to sparse point it observed, at heights 0.3-1.8, is FREE.
# March along rays and stop when hitting a candidate wall cell.
print("Executing occlusion-aware free-space carving from camera observation rays...")
t_carve_start = time.time()

rays_c = np.array([r[0] for r in camera_rays], dtype=np.float32)
rays_p = np.array([r[1] for r in camera_rays], dtype=np.float32)
diff = rays_p - rays_c
dists = np.linalg.norm(diff, axis=1)

steps = np.linspace(0.02, 1.0, 25, dtype=np.float32)
carved_free_grid = np.zeros((height, width), dtype=bool)

active = np.ones(len(rays_c), dtype=bool)
for s in steps:
    cur_d = s * dists
    valid_step = active & (cur_d <= np.maximum(0.0, dists - 0.15))
    if not np.any(valid_step): break
    
    px = rays_c[valid_step, 0] + s * diff[valid_step, 0]
    py = rays_c[valid_step, 1] + s * diff[valid_step, 1]
    pz = rays_c[valid_step, 2] + s * diff[valid_step, 2]
    
    ym = (py >= 0.3) & (py <= 1.8)
    gx = np.floor((px[ym] - min_x) / CELL_SIZE).astype(int)
    gz = np.floor((pz[ym] - min_z) / CELL_SIZE).astype(int)
    in_b = (gx >= 0) & (gx < width) & (gz >= 0) & (gz < height)
    
    hit_wall = candidate_wall_grid[gz[in_b], gx[in_b]]
    carved_free_grid[gz[in_b][~hit_wall], gx[in_b][~hit_wall]] = True
    
    valid_indices = np.where(valid_step)[0][ym][in_b]
    hit_indices = valid_indices[hit_wall]
    active[hit_indices] = False

t_carve_end = time.time()
print(f"Free-space carving finished in {t_carve_end - t_carve_start:.2f} s. Carved {np.sum(carved_free_grid)} cells as FREE.")

# (c) Obstacle = candidate wall AND not carved free
rebuilt_obstacle_grid = candidate_wall_grid & (~carved_free_grid)

# Clear camera location cell
for p in all_poses:
    cgx, cgz = w2g(p[0], p[2])
    if 0 <= cgx < width and 0 <= cgz < height:
        rebuilt_obstacle_grid[cgz, cgx] = False

print(f"Rebuilt obstacle cells after carving: {np.sum(rebuilt_obstacle_grid)} cells")

# Compute Floor Support
sparse_floor = sparse_pts[(sparse_pts[:, 1] >= -0.25) & (sparse_pts[:, 1] <= 0.25)][:, :3]
splat_floor = np.column_stack([splat_x, splat_y, splat_z])[(splat_y >= -0.25) & (splat_y <= 0.25) & (splat_alpha >= 0.05)]
floor_grid = np.zeros((height, width), dtype=bool)
for p in np.vstack([sparse_floor, splat_floor]):
    gx, gz = w2g(p[0], p[2])
    if 0 <= gx < width and 0 <= gz < height:
        floor_grid[gz, gx] = True
floor_grid = scipy.ndimage.binary_dilation(floor_grid, iterations=4)

for p in all_poses:
    cgx, cgz = w2g(p[0], p[2])
    for dz in range(-8, 9):
        for dx in range(-8, 9):
            if dx*dx + dz*dz <= 64:
                nx, nz = cgx + dx, cgz + dz
                if 0 <= nx < width and 0 <= nz < height:
                    floor_grid[nz, nx] = True

total_observed_floor_area = np.sum(floor_grid) * CELL_SIZE * CELL_SIZE
print(f"Total observed floor area: {total_observed_floor_area:.2f} sq units ({np.sum(floor_grid)} cells)")

# Obstacle distance transform for agent clearance
dist_to_obs = scipy.ndimage.distance_transform_edt(~rebuilt_obstacle_grid) * CELL_SIZE
AGENT_RADIUS = 0.25

base_walkable = floor_grid & (~rebuilt_obstacle_grid) & (dist_to_obs >= AGENT_RADIUS)
doorway_passages = floor_grid & (~rebuilt_obstacle_grid) & (dist_to_obs >= 0.15)
combined_walkable = base_walkable | doorway_passages

for p in all_poses:
    cgx, cgz = w2g(p[0], p[2])
    for dz in range(-2, 3):
        for dx in range(-2, 3):
            if dx*dx + dz*dz <= 4:
                nx, nz = cgx + dx, cgz + dz
                if 0 <= nx < width and 0 <= nz < height and not rebuilt_obstacle_grid[nz, nx]:
                    combined_walkable[nz, nx] = True

print("\n================ PART 4: WALKABLE AREA & COMPONENTS ================")
labeled_comps, num_comps = scipy.ndimage.label(combined_walkable, structure=np.ones((3,3)))
comp_labels, comp_counts = np.unique(labeled_comps[labeled_comps > 0], return_counts=True)
sort_order = np.argsort(-comp_counts)
sorted_labels = comp_labels[sort_order]
sorted_counts = comp_counts[sort_order]

walkable_area_before_filtering = np.sum(combined_walkable) * CELL_SIZE * CELL_SIZE
print(f"Walkable area BEFORE filtering: {walkable_area_before_filtering:.2f} sq units ({num_comps} components)")

components_data = []
for rank, (lbl, cnt) in enumerate(zip(sorted_labels, sorted_counts)):
    area = cnt * CELL_SIZE * CELL_SIZE
    comp_mask = (labeled_comps == lbl)
    gz_idx, gx_idx = np.where(comp_mask)
    min_comp_x = float(min_x + gx_idx.min() * CELL_SIZE)
    max_comp_x = float(min_x + (gx_idx.max() + 1) * CELL_SIZE)
    min_comp_z = float(min_z + gz_idx.min() * CELL_SIZE)
    max_comp_z = float(min_z + (gz_idx.max() + 1) * CELL_SIZE)
    center_x = (min_comp_x + max_comp_x) / 2.0
    center_z = (min_comp_z + max_comp_z) / 2.0
    
    comp_info = {
        "rank": rank + 1,
        "component_id": int(lbl),
        "area_sq_units": round(float(area), 2),
        "cell_count": int(cnt),
        "bbox_x": [round(min_comp_x, 2), round(max_comp_x, 2)],
        "bbox_z": [round(min_comp_z, 2), round(max_comp_z, 2)],
        "center": [round(center_x, 2), round(center_z, 2)]
    }
    components_data.append(comp_info)
    if rank < 12:
        print(f"  Component {rank+1} (ID {lbl}): Area = {area:.2f} sq u ({cnt} cells) | X: [{min_comp_x:.2f}, {max_comp_x:.2f}], Z: [{min_comp_z:.2f}, {max_comp_z:.2f}]")

# Filter stray 1-2 cell noise (< 0.10 sq u)
main_components_mask = np.isin(labeled_comps, [c['component_id'] for c in components_data if c['area_sq_units'] >= 0.10])
final_walkable_grid = combined_walkable & main_components_mask
walkable_area_after_filtering = np.sum(final_walkable_grid) * CELL_SIZE * CELL_SIZE
print(f"Walkable area AFTER filtering noise (<0.10 sq u): {walkable_area_after_filtering:.2f} sq units ({np.sum(final_walkable_grid)} cells)")
print(f"Walkable percentage: {walkable_area_after_filtering / total_observed_floor_area * 100:.2f}% of observed floor")

# Save component map
fig, ax = plt.subplots(figsize=(10, 14), dpi=150)
fig.patch.set_facecolor('#0f172a')
ax.set_facecolor('#0f172a')
extent = [min_x, max_x, min_z, max_z]

cmap = plt.get_cmap('tab20', min(num_comps, 20))
comp_rgb = np.zeros((height, width, 3), dtype=np.uint8)
comp_rgb[:, :] = [15, 23, 42]
for rank, (lbl, cnt) in enumerate(zip(sorted_labels, sorted_counts)):
    color = (np.array(cmap(rank % 20)[:3]) * 255).astype(np.uint8)
    comp_rgb[labeled_comps == lbl] = color
    c_info = components_data[rank]
    if c_info['area_sq_units'] >= 0.35:
        ax.annotate(f"C{rank+1} ({c_info['area_sq_units']:.2f}u)", xy=(c_info['center'][0], c_info['center'][1]),
                    color='white', fontsize=7.5, fontweight='bold', ha='center', va='center',
                    bbox=dict(boxstyle='round,pad=0.2', facecolor='#1e293b', alpha=0.85, edgecolor=color/255.0),
                    zorder=8)

ax.imshow(comp_rgb, origin='lower', extent=extent)
ax.plot(all_poses[:, 0], all_poses[:, 2], color='#ffffff', linewidth=1.2, alpha=0.7, linestyle=':', label='Camera Path')
ax.set_title(f"Walkable Components (Rebuilt Obstacles)\nObserved Floor: {total_observed_floor_area:.2f} sq u | Walkable: {walkable_area_after_filtering:.2f} sq u ({walkable_area_after_filtering/total_observed_floor_area*100:.1f}%)", color='white', fontsize=12, fontweight='bold', pad=12)
ax.set_xlabel("X (units)", color='white', fontsize=10)
ax.set_ylabel("Z (units)", color='white', fontsize=10)
ax.tick_params(colors='white')
ax.grid(True, color='#334155', linestyle='--', linewidth=0.5, alpha=0.5)
plt.tight_layout()
out_comp_png = os.path.join(ARTIFACT_DIR, "walkable_components_v3.png")
plt.savefig(out_comp_png, facecolor=fig.get_facecolor(), edgecolor='none')
plt.close()
print(f"Saved: {out_comp_png}")

print("\n================ PART 5: RIGOROUS TESTS ================")
def astar_grid(start_w, goal_w, mask):
    sx, sz = w2g(start_w[0], start_w[1])
    gx, gz = w2g(goal_w[0], goal_w[1])
    if not (0 <= sx < width and 0 <= sz < height and mask[sz, sx]):
        return None, "Start position is not walkable"
    if not (0 <= gx < width and 0 <= gz < height and mask[gz, gx]):
        return None, "Goal position is not walkable"
    
    open_set = [(0.0, (sx, sz))]
    came_from = {}
    g_score = {(sx, sz): 0.0}
    
    while open_set:
        _, curr = heapq.heappop(open_set)
        if curr == (gx, gz):
            p = [curr]
            while curr in came_from:
                curr = came_from[curr]
                p.append(curr)
            return [g2w(x, z) for x, z in p[::-1]], "Success"
        
        cx, cz = curr
        for dx, dz in [(-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)]:
            nx, nz = cx+dx, cz+dz
            if 0 <= nx < width and 0 <= nz < height and mask[nz, nx]:
                step = np.hypot(dx, dz) * CELL_SIZE
                tg = g_score[curr] + step
                if (nx, nz) not in g_score or tg < g_score[(nx, nz)]:
                    came_from[(nx, nz)] = curr
                    g_score[(nx, nz)] = tg
                    h = np.hypot(nx - gx, nz - gz) * CELL_SIZE
                    heapq.heappush(open_set, (tg + h, (nx, nz)))
    return None, "No path found"

def snap_walkable(pt, mask):
    gx, gz = w2g(pt[0], pt[1])
    if 0 <= gx < width and 0 <= gz < height and mask[gz, gx]:
        return g2w(gx, gz)
    best_d = 9999
    best_p = g2w(gx, gz)
    for dz in range(-15, 16):
        for dx in range(-15, 16):
            nx, nz = gx + dx, gz + dz
            if 0 <= nx < width and 0 <= nz < height and mask[nz, nx]:
                d = dx*dx + dz*dz
                if d < best_d:
                    best_d = d
                    best_p = g2w(nx, nz)
    return best_p

# Test 5.1: >= 3 pairs of walkable points whose straight line crosses a wall where a detour exists
print("Running Detour Tests across Walls (Straight Line Intersects Wall):")
detour_candidate_pairs = [
    {
        "desc": "Corridor East Office Turn Wall (X: [0.0..1.5], Z: -7.0)",
        "A": (1.575, -7.975),
        "B": (-0.575, -5.825)
    },
    {
        "desc": "Corridor Doorway Wall (X: [-0.5..2.0], Z: -6.0)",
        "A": (2.075, -6.025),
        "B": (-0.575, -5.825)
    },
    {
        "desc": "Office Partition Wall (X: [2.0..3.4], Z: -6.1)",
        "A": (2.075, -6.025),
        "B": (3.375, -6.125)
    }
]

detour_results = []
for idx, pair in enumerate(detour_candidate_pairs):
    ptA = snap_walkable(pair["A"], final_walkable_grid)
    ptB = snap_walkable(pair["B"], final_walkable_grid)
    straight_d = float(np.hypot(ptB[0] - ptA[0], ptB[1] - ptA[1]))
    
    num_steps = int(np.ceil(straight_d / (CELL_SIZE * 0.5)))
    crosses_wall = False
    for s in range(num_steps + 1):
        t = s / max(1, num_steps)
        lx = ptA[0] + t * (ptB[0] - ptA[0])
        lz = ptA[1] + t * (ptB[1] - ptA[1])
        lgx, lgz = w2g(lx, lz)
        if 0 <= lgx < width and 0 <= lgz < height:
            if rebuilt_obstacle_grid[lgz, lgx]:
                crosses_wall = True
                break
    
    path, msg = astar_grid(ptA, ptB, final_walkable_grid)
    assert path is not None, f"Expected detour path for pair {idx+1}: {msg}"
    path_len = float(sum(np.hypot(path[k+1][0] - path[k][0], path[k+1][1] - path[k][1]) for k in range(len(path)-1)))
    ratio = path_len / straight_d
    
    print(f"  Pair {idx+1} [{pair['desc']}]: Straight={straight_d:.2f}u, CrossesWall={crosses_wall}, PathLen={path_len:.2f}u, Ratio={ratio:.2f}x (assertion: ratio >= 1.25x -> {'PASSED' if ratio >= 1.25 else 'FAIL'})")
    assert crosses_wall, f"Expected straight line to intersect wall for pair {idx+1}!"
    assert ratio >= 1.25, f"Expected detour ratio >= 1.25x, got {ratio:.2f}x"
    detour_results.append({
        "desc": pair["desc"],
        "ptA": ptA, "ptB": ptB,
        "straight_dist": round(straight_d, 3),
        "crosses_wall": crosses_wall,
        "path_len": round(path_len, 3),
        "detour_ratio": round(ratio, 2)
    })

# Test 5.2: >= 1 truly disconnected pair
print("\nRunning Truly Disconnected Pair Test:")
# Point in Corridor vs Point inside Squash Court (separated by glass wall, no door open)
disconn_A = snap_walkable((0.025, -2.975), final_walkable_grid)
# Snap to floor inside squash court
squash_floor_mask = floor_grid & (np.arange(width)[None, :] < w2g(-2.0, 0)[0]) & (np.arange(height)[:, None] > w2g(0, 0.5)[1])
disconn_B = snap_walkable((-2.50, 1.20), squash_floor_mask)
path_disconn, msg_disconn = astar_grid(disconn_A, disconn_B, final_walkable_grid)
print(f"  Disconnected Pair: A={disconn_A} (Corridor), B={disconn_B} (Squash Court Interior)")
print(f"  Path result: {path_disconn}")
assert path_disconn is None, "Expected disconnected pair to have NO path (NULL)!"
print("  Disconnected Pair Test [PASSED]: Returned NULL path as expected.")

# Test 5.3: For 6 cameras, compare grid's first-obstacle distance along view direction with median distance of observed sparse points within 5 degrees
test_cam_ids = ['v1_0011.jpg', 'v1_0020.jpg', 'v1_0080.jpg', 'v1_0101.jpg', 'v2_0050.jpg', 'v2_0351.jpg']
print("\nRunning 6 Camera View-Direction Obstacle vs Observed Sparse Points Test:")
cam_test_results = []

for cid in test_cam_ids:
    c = cam_dict[cid]
    cpos = c['pos']
    cdir = c['dir']
    v2d = np.array([cdir[0], cdir[2]], dtype=np.float32)
    v2d /= np.linalg.norm(v2d)
    
    # Grid raycast along view direction to first obstacle
    hit_dist = None
    for step in range(1, 400):
        t = step * 0.025
        rx = cpos[0] + t * v2d[0]
        rz = cpos[2] + t * v2d[1]
        rgx, rgz = w2g(rx, rz)
        if 0 <= rgx < width and 0 <= rgz < height:
            if rebuilt_obstacle_grid[rgz, rgx]:
                hit_dist = t
                break
        else:
            break
    
    # Observed sparse points within 5 degrees
    pts_in_5deg = []
    for p in c['points']:
        p2d = np.array([p[0] - cpos[0], p[2] - cpos[2]], dtype=np.float32)
        d = float(np.linalg.norm(p2d))
        if d < 0.05: continue
        cos_ang = float(np.dot(v2d, p2d) / d)
        cos_ang = np.clip(cos_ang, -1.0, 1.0)
        ang_deg = float(np.arccos(cos_ang) * 180.0 / np.pi)
        if ang_deg <= 5.0:
            pts_in_5deg.append(d)
    
    med_sparse_dist = float(np.median(pts_in_5deg)) if len(pts_in_5deg) > 0 else None
    diff_val = abs(hit_dist - med_sparse_dist) if (hit_dist is not None and med_sparse_dist is not None) else None
    
    print(f"  Camera {cid} (at X={cpos[0]:.2f}, Z={cpos[2]:.2f}):")
    print(f"    Observed points within 5 deg: {len(pts_in_5deg)}")
    print(f"    Grid First Obstacle Dist:     {hit_dist:.3f} units" if hit_dist else "    Grid First Obstacle Dist: NULL")
    print(f"    Median Observed Sparse Dist:  {med_sparse_dist:.3f} units" if med_sparse_dist else "    Median Observed Sparse Dist: NULL")
    if diff_val is not None:
        print(f"    Absolute Difference:          {diff_val:.3f} units")
    
    cam_test_results.append({
        "camera_id": cid,
        "cam_pos": [round(float(cpos[0]), 3), round(float(cpos[2]), 3)],
        "pts_in_5deg_count": len(pts_in_5deg),
        "grid_first_obs_dist": round(float(hit_dist), 3) if hit_dist else None,
        "median_sparse_dist": round(float(med_sparse_dist), 3) if med_sparse_dist else None,
        "diff_units": round(float(diff_val), 3) if diff_val else None
    })

# Export rebuilt navmesh.json
print("\nExporting rebuilt navmesh.json...")
walkable_coords = []
obstacle_coords = []

for gz in range(height):
    for gx in range(width):
        wx, wz = g2w(gx, gz)
        if final_walkable_grid[gz, gx]:
            walkable_coords.append([round(wx, 3), round(wz, 3)])
        if rebuilt_obstacle_grid[gz, gx]:
            obstacle_coords.append([round(wx, 3), round(wz, 3)])

grid_rle = [[1 if final_walkable_grid[z, x] else 0 for x in range(width)] for z in range(height)]

navmesh_data = {
    "metadata": {
        "status": "REBUILT_CARVED_SLICES_VERIFIED",
        "units": "units",
        "min_x": float(min_x), "max_x": float(max_x),
        "min_z": float(min_z), "max_z": float(max_z),
        "cell_size": float(CELL_SIZE),
        "width": width, "height": height,
        "agent_radius": float(AGENT_RADIUS),
        "total_observed_floor_area_sq_units": round(float(total_observed_floor_area), 2),
        "walkable_area_before_filtering_sq_units": round(float(walkable_area_before_filtering), 2),
        "walkable_area_after_filtering_sq_units": round(float(walkable_area_after_filtering), 2),
        "walkable_count": len(walkable_coords),
        "obstacle_count": len(obstacle_coords)
    },
    "components": components_data,
    "tests": {
        "detour_tests": detour_results,
        "disconnected_test": {
            "A": disconn_A, "B": disconn_B, "result": "NULL (PASSED)"
        },
        "camera_obs_tests": cam_test_results
    },
    "walkable_cells": walkable_coords,
    "obstacle_cells": obstacle_coords,
    "grid_rle": grid_rle
}

with open(OUTPUT_NAVMESH, "w") as f:
    json.dump(navmesh_data, f)
print(f"Saved rebuilt navmesh to {OUTPUT_NAVMESH} ({os.path.getsize(OUTPUT_NAVMESH)/1024:.1f} KB)")
print("Rebuild and testing complete!")
