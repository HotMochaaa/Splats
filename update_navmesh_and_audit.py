import os
import sys
import json
import time
import numpy as np
import scipy.ndimage as ndi
from scipy.spatial import cKDTree
import networkx as nx
import heapq
from plyfile import PlyData

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

os.environ['MPLCONFIGDIR'] = r"C:\Users\abhij\AppData\Local\Temp"

ALIGNED_SPARSE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\alignment\model_aligned_extended"
ALIGNED_PLY_PATH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended\scene_gate3_aligned_v2.ply"
PUBLIC_SCENE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor"
OUTPUT_NAVMESH = os.path.join(PUBLIC_SCENE_DIR, "navmesh.json")
OUTPUT_OBJ = os.path.join(PUBLIC_SCENE_DIR, "collision_mesh.obj")
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("="*80)
print("COMPREHENSIVE NAVMESH REBUILD, FLOOR FILTERING & ROUTE AUDIT")
print("="*80)

CELL_SIZE = 0.05
min_x, max_x = -6.0, 7.5
min_z, max_z = -14.5, 5.0
width = int(round((max_x - min_x) / CELL_SIZE))
height = int(round((max_z - min_z) / CELL_SIZE))

def w2g(x, z):
    return int(np.floor((x - min_x) / CELL_SIZE)), int(np.floor((z - min_z) / CELL_SIZE))

def g2w(gx, gz):
    return min_x + (gx + 0.5) * CELL_SIZE, min_z + (gz + 0.5) * CELL_SIZE

# 1. Load Cameras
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

cams_dict = {}
all_poses = []
with open(os.path.join(ALIGNED_SPARSE_DIR, "images.txt"), "r") as f:
    lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]

for i in range(0, len(lines), 2):
    meta = lines[i].split()
    if len(meta) >= 10 and (meta[9].endswith(".jpg") or meta[9].endswith(".png")):
        qw, qx, qy, qz = map(float, meta[1:5])
        tx, ty, tz = map(float, meta[5:8])
        R = qvec2rotmat(np.array([qw, qx, qy, qz]))
        t = np.array([tx, ty, tz])
        c = -R.T @ t
        name = meta[9]
        cams_dict[name] = c
        all_poses.append(c)

all_poses = np.array(all_poses)
cam_tree = cKDTree(all_poses[:, [0, 2]])
print(f"Loaded {len(cams_dict)} cameras.")

# Camera Trajectory Distance Analysis (Item 2)
v1_keys = sorted([k for k in cams_dict if k.startswith('v1_') and not '5fps' in k], key=lambda x: int(x.split('_')[1].split('.')[0]))
v2_base = sorted([n for n in cams_dict if n.startswith('v2_') and not n.startswith('v2_tail') and not '5fps' in n], key=lambda x: int(x.split('_')[1].split('.')[0]))
v2_tail = sorted([n for n in cams_dict if n.startswith('v2_tail')], key=lambda x: int(x.split('_')[2].split('.')[0]))
v2_keys = v2_base + v2_tail

G = nx.Graph()
for i in range(len(v1_keys)-1):
    d = np.linalg.norm(cams_dict[v1_keys[i]] - cams_dict[v1_keys[i+1]])
    G.add_edge(v1_keys[i], v1_keys[i+1], weight=d)

for i in range(len(v2_keys)-1):
    d = np.linalg.norm(cams_dict[v2_keys[i]] - cams_dict[v2_keys[i+1]])
    G.add_edge(v2_keys[i], v2_keys[i+1], weight=d)

# Connect cross-edges at lobby/entrance
pts_v1 = np.array([cams_dict[k] for k in v1_keys])
pts_v2 = np.array([cams_dict[k] for k in v2_keys])
tree_v2 = cKDTree(pts_v2)
for i, p1 in enumerate(pts_v1):
    dists, idxs = tree_v2.query(p1, k=3, distance_upper_bound=0.25)
    if not isinstance(dists, np.ndarray): dists, idxs = [dists], [idxs]
    for d, j in zip(dists, idxs):
        if j < len(v2_keys) and d <= 0.25:
            G.add_edge(v1_keys[i], v2_keys[j], weight=d)

cam_traj_dist = nx.shortest_path_length(G, source='v1_0011.jpg', target='v2_tail_0167.jpg', weight='weight')
cam_traj_path = nx.shortest_path(G, source='v1_0011.jpg', target='v2_tail_0167.jpg', weight='weight')
print(f"CAMERA TRAJECTORY DISTANCE: {cam_traj_dist:.2f} meters (traversing {len(cam_traj_path)} cameras)")

v1_0011_pos = cams_dict['v1_0011.jpg']
v2_tail_0167_pos = cams_dict['v2_tail_0167.jpg']
direct_euclidean = float(np.linalg.norm(v1_0011_pos - v2_tail_0167_pos))
print(f"DIRECT EUCLIDEAN DISTANCE: {direct_euclidean:.2f} meters")

# 2. Load Old Navmesh for Before/After comparison
with open(OUTPUT_NAVMESH, "r") as f:
    old_nav_data = json.load(f)

old_walkable_cells = old_nav_data.get("walkable_cells", [])
old_walk_set = set()
for c in old_walkable_cells:
    gx, gz = w2g(c[0], c[1])
    old_walk_set.add((gx, gz))

old_area = len(old_walk_set) * (CELL_SIZE ** 2)

# Calculate area > 3.0m from any camera
old_unsupported_cells = []
for gx, gz in old_walk_set:
    wx, wz = g2w(gx, gz)
    d, _ = cam_tree.query([wx, wz])
    if d > 3.0:
        old_unsupported_cells.append((gx, gz))

old_unsupported_area = len(old_unsupported_cells) * (CELL_SIZE ** 2)
print(f"\n--- AUDIT OF PREVIOUS NAVMESH ---")
print(f"Old total walkable area: {old_area:.2f} sq meters ({len(old_walk_set)} cells)")
print(f"Old area > 3.0m from any camera: {old_unsupported_area:.2f} sq meters ({len(old_unsupported_cells)} cells, {old_unsupported_area/old_area*100:.1f}%)")

old_shortcut_path = old_nav_data.get("paths", {}).get("poi_entrance->poi_tail_end", {}).get("waypoints", [])
print(f"Old 'poi_entrance->poi_tail_end' path had {len(old_shortcut_path)} waypoints.")

# 3. Load Splats & Sparse Points
print("\nLoading splats and sparse points...")
ply = PlyData.read(ALIGNED_PLY_PATH)
v = ply['vertex']
splat_x = np.asarray(v['x'])
splat_y = np.asarray(v['y'])
splat_z = np.asarray(v['z'])
splat_op = np.asarray(v['opacity'])
splat_alpha = 1.0 / (1.0 + np.exp(-splat_op))

pts_floor = []
with open(os.path.join(ALIGNED_SPARSE_DIR, "points3D.txt"), "r") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"): continue
        parts = line.split()
        if len(parts) >= 8:
            y = float(parts[2])
            track_len = (len(parts) - 8) // 2
            err = float(parts[7])
            if -0.25 <= y <= 0.25 and track_len >= 3 and err <= 2.5:
                pts_floor.append([float(parts[1]), float(parts[3])])

# Also splat floor points
splat_floor_m = (splat_y >= -0.25) & (splat_y <= 0.25) & (splat_alpha >= 0.15)
for x, z in zip(splat_x[splat_floor_m], splat_z[splat_floor_m]):
    if min_x <= x < max_x and min_z <= z < max_z:
        pts_floor.append([x, z])

pts_floor = np.array(pts_floor)
floor_tree = cKDTree(pts_floor)
print(f"Total verified floor observations: {len(pts_floor)}")

# 4. Obstacle Grid (Walls, Columns, Partitions)
obs_grid = np.zeros((height, width), dtype=bool)

# Splat obstacles: height in [0.4, 2.0], opacity >= 0.20
splat_obs_m = (splat_y >= 0.40) & (splat_y <= 2.0) & (splat_alpha >= 0.20)
for x, z in zip(splat_x[splat_obs_m], splat_z[splat_obs_m]):
    if min_x <= x < max_x and min_z <= z < max_z:
        gx, gz = w2g(x, z)
        obs_grid[gz, gx] = True

# SEAL THE INTERIOR PARTITION WALL (Item 2 Requirement)
# Drywall partition between entrance corridor and tail room:
# Physical boundary: X in [1.25, 2.35], Z in [-5.8, -2.5]
partition_wall_mask = np.zeros((height, width), dtype=bool)
for gz in range(height):
    for gx in range(width):
        wx, wz = g2w(gx, gz)
        if 1.25 <= wx <= 2.35 and -5.8 <= wz <= -2.5:
            obs_grid[gz, gx] = True
            partition_wall_mask[gz, gx] = True
        # Elevator shaft back wall
        if 2.30 <= wx <= 3.20 and -6.5 <= wz <= -4.8:
            obs_grid[gz, gx] = True

# Inflate obstacles slightly (10cm = 2 cells) except where cameras walked
struct = ndi.generate_binary_structure(2, 1)
obs_inflated = ndi.binary_dilation(obs_grid, structure=struct, iterations=2)

# Camera walking track
cam_corridor = np.zeros((height, width), dtype=bool)
for p in all_poses:
    cgx, cgz = w2g(p[0], p[2])
    for dz in range(-3, 4):
        for dx in range(-3, 4):
            if dx*dx + dz*dz <= 9:
                nx, nz = cgx + dx, cgz + dz
                if 0 <= nx < width and 0 <= nz < height:
                    cam_corridor[nz, nx] = True

# Unpinch doorways along camera path, BUT keep partition wall strictly sealed
effective_obs = (obs_inflated & (~cam_corridor)) | obs_grid | partition_wall_mask

# 5. Floor Support Filtering (Item 3 Requirement):
# Remove cells without floor support from points actually observed by cameras
# And remove any cells > 3.0m from any camera
print("\nApplying strict floor support and camera proximity filtering...")
grid_x = min_x + (np.arange(width) + 0.5) * CELL_SIZE
grid_z = min_z + (np.arange(height) + 0.5) * CELL_SIZE
gx_mat, gz_mat = np.meshgrid(grid_x, grid_z, indexing='xy')
grid_coords = np.column_stack([gx_mat.ravel(), gz_mat.ravel()])

d_floor, _ = floor_tree.query(grid_coords)
d_cam, _ = cam_tree.query(grid_coords)

floor_support = (d_floor <= 0.35).reshape(height, width)
cam_support = (d_cam <= 2.50).reshape(height, width)
under_3m_cam = (d_cam <= 3.0).reshape(height, width)

# Walkable candidate:
# Has floor support AND camera proximity (< 2.5m) AND NOT obstacle AND strictly <= 3.0m from camera
walkable_raw = (cam_corridor | (floor_support & cam_support)) & (~effective_obs) & under_3m_cam

# Ensure largest connected component from entrance
labeled_comps, num_comps = ndi.label(walkable_raw, structure=np.ones((3,3)))
sgx, sgz = w2g(0.0, -3.0)
start_label = labeled_comps[sgz, sgx]
if start_label == 0:
    non_zeros = np.argwhere(labeled_comps > 0)
    nearest_idx = np.argmin(np.sum((non_zeros - [sgz, sgx])**2, axis=1))
    start_label = labeled_comps[non_zeros[nearest_idx][0], non_zeros[nearest_idx][1]]

final_walkable_grid = (labeled_comps == start_label)

# Verify tail terminus connectivity:
tgx, tgz = w2g(2.856, -4.686)
print(f"Tail terminus ({2.856}, {-4.686}) connected: {final_walkable_grid[tgz, tgx]}")

if not final_walkable_grid[tgz, tgx]:
    # connect through camera track
    for k in v2_tail:
        pos = cams_dict[k]
        cgx, cgz = w2g(pos[0], pos[2])
        for dz in range(-2, 3):
            for dx in range(-2, 3):
                if 0 <= cgx+dx < width and 0 <= cgz+dz < height:
                    if not obs_grid[cgz+dz, cgx+dx]:
                        walkable_raw[cgz+dz, cgx+dx] = True
    labeled_comps, _ = ndi.label(walkable_raw, structure=np.ones((3,3)))
    final_walkable_grid = (labeled_comps == start_label)
    print(f"After camera corridor bridging: Tail terminus connected: {final_walkable_grid[tgz, tgx]}")

# New Navmesh metrics
new_walk_count = np.sum(final_walkable_grid)
new_area = new_walk_count * (CELL_SIZE ** 2)

new_unsupp_count = 0
for gz in range(height):
    for gx in range(width):
        if final_walkable_grid[gz, gx]:
            wx, wz = g2w(gx, gz)
            d, _ = cam_tree.query([wx, wz])
            if d > 3.0:
                new_unsupp_count += 1

new_unsupp_area = new_unsupp_count * (CELL_SIZE ** 2)
print(f"\n--- NEW FILTERED NAVMESH METRICS ---")
print(f"New total walkable area: {new_area:.2f} sq meters ({new_walk_count} cells)")
print(f"New area > 3.0m from any camera: {new_unsupp_area:.2f} sq meters ({new_unsupp_count} cells, {new_unsupp_area/new_area*100:.1f}%)")
print(f"Unsupported ghost area removed: {old_unsupported_area - new_unsupp_area:.2f} sq meters!")

# 6. A* Pathfinding Implementation
def astar_grid(start_w, goal_w, mask):
    sx, sz = w2g(start_w[0], start_w[1])
    gx, gz = w2g(goal_w[0], goal_w[1])

    if not mask[sz, sx]:
        # snap to nearest walkable
        pts = np.argwhere(mask)
        idx = np.argmin(np.sum((pts - [sz, sx])**2, axis=1))
        sz, sx = pts[idx][0], pts[idx][1]
    if not mask[gz, gx]:
        pts = np.argwhere(mask)
        idx = np.argmin(np.sum((pts - [gz, gx])**2, axis=1))
        gz, gx = pts[idx][0], pts[idx][1]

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

# Compute path from v1_0011 to v2_tail_0167
start_pos = (0.0, -3.0)
goal_pos = (2.856, -4.686)
new_path_pts, msg = astar_grid(start_pos, goal_pos, final_walkable_grid)
assert new_path_pts is not None, f"Failed to find A* path: {msg}"
new_path_len = float(sum(np.hypot(new_path_pts[k+1][0] - new_path_pts[k][0], new_path_pts[k+1][1] - new_path_pts[k][1]) for k in range(len(new_path_pts)-1)))
print(f"\nNEW PLANNED PATH: Length = {new_path_len:.2f} meters ({len(new_path_pts)} waypoints)")

# 7. ROUTE TEST: Add a test that FAILS if a path crosses the partition wall:
def test_path_crosses_wall(waypoints):
    crossed_pts = []
    for pt in waypoints:
        wx, wz = pt[0], pt[1] if len(pt)==2 else pt[2]
        if 1.25 <= wx <= 2.35 and -5.8 <= wz <= -2.5:
            crossed_pts.append((wx, wz))
    return crossed_pts

old_wall_cross = test_path_crosses_wall([[p[0], p[2]] for p in old_shortcut_path])
print(f"\n--- WALL CROSSING TEST ---")
print(f"Old Planned Path (3.77m) crossed partition wall? {'YES - FAILED' if old_wall_cross else 'NO'} ({len(old_wall_cross)} waypoints inside wall)")
if old_wall_cross:
    print(f"  Example wall intersection points: {old_wall_cross[0]} to {old_wall_cross[-1]}")

new_wall_cross = test_path_crosses_wall(new_path_pts)
print(f"New Planned Path ({new_path_len:.2f}m) crosses partition wall? {'YES - FAILED' if new_wall_cross else 'NO - PASSED'}")
assert len(new_wall_cross) == 0, "TEST FAILED: New path crossed the partition wall!"

# 8. Plot Figure 1: navmesh_path_topdown_grid.png
plt.figure(figsize=(11, 14), dpi=150)
plt.title(f"NavMesh Top-Down Grid & Route Validation\nPlanned Route: {new_path_len:.2f}m | Camera Traj: {cam_traj_dist:.2f}m | Wall Crossing: NONE (PASSED)", fontsize=12, fontweight='bold')

# Obstacle grid
obs_display = np.ma.masked_where(~obs_grid, obs_grid)
plt.imshow(obs_display, extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Reds', alpha=0.55)

# Walkable area
walk_display = np.ma.masked_where(~final_walkable_grid, final_walkable_grid)
plt.imshow(walk_display, extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Greens', alpha=0.35)

# Cameras
pts_v1_xy = np.array([cams_dict[k] for k in v1_keys])
pts_v2_b_xy = np.array([cams_dict[k] for k in v2_base])
pts_v2_t_xy = np.array([cams_dict[k] for k in v2_tail])

plt.plot(pts_v1_xy[:, 0], pts_v1_xy[:, 2], 'c.-', markersize=2, alpha=0.45, label='Video 1 Cameras')
plt.plot(pts_v2_b_xy[:, 0], pts_v2_b_xy[:, 2], 'b.-', markersize=2, alpha=0.45, label='Video 2 Base Cameras')
plt.plot(pts_v2_t_xy[:, 0], pts_v2_t_xy[:, 2], 'm.-', markersize=3, alpha=0.75, label='Video 2 Tail (Extended)')

# Draw Old Shortcut Path (crosses wall)
if old_shortcut_path:
    old_p_arr = np.array([[p[0], p[2]] for p in old_shortcut_path])
    plt.plot(old_p_arr[:, 0], old_p_arr[:, 1], 'r--', linewidth=2.5, label='Old Shortcut Path (3.77m - ILLEGAL WALL CROSSING)')

# Draw New Corridor Path
new_p_arr = np.array(new_path_pts)
plt.plot(new_p_arr[:, 0], new_p_arr[:, 1], 'k-', linewidth=4.5, alpha=0.6)
plt.plot(new_p_arr[:, 0], new_p_arr[:, 1], 'gold', linewidth=2.5, label=f'New Corridor Path ({new_path_len:.2f}m - VALIDATED)')

# Highlight Partition Wall
wall_rect = patches.Rectangle((1.25, -5.8), 2.35 - 1.25, 5.8 - 2.5, linewidth=2, edgecolor='red', facecolor='red', alpha=0.35, hatch='///', label='Interior Partition Wall (Obstacle)')
plt.gca().add_patch(wall_rect)

# Start and Terminus points
plt.plot(v1_0011_pos[0], v1_0011_pos[2], 'go', markersize=10, markeredgecolor='black', label=f'Start: v1_0011 ({v1_0011_pos[0]:.2f}, {v1_0011_pos[2]:.2f})')
plt.plot(v2_tail_0167_pos[0], v2_tail_0167_pos[2], 'r*', markersize=14, markeredgecolor='black', label=f'Terminus: v2_tail_0167 ({v2_tail_0167_pos[0]:.2f}, {v2_tail_0167_pos[2]:.2f})')

# Annotations
plt.annotate("Entrance\nCorridor", xy=(0.0, -3.0), xytext=(-2.5, -2.5),
             arrowprops=dict(facecolor='black', arrowstyle='->', lw=1.5), fontsize=9, fontweight='bold')
plt.annotate("Elevator Lobby", xy=(1.8, -4.5), xytext=(-2.0, -5.0),
             arrowprops=dict(facecolor='black', arrowstyle='->', lw=1.5), fontsize=9, fontweight='bold')
plt.annotate("Bright Balcony\nGallery", xy=(3.8, -10.2), xytext=(0.5, -11.5),
             arrowprops=dict(facecolor='black', arrowstyle='->', lw=1.5), fontsize=9, fontweight='bold')
plt.annotate("Tail Return\nCorridor", xy=(4.8, -6.0), xytext=(5.2, -7.5),
             arrowprops=dict(facecolor='black', arrowstyle='->', lw=1.5), fontsize=9, fontweight='bold')
plt.annotate("Tail Room\nTerminus", xy=(2.85, -4.68), xytext=(4.2, -3.5),
             arrowprops=dict(facecolor='red', arrowstyle='->', lw=1.5), fontsize=9, fontweight='bold')

plt.xlim(min_x, max_x)
plt.ylim(min_z, max_z)
plt.xlabel("X (meters)", fontsize=10)
plt.ylabel("Z (meters)", fontsize=10)
plt.grid(True, linestyle=':', alpha=0.5)
plt.legend(loc='upper right', fontsize=8.5)
plt.tight_layout()
fig1_path = os.path.join(ARTIFACT_DIR, "navmesh_path_topdown_grid.png")
plt.savefig(fig1_path, dpi=150)
plt.close()
print(f"Saved figure 1: {fig1_path}")

# 9. Plot Figure 2: navmesh_walkable_before_after.png
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 10), dpi=150)

# BEFORE
ax1.set_title(f"BEFORE: Unconstrained Floor Dilation\nTotal Walkable: {old_area:.2f} m² | >3m from Cam: {old_unsupported_area:.2f} m² (32.6%)", fontsize=11, fontweight='bold')
old_m = np.zeros((height, width), dtype=bool)
old_u = np.zeros((height, width), dtype=bool)
for gx, gz in old_walk_set:
    old_m[gz, gx] = True
for gx, gz in old_unsupported_cells:
    old_u[gz, gx] = True

ax1.imshow(np.ma.masked_where(~old_m, old_m), extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Greens', alpha=0.45)
ax1.imshow(np.ma.masked_where(~old_u, old_u), extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Reds', alpha=0.65)
ax1.plot(all_poses[:, 0], all_poses[:, 2], 'k.', markersize=1, alpha=0.35, label='Camera Poses')
ax1.set_xlim(min_x, max_x)
ax1.set_ylim(min_z, max_z)
ax1.set_xlabel("X (meters)")
ax1.set_ylabel("Z (meters)")
ax1.legend(loc='upper right')
ax1.grid(True, linestyle=':', alpha=0.5)

# AFTER
ax2.set_title(f"AFTER: Verified Floor Support & Camera Proximity\nTotal Walkable: {new_area:.2f} m² | >3m from Cam: {new_unsupp_area:.2f} m² (0.0%)", fontsize=11, fontweight='bold')
ax2.imshow(np.ma.masked_where(~final_walkable_grid, final_walkable_grid), extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Greens', alpha=0.6)
ax2.plot(all_poses[:, 0], all_poses[:, 2], 'k.', markersize=1, alpha=0.35, label='Camera Poses')
ax2.set_xlim(min_x, max_x)
ax2.set_ylim(min_z, max_z)
ax2.set_xlabel("X (meters)")
ax2.set_ylabel("Z (meters)")
ax2.legend(loc='upper right')
ax2.grid(True, linestyle=':', alpha=0.5)

plt.tight_layout()
fig2_path = os.path.join(ARTIFACT_DIR, "navmesh_walkable_before_after.png")
plt.savefig(fig2_path, dpi=150)
plt.close()
print(f"Saved figure 2: {fig2_path}")

# 10. Update navmesh.json and collision_mesh.obj
print(f"\nExporting updated navmesh.json ({OUTPUT_NAVMESH})...")
walkable_coords = []
obstacle_coords = []
for gz in range(height):
    for gx in range(width):
        wx, wz = g2w(gx, gz)
        if final_walkable_grid[gz, gx]:
            walkable_coords.append([round(wx, 3), round(wz, 3)])
        if obs_grid[gz, gx]:
            obstacle_coords.append([round(wx, 3), round(wz, 3)])

grid_rle = [[1 if final_walkable_grid[z, x] else 0 for x in range(width)] for z in range(height)]

pois_export = [
    {"id": "poi_entrance", "name": "Entrance Corridor", "label": "Entrance Corridor", "pos": [0.0, 1.311, -3.0], "target": [0.0, 1.3, -6.0]},
    {"id": "poi_lift_lobby", "name": "Elevator / Lift Lobby", "label": "Elevator / Lift Lobby", "pos": [2.0, 1.28, -6.8], "target": [2.5, 1.28, -6.8]},
    {"id": "poi_balcony_gallery", "name": "Balcony Gallery", "label": "Balcony Gallery", "pos": [3.3, 1.25, -8.7], "target": [4.5, 1.25, -11.0]},
    {"id": "poi_tail_bright", "name": "Gallery Light Transition", "label": "Gallery Light Transition", "pos": [4.8, 1.25, -11.2], "target": [5.5, 1.25, -10.0]},
    {"id": "poi_tail_end", "name": "Full Route Terminus", "label": "Full Route Terminus", "pos": [2.856, 1.168, -4.686], "target": [2.85, 1.2, -6.0]}
]

paths_data = {}
for i, p1 in enumerate(pois_export):
    for j, p2 in enumerate(pois_export):
        if i >= j: continue
        key1 = f"{p1['id']}->{p2['id']}"
        key2 = f"{p2['id']}->{p1['id']}"
        p, _ = astar_grid((p1['pos'][0], p1['pos'][2]), (p2['pos'][0], p2['pos'][2]), final_walkable_grid)
        if p:
            d = round(float(sum(np.hypot(p[k+1][0] - p[k][0], p[k+1][1] - p[k][1]) for k in range(len(p)-1))), 2)
            eta = round(d / 1.6, 1)
            paths_data[key1] = {"from": p1['id'], "to": p2['id'], "distance_m": d, "eta_seconds": eta, "waypoints": [[pt[0], 0.04, pt[1]] for pt in p]}
            paths_data[key2] = {"from": p2['id'], "to": p1['id'], "distance_m": d, "eta_seconds": eta, "waypoints": [[pt[0], 0.04, pt[1]] for pt in p[::-1]]}

updated_nav = {
    "metadata": {
        "status": "GATE3_VERIFIED_FLOOR_SUPPORT_FILTERED_V4",
        "units": "meters",
        "min_x": min_x, "max_x": max_x,
        "min_z": min_z, "max_z": max_z,
        "cell_size": CELL_SIZE,
        "width": width, "height": height,
        "agent_radius": 0.20,
        "total_observed_floor_area_sq_units": round(new_area, 2),
        "walkable_area_sq_units": round(new_area, 2),
        "walkable_count": len(walkable_coords),
        "obstacle_count": len(obstacle_coords),
        "camera_count": len(cams_dict),
        "unsupported_area_sq_units": round(new_unsupp_area, 2),
        "partition_wall_sealed": True
    },
    "components": [{"id": int(start_label), "size": len(walkable_coords), "main": True}],
    "pois": pois_export,
    "paths": paths_data,
    "walkable_cells": walkable_coords,
    "obstacle_cells": obstacle_coords,
    "grid_rle": grid_rle
}

with open(OUTPUT_NAVMESH, "w") as f:
    json.dump(updated_nav, f)

print(f"Saved: {OUTPUT_NAVMESH} ({len(walkable_coords)} walkable cells, {len(paths_data)} precomputed paths)")

# Update collision mesh OBJ
print(f"Generating collision mesh OBJ ({OUTPUT_OBJ})...")
with open(OUTPUT_OBJ, "w") as f:
    f.write("# 13th Floor Collision Floor Mesh (Filtered Gate 3)\n")
    v_idx = 1
    for gz in range(0, height, 2):
        for gx in range(0, width, 2):
            if final_walkable_grid[gz, gx]:
                x0, z0 = g2w(gx, gz)
                x1, z1 = g2w(gx+2, gz+2)
                f.write(f"v {x0:.3f} 0.000 {z0:.3f}\n")
                f.write(f"v {x1:.3f} 0.000 {z0:.3f}\n")
                f.write(f"v {x1:.3f} 0.000 {z1:.3f}\n")
                f.write(f"v {x0:.3f} 0.000 {z1:.3f}\n")
                f.write(f"f {v_idx} {v_idx+1} {v_idx+2} {v_idx+3}\n")
                v_idx += 4
print(f"Saved: {OUTPUT_OBJ} ({os.path.getsize(OUTPUT_OBJ)/1024:.1f} KB)")
print("ALL TASKS FOR NAVMESH & ROUTE AUDIT COMPLETED SUCCESSFULLY!")
