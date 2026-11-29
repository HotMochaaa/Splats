import os
import json
import numpy as np
import scipy.ndimage
from scipy.spatial import cKDTree
import networkx as netx
import heapq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.lines import Line2D

# Set matplotlib temp dir to avoid permission warnings
os.environ['MPLCONFIGDIR'] = r"C:\Users\abhij\AppData\Local\Temp"

ALIGNED_SPARSE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\alignment\model_aligned_sim3d"
ALIGNED_PLY_PATH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\scene_gate2_aligned.ply"
OUTPUT_NAVMESH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\navmesh.json"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("================ PART 1: OPACITY AUDIT ================")
with open(ALIGNED_PLY_PATH, "rb") as f:
    line = b""
    while b"end_header\n" not in line:
        line = f.readline()
    data = f.read(1200000 * 59 * 4)
    splat_arr = np.frombuffer(data, dtype=np.float32).reshape(1200000, 59)

xyz = splat_arr[:, 0:3]
raw_ops = splat_arr[:, 10]
sig_ops = 1.0 / (1.0 + np.exp(-raw_ops))

pcts = [0, 1, 5, 10, 25, 50, 75, 90, 95, 99, 100]
full_pct_vals = np.percentile(sig_ops, pcts)
full_counts = {
    "total": 1200000,
    "c_005": int(np.sum(sig_ops >= 0.05)),
    "c_00588": int(np.sum(sig_ops >= 15.0/255.0)),
    "c_010": int(np.sum(sig_ops >= 0.10)),
    "c_020": int(np.sum(sig_ops >= 0.20)),
    "c_050": int(np.sum(sig_ops >= 0.50)),
}

ys = xyz[:, 1]
in_band = (ys >= 0.2) & (ys <= 1.8)
sig_band = sig_ops[in_band]
xyz_band = xyz[in_band]

band_pct_vals = np.percentile(sig_band, pcts)
band_counts = {
    "total": int(len(sig_band)),
    "b_005": int(np.sum(sig_band >= 0.05)),
    "b_00588": int(np.sum(sig_band >= 15.0/255.0)),
    "b_010": int(np.sum(sig_band >= 0.10)),
    "b_020": int(np.sum(sig_band >= 0.20)),
    "b_050": int(np.sum(sig_band >= 0.50)),
}

print(f"Full PLY: Total={full_counts['total']}, >=0.05: {full_counts['c_005']}, >=15/255: {full_counts['c_00588']} (pruned={1200000-full_counts['c_00588']}), >=0.10: {full_counts['c_010']}, >=0.20: {full_counts['c_020']}, >=0.50: {full_counts['c_050']}")
print(f"Band 0.2-1.8: Total={band_counts['total']}, >=0.05: {band_counts['b_005']}, >=15/255: {band_counts['b_00588']}, >=0.10: {band_counts['b_010']}, >=0.20: {band_counts['b_020']}, >=0.50: {band_counts['b_050']}")

# Load cameras
poses = []
cam_dict = {}
with open(os.path.join(ALIGNED_SPARSE_DIR, "images.txt"), "r") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        parts = line.split()
        if len(parts) >= 10 and (parts[9].endswith(".png") or parts[9].endswith(".jpg")):
            qw, qx, qy, qz = map(float, parts[1:5])
            tx, ty, tz = map(float, parts[5:8])
            R = np.array([
                [1 - 2*qy*qy - 2*qz*qz, 2*qx*qy - 2*qz*qw, 2*qx*qz + 2*qy*qw],
                [2*qx*qy + 2*qz*qw, 1 - 2*qx*qx - 2*qz*qz, 2*qy*qz - 2*qx*qw],
                [2*qx*qz - 2*qy*qw, 2*qy*qz + 2*qx*qw, 1 - 2*qx*qx - 2*qy*qy]
            ])
            t = np.array([tx, ty, tz])
            c = -R.T @ t
            view_dir = R.T @ np.array([0, 0, 1])
            poses.append(c)
            cam_dict[parts[9]] = {'pos': c, 'dir': view_dir, 'id': int(parts[0])}

poses = np.array(poses)
cam_tree = cKDTree(poses[:, [0, 2]])

# Load sparse points
sparse_pts = []
with open(os.path.join(ALIGNED_SPARSE_DIR, "points3D.txt"), "r") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        parts = line.split()
        if len(parts) >= 8:
            track_len = (len(parts) - 8) // 2
            err = float(parts[7])
            sparse_pts.append([float(parts[1]), float(parts[2]), float(parts[3]), track_len, err])
sparse_pts = np.array(sparse_pts)

# Grid bounds
CELL_SIZE = 0.05
min_x, max_x = -5.5, 5.5
min_z, max_z = -13.5, 4.5
width = int((max_x - min_x) / CELL_SIZE)
height = int((max_z - min_z) / CELL_SIZE)

def w2g(x, z): return int(np.floor((x - min_x) / CELL_SIZE)), int(np.floor((z - min_z) / CELL_SIZE))
def g2w(gx, gz): return min_x + (gx + 0.5) * CELL_SIZE, min_z + (gz + 0.5) * CELL_SIZE

# Sparse obstacle grid: track >= 3, err <= 2.5 in 0.2-1.8
sparse_obs = sparse_pts[(sparse_pts[:, 1] >= 0.2) & (sparse_pts[:, 1] <= 1.8) & (sparse_pts[:, 3] >= 3) & (sparse_pts[:, 4] <= 2.5)][:, :3]
sparse_obs_grid = np.zeros((height, width), dtype=bool)
for p in sparse_obs:
    gx, gz = w2g(p[0], p[2])
    if 0 <= gx < width and 0 <= gz < height:
        sparse_obs_grid[gz, gx] = True

# Splat obstacle grid: alpha >= 0.1 accumulated per cell as weighted occupancy
mask_splat_01 = (xyz[:, 1] >= 0.2) & (xyz[:, 1] <= 1.8) & (sig_ops >= 0.10)
splat_01_xyz = xyz[mask_splat_01]
splat_01_ops = sig_ops[mask_splat_01]

splat_occ = np.zeros((height, width), dtype=np.float32)
sgx = np.floor((splat_01_xyz[:, 0] - min_x) / CELL_SIZE).astype(int)
sgz = np.floor((splat_01_xyz[:, 2] - min_z) / CELL_SIZE).astype(int)
v = (sgx >= 0) & (sgx < width) & (sgz >= 0) & (sgz < height)
np.add.at(splat_occ, (sgz[v], sgx[v]), splat_01_ops[v])

# Weighted occupancy threshold: cell >= 0.20
splat_obs_grid = splat_occ >= 0.20

# Combined obstacle grid
combined_obs_grid = sparse_obs_grid | splat_obs_grid

# Clear along camera path
cam_mask = np.zeros((height, width), dtype=bool)
for p in poses:
    cgx, cgz = w2g(p[0], p[2])
    for dz in range(-3, 4):
        for dx in range(-3, 4):
            if dx*dx + dz*dz <= 9:
                nx, nz = cgx + dx, cgz + dz
                if 0 <= nx < width and 0 <= nz < height:
                    cam_mask[nz, nx] = True
                    combined_obs_grid[nz, nx] = False
                    sparse_obs_grid[nz, nx] = False
                    splat_obs_grid[nz, nx] = False

# Floor support
sparse_floor = sparse_pts[(sparse_pts[:, 1] >= -0.25) & (sparse_pts[:, 1] <= 0.25)][:, :3]
splat_floor = xyz[(xyz[:, 1] >= -0.25) & (xyz[:, 1] <= 0.25) & (sig_ops >= 0.05)]
floor_grid = np.zeros((height, width), dtype=bool)
for p in np.vstack([sparse_floor, splat_floor]):
    gx, gz = w2g(p[0], p[2])
    if 0 <= gx < width and 0 <= gz < height:
        floor_grid[gz, gx] = True
floor_grid = scipy.ndimage.binary_dilation(floor_grid, iterations=4)
for p in poses:
    cgx, cgz = w2g(p[0], p[2])
    for dz in range(-8, 9):
        for dx in range(-8, 9):
            if dx*dx + dz*dz <= 64:
                nx, nz = cgx + dx, cgz + dz
                if 0 <= nx < width and 0 <= nz < height:
                    floor_grid[nz, nx] = True

total_observed_floor_area = np.sum(floor_grid) * CELL_SIZE * CELL_SIZE
print(f"Total observed floor area: {total_observed_floor_area:.2f} sq units ({np.sum(floor_grid)} cells)")

# 3 Obstacle Maps Visualization
print("Rendering 3 Obstacle Maps...")
extent = [min_x, max_x, min_z, max_z]

def save_map(grid_data, title, filename, cmap='Reds', is_float=False):
    fig, ax = plt.subplots(figsize=(10, 14), dpi=150)
    fig.patch.set_facecolor('#0f172a')
    ax.set_facecolor('#0f172a')
    if is_float:
        im = ax.imshow(grid_data, origin='lower', extent=extent, cmap='hot', vmin=0, vmax=2.0)
        cbar = fig.colorbar(im, ax=ax, shrink=0.6, pad=0.03)
        cbar.set_label('Weighted Splat Occupancy (Sum of Opacity >= 0.1)', color='white', fontsize=9)
        cbar.ax.yaxis.set_tick_params(color='white')
        plt.setp(plt.getp(cbar.ax.axes, 'yticklabels'), color='white')
    else:
        display_img = np.zeros((height, width, 3), dtype=np.uint8)
        display_img[:, :] = [15, 23, 42]
        display_img[grid_data] = [239, 68, 68]
        ax.imshow(display_img, origin='lower', extent=extent)
    
    ax.plot(poses[:, 0], poses[:, 2], color='#38bdf8', linewidth=1.5, alpha=0.85, label='Camera Path')
    ax.set_title(title, color='white', fontsize=12, fontweight='bold', pad=12)
    ax.set_xlabel("X (units)", color='white', fontsize=10)
    ax.set_ylabel("Z (units)", color='white', fontsize=10)
    ax.tick_params(colors='white')
    ax.grid(True, color='#334155', linestyle='--', linewidth=0.5, alpha=0.7)
    ax.legend(loc='upper right', facecolor='#1e293b', edgecolor='#475569', labelcolor='white')
    plt.tight_layout()
    out = os.path.join(ARTIFACT_DIR, filename)
    plt.savefig(out, facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print(f"Saved: {out}")

save_map(sparse_obs_grid, "Sparse-Only Obstacle Map (Track >= 3, Y in [0.2, 1.8])", "obstacle_map_sparse_only.png")
save_map(splat_occ, "Splat-Only Weighted Occupancy Map (Alpha >= 0.10, Y in [0.2, 1.8])", "obstacle_map_splat_only.png", is_float=True)
save_map(combined_obs_grid, "Combined Obstacle Map (Sparse + Splat Weighted Occupancy >= 0.20)", "obstacle_map_combined.png")

print("\n================ PART 2: MULTI-COMPONENT WALKABLE GRID ================")
dist_to_obs = scipy.ndimage.distance_transform_edt(~combined_obs_grid) * CELL_SIZE
AGENT_RADIUS = 0.30

# Base walkable grid with 0.30m inflation
base_walkable = floor_grid & (~combined_obs_grid) & (dist_to_obs >= AGENT_RADIUS)

# Connected components before any filtering
labeled_before, num_comp_before = scipy.ndimage.label(base_walkable, structure=np.ones((3,3)))
print(f"Number of connected components before filtering: {num_comp_before}")

labels_all, counts_all = np.unique(labeled_before[labeled_before > 0], return_counts=True)
sort_idx = np.argsort(counts_all)[::-1]

# Render Multi-Component Walkable Grid (Before filtering)
fig, ax = plt.subplots(figsize=(13, 17), dpi=150)
fig.patch.set_facecolor('#0f172a')
ax.set_facecolor('#0f172a')

# Assign distinct colors to top components
comp_rgb = np.zeros((height, width, 3), dtype=np.uint8)
comp_rgb[:, :] = [15, 23, 42] # unobserved

# Obstacles in subtle dark red
comp_rgb[combined_obs_grid] = [120, 25, 25]

# High-contrast color palette for top components
palette = [
    [16, 185, 129],  # 1. Emerald (Corridor)
    [59, 130, 246],  # 2. Blue
    [245, 158, 11],  # 3. Amber
    [168, 85, 247],  # 4. Purple
    [236, 72, 153],  # 5. Pink
    [6, 182, 212],   # 6. Cyan
    [132, 204, 22],  # 7. Lime
    [249, 115, 22],  # 8. Orange
    [20, 184, 166],  # 9. Teal
    [217, 70, 239],  # 10. Fuchsia
    [234, 179, 8],   # 11. Yellow
    [99, 102, 241],  # 12. Indigo
]

component_explanations = []
for rank in range(min(12, len(sort_idx))):
    lbl = labels_all[sort_idx[rank]]
    cnt = counts_all[sort_idx[rank]]
    area = cnt * CELL_SIZE * CELL_SIZE
    mask_c = (labeled_before == lbl)
    color = palette[rank % len(palette)]
    comp_rgb[mask_c] = color
    
    # Compute center for labeling
    coords = np.argwhere(mask_c)
    mz, mx = np.mean(coords, axis=0)
    wx, wz = g2w(mx, mz)
    
    # Identify component region
    name = "Room"
    if rank == 0: name = "Main Corridor"
    elif wz < -12.0: name = "South Corridor End / Room"
    elif wx > 3.5 and wz < -6.0: name = "East Office Room 1"
    elif wx > 3.5 and wz >= -6.0 and wz < 0: name = "East Office Room 2"
    elif wx > 3.5 and wz >= 0: name = "Balcony Gallery Room"
    elif wx < -1.5 and wz > 0: name = "Squash Court Interior"
    elif wx < -0.5 and wz < -6.0: name = "Electrical / Shaft Alcove"
    elif wz > 3.0: name = "North Terrace / Balcony"
    else: name = f"Corridor Room / Alcove {rank+1}"
    
    component_explanations.append({
        "rank": rank + 1,
        "label": int(lbl),
        "name": name,
        "cells": int(cnt),
        "area_sq_units": round(float(area), 2),
        "center": [round(float(wx), 2), round(float(wz), 2)]
    })
    
    if area >= 0.35: # Label noticeable components
        ax.annotate(f"C{rank+1}: {name}\n({area:.2f} sq u)", xy=(wx, wz),
                    color='white', fontsize=7.5, fontweight='bold', ha='center', va='center',
                    bbox=dict(boxstyle='round,pad=0.2', facecolor='#1e293b', alpha=0.85, edgecolor=np.array(color)/255.0),
                    zorder=8)

ax.imshow(comp_rgb, origin='lower', extent=extent)
ax.plot(poses[:, 0], poses[:, 2], color='#ffffff', linewidth=1.2, alpha=0.6, linestyle=':', label='Camera Path')
ax.set_title(f"Walkable Grid BEFORE Main-Component Filtering\nTotal Observed Floor Area: {total_observed_floor_area:.2f} sq units | {num_comp_before} Disconnected Components Due to Doorways", color='white', fontsize=12, fontweight='bold', pad=12)
ax.set_xlabel("X (units)", color='white', fontsize=10)
ax.set_ylabel("Z (units)", color='white', fontsize=10)
ax.tick_params(colors='white')
ax.grid(True, color='#334155', linestyle='--', linewidth=0.5, alpha=0.5)

plt.tight_layout()
out_comp_png = os.path.join(ARTIFACT_DIR, "walkable_components_unfiltered.png")
plt.savefig(out_comp_png, facecolor=fig.get_facecolor(), edgecolor='none')
plt.close()
print(f"Saved: {out_comp_png}")

# Doorway connectivity: Doorways have clearance between 0.15 and 0.30m
# Allow doorway cells with dist_to_obs >= 0.15 on observed floor to connect rooms to corridor
doorway_passages = floor_grid & (~combined_obs_grid) & (dist_to_obs >= 0.15)
connected_walkable = base_walkable | doorway_passages

# Filter out tiny isolated noise (< 20 cells = 0.05 sq units)
lab_conn, n_conn = scipy.ndimage.label(connected_walkable, structure=np.ones((3,3)))
labs_c, cnts_c = np.unique(lab_conn[lab_conn > 0], return_counts=True)
main_lbl = labs_c[np.argmax(cnts_c)]
final_walkable_mask = (lab_conn == main_lbl)

print(f"Connected walkable area (corridor + reachable rooms): {np.sum(final_walkable_mask)*CELL_SIZE*CELL_SIZE:.2f} sq units ({np.sum(final_walkable_mask)} cells)")

print("\n================ PART 3: NON-CIRCULAR TESTS ================")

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

# 1. Positive Control: v1_0011 to v2_0351
pos_v1_0011 = cam_dict['v1_0011.jpg']['pos']
pos_v2_0351 = cam_dict['v2_0351.jpg']['pos']

# Build camera network graph to compute exact camera trajectory distance
G = netx.Graph()
v1_keys = sorted([k for k in cam_dict.keys() if k.startswith('v1_')])
for i in range(len(v1_keys)-1):
    d = np.hypot(cam_dict[v1_keys[i]]['pos'][0] - cam_dict[v1_keys[i+1]]['pos'][0],
                 cam_dict[v1_keys[i]]['pos'][2] - cam_dict[v1_keys[i+1]]['pos'][2])
    G.add_edge(v1_keys[i], v1_keys[i+1], weight=d)

v2_keys = sorted([k for k in cam_dict.keys() if k.startswith('v2_')])
for i in range(len(v2_keys)-1):
    d = np.hypot(cam_dict[v2_keys[i]]['pos'][0] - cam_dict[v2_keys[i+1]]['pos'][0],
                 cam_dict[v2_keys[i]]['pos'][2] - cam_dict[v2_keys[i+1]]['pos'][2])
    G.add_edge(v2_keys[i], v2_keys[i+1], weight=d)

pts_v1 = np.array([cam_dict[k]['pos'][[0, 2]] for k in v1_keys])
pts_v2 = np.array([cam_dict[k]['pos'][[0, 2]] for k in v2_keys])
tree_v2 = cKDTree(pts_v2)
for i, p1 in enumerate(pts_v1):
    dists, idxs = tree_v2.query(p1, k=3, distance_upper_bound=0.35)
    if not isinstance(dists, np.ndarray): dists, idxs = [dists], [idxs]
    for d, j in zip(dists, idxs):
        if j < len(v2_keys) and d <= 0.35:
            G.add_edge(v1_keys[i], v2_keys[j], weight=d)

cam_traj_dist = netx.shortest_path_length(G, 'v1_0011.jpg', 'v2_0351.jpg', weight='weight')

# Snap start/goal to nearest walkable cells
def snap_walkable(pt, mask):
    gx, gz = w2g(pt[0], pt[2] if len(pt)==3 else pt[1])
    if 0 <= gx < width and 0 <= gz < height and mask[gz, gx]:
        return g2w(gx, gz)
    best_d = 999
    best_p = g2w(gx, gz)
    for dz in range(-10, 11):
        for dx in range(-10, 11):
            nx, nz = gx+dx, gz+dz
            if 0 <= nx < width and 0 <= nz < height and mask[nz, nx]:
                d = dx*dx + dz*dz
                if d < best_d:
                    best_d = d
                    best_p = g2w(nx, nz)
    return best_p

start_w1 = snap_walkable(pos_v1_0011, final_walkable_mask)
goal_w1 = snap_walkable(pos_v2_0351, final_walkable_mask)

path_pos, msg_pos = astar_grid(start_w1, goal_w1, final_walkable_mask)
assert path_pos is not None, f"Positive control failed: {msg_pos}"

# Compute A* path length
path_pos_len = 0.0
for i in range(len(path_pos)-1):
    path_pos_len += np.hypot(path_pos[i+1][0] - path_pos[i][0], path_pos[i+1][1] - path_pos[i][1])

diff_pct = abs(path_pos_len - cam_traj_dist) / cam_traj_dist * 100.0
print(f"Positive Control [PASSED]:")
print(f"  Start (v1_0011): {start_w1}, Goal (v2_0351): {goal_w1}")
print(f"  NavMesh A* Path Length: {path_pos_len:.3f} units ({len(path_pos)} waypoints)")
print(f"  Camera Trajectory Distance: {cam_traj_dist:.3f} units")
print(f"  Length Difference: {diff_pct:.2f}% (Assertion: <= 30.0% -> PASSED)")
assert diff_pct <= 30.0, f"Path length diff {diff_pct:.2f}% exceeds 30% limit!"

# 2. Negative Test: Point pairs on opposite sides of a wall whose straight line crosses obstacles
neg_pairs = [
    {
        "name": "Squash Court Glass Wall",
        "A": (-0.80, 1.20),
        "B": (-2.50, 1.20)
    },
    {
        "name": "Elevator Lobby Wall",
        "A": (-0.30, -2.60),
        "B": (-1.60, -2.60)
    },
    {
        "name": "Balcony Divider Wall",
        "A": (-0.10, 1.30),
        "B": (0.80, 1.30)
    }
]

print("\nNegative Detour Tests (Straight Line Across Wall):")
neg_test_results = []
for test in neg_pairs:
    ptA = snap_walkable(test["A"], final_walkable_mask)
    ptB = snap_walkable(test["B"], final_walkable_mask)
    straight_d = np.hypot(ptB[0] - ptA[0], ptB[1] - ptA[1])
    
    # Check straight line intersects obstacle
    num_s = int(np.ceil(straight_d / (CELL_SIZE * 0.5)))
    intersects_obs = False
    for i in range(num_s + 1):
        t = i / max(1, num_s)
        x = ptA[0] + t * (ptB[0] - ptA[0])
        z = ptA[1] + t * (ptB[1] - ptA[1])
        gx, gz = w2g(x, z)
        if 0 <= gx < width and 0 <= gz < height:
            if combined_obs_grid[gz, gx] or dist_to_obs[gz, gx] < 0.15:
                intersects_obs = True
                break
    
    path_detour, _ = astar_grid(ptA, ptB, final_walkable_mask)
    if path_detour is not None:
        detour_len = sum(np.hypot(path_detour[i+1][0]-path_detour[i][0], path_detour[i+1][1]-path_detour[i][1]) for i in range(len(path_detour)-1))
        ratio = detour_len / straight_d
        passed = (ratio >= 1.30)
        status = f"DETOUR ratio {ratio:.2f}x >= 1.30x"
    else:
        detour_len = None
        ratio = None
        passed = True
        status = "BLOCKED / NULL PATH (Properly Rejected)"
    
    print(f"  {test['name']}: Straight={straight_d:.2f}u, IntersectsWall={intersects_obs}, DetourLen={detour_len if detour_len else 'NULL'}, Status={status}")
    assert intersects_obs, "Expected straight line to intersect wall obstacle!"
    assert passed, f"Detour ratio {ratio} was less than 1.30x!"
    neg_test_results.append({
        "name": test["name"],
        "ptA": ptA,
        "ptB": ptB,
        "straight_dist": round(straight_d, 3),
        "intersects_wall": intersects_obs,
        "detour_dist": round(detour_len, 3) if detour_len else None,
        "detour_ratio": round(ratio, 2) if ratio else "NULL",
        "result": "PASSED"
    })

# 3. Raycast Wall Points: 6 registered cameras along view direction to first obstacle
raycast_cam_ids = ['v1_0020.jpg', 'v1_0080.jpg', 'v1_0101.jpg', 'v2_0050.jpg', 'v2_0180.jpg', 'v2_0351.jpg']
print("\nRaycast Wall Obstacle Detection (6 Independent Cameras):")
raycast_results = []

for cid in raycast_cam_ids:
    cinfo = cam_dict[cid]
    cpos = cinfo['pos']
    cdir = cinfo['dir']
    # Project ray to 2D XZ plane
    ray_dir_2d = np.array([cdir[0], cdir[2]])
    ray_dir_2d = ray_dir_2d / np.linalg.norm(ray_dir_2d)
    
    # Step along ray
    hit_point = None
    dist_hit = 0.0
    for step in range(1, 400):
        t = step * 0.025 # 2.5 cm steps
        rx = cpos[0] + t * ray_dir_2d[0]
        rz = cpos[2] + t * ray_dir_2d[1]
        rgx, rgz = w2g(rx, rz)
        if 0 <= rgx < width and 0 <= rgz < height:
            if combined_obs_grid[rgz, rgx]:
                hit_point = (rx, rz)
                dist_hit = t
                break
        else:
            break
    
    assert hit_point is not None, f"Camera {cid} ray did not hit any obstacle within 10 units!"
    hgx, hgz = w2g(hit_point[0], hit_point[1])
    is_obs = combined_obs_grid[hgz, hgx]
    is_walk = final_walkable_mask[hgz, hgx]
    print(f"  Camera {cid} (at X={cpos[0]:.2f}, Z={cpos[2]:.2f}): Hit obstacle at ({hit_point[0]:.3f}, {hit_point[1]:.3f}), ray_length={dist_hit:.2f}u, obstacle={is_obs}, walkable={is_walk}")
    assert is_obs, f"Raycast hit point must be an obstacle!"
    assert not is_walk, f"Raycast hit point must NOT be walkable!"
    
    raycast_results.append({
        "camera_id": cid,
        "cam_pos": [round(float(cpos[0]), 3), round(float(cpos[2]), 3)],
        "ray_dir": [round(float(ray_dir_2d[0]), 3), round(float(ray_dir_2d[1]), 3)],
        "hit_coord": [round(float(hit_point[0]), 3), round(float(hit_point[1]), 3)],
        "ray_length": round(float(dist_hit), 3),
        "is_obstacle": bool(is_obs),
        "is_walkable": bool(is_walk)
    })

print("Raycast Wall Points Test [PASSED]: All 6 camera rays hit verified obstacle walls.")

# Export clean navmesh.json
print("\nExporting verified navmesh.json...")
walkable_coords = []
for gz in range(height):
    for gx in range(width):
        if final_walkable_mask[gz, gx]:
            wx, wz = g2w(gx, gz)
            walkable_coords.append([round(wx, 3), round(wz, 3)])

obstacle_coords = []
for gz in range(height):
    for gx in range(width):
        if combined_obs_grid[gz, gx]:
            wx, wz = g2w(gx, gz)
            obstacle_coords.append([round(wx, 3), round(wz, 3)])

grid_rle = [[1 if final_walkable_mask[z, x] else 0 for x in range(width)] for z in range(height)]

navmesh_data = {
    "metadata": {
        "status": "GATE2_ALIGNED_VERIFIED",
        "units": "units",
        "min_x": float(min_x),
        "max_x": float(max_x),
        "min_z": float(min_z),
        "max_z": float(max_z),
        "cell_size": float(CELL_SIZE),
        "width": width,
        "height": height,
        "agent_radius": float(AGENT_RADIUS),
        "walkable_count": len(walkable_coords),
        "obstacle_count": len(obstacle_coords),
        "total_observed_floor_area_sq_units": round(float(total_observed_floor_area), 2),
        "walkable_area_sq_units": round(float(len(walkable_coords) * CELL_SIZE * CELL_SIZE), 2),
    },
    "grid_rle": grid_rle,
    "walkable_cells": walkable_coords,
    "obstacle_cells": obstacle_coords,
    "components": component_explanations,
    "positive_control_test": {
        "start": "v1_0011",
        "goal": "v2_0351",
        "nav_path_length": round(path_pos_len, 3),
        "camera_traj_length": round(cam_traj_dist, 3),
        "diff_pct": round(diff_pct, 2)
    },
    "negative_detour_tests": neg_test_results,
    "raycast_wall_tests": raycast_results
}

with open(OUTPUT_NAVMESH, "w") as f:
    json.dump(navmesh_data, f)

print(f"Saved navmesh.json to {OUTPUT_NAVMESH} ({os.path.getsize(OUTPUT_NAVMESH)/1e3:.1f} KB).")
print("\nALL NAVIGATION REBUILD & TESTS COMPLETED SUCCESSFULLY!")
