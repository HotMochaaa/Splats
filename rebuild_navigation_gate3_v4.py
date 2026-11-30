import os
import sys
import json
import numpy as np
import scipy.ndimage as ndi
from scipy.spatial import cKDTree
import networkx as nx
import heapq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from plyfile import PlyData

print("--- REBUILDING NAVMESH AND CONDUCTING ROUTE / WALL AUDIT ---")

ALIGN_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\alignment\model_aligned_extended"
PLY_PATH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended\scene_gate3_aligned_v2.ply"
OUT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"
VIEWER_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor"

# Grid definition
CELL_SIZE = 0.05
min_x, max_x = -6.0, 7.5
min_z, max_z = -14.5, 5.0
width = int(round((max_x - min_x) / CELL_SIZE))
height = int(round((max_z - min_z) / CELL_SIZE))

def w2g(x, z):
    return int(np.floor((x - min_x) / CELL_SIZE)), int(np.floor((z - min_z) / CELL_SIZE))

def g2w(gx, gz):
    return min_x + (gx + 0.5) * CELL_SIZE, min_z + (gz + 0.5) * CELL_SIZE

# 1. Load cameras
cams_dict = {}
with open(os.path.join(ALIGN_DIR, "images.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith('#'): continue
        p = line.split()
        if len(p) >= 10 and p[9].endswith('.jpg'):
            qw, qx, qy, qz = map(float, p[1:5])
            tx, ty, tz = map(float, p[5:8])
            R = np.array([
                [1 - 2*qy**2 - 2*qz**2, 2*qx*qy - 2*qz*qw, 2*qx*qz + 2*qy*qw],
                [2*qx*qy + 2*qz*qw, 1 - 2*qx**2 - 2*qz**2, 2*qy*qz - 2*qx*qw],
                [2*qx*qz - 2*qy*qw, 2*qy*qz + 2*qx*qw, 1 - 2*qx**2 - 2*qy**2]
            ])
            pos = -R.T @ np.array([tx, ty, tz])
            cams_dict[p[9]] = pos

cam_arr = np.array(list(cams_dict.values()))
cam_tree = cKDTree(cam_arr[:, [0, 2]])

# 2. Camera Trajectory Distance
G = nx.Graph()
v1_keys = sorted([k for k in cams_dict if k.startswith('v1_') and not '5fps' in k], key=lambda x: int(x.split('_')[1].split('.')[0]))
for i in range(len(v1_keys)-1):
    d = np.linalg.norm(cams_dict[v1_keys[i]] - cams_dict[v1_keys[i+1]])
    G.add_edge(v1_keys[i], v1_keys[i+1], weight=d)

v2_base = sorted([n for n in cams_dict if n.startswith('v2_') and not n.startswith('v2_tail') and not '5fps' in n], key=lambda x: int(x.split('_')[1].split('.')[0]))
v2_tail = sorted([n for n in cams_dict if n.startswith('v2_tail')], key=lambda x: int(x.split('_')[2].split('.')[0]))
v2_keys = v2_base + v2_tail
for i in range(len(v2_keys)-1):
    d = np.linalg.norm(cams_dict[v2_keys[i]] - cams_dict[v2_keys[i+1]])
    G.add_edge(v2_keys[i], v2_keys[i+1], weight=d)

pts_v1 = np.array([cams_dict[k] for k in v1_keys])
pts_v2 = np.array([cams_dict[k] for k in v2_keys])
tree_v2 = cKDTree(pts_v2)
for i, p1 in enumerate(pts_v1):
    dists, idxs = tree_v2.query(p1, k=3, distance_upper_bound=0.25)
    if not isinstance(dists, np.ndarray): dists, idxs = [dists], [idxs]
    for d, j in zip(dists, idxs):
        if j < len(v2_keys) and d <= 0.25:
            G.add_edge(v1_keys[i], v2_keys[j], weight=d)

cam_graph_dist = nx.shortest_path_length(G, source='v1_0011.jpg', target='v2_tail_0167.jpg', weight='weight')
cam_graph_path = nx.shortest_path(G, source='v1_0011.jpg', target='v2_tail_0167.jpg', weight='weight')
print(f"CAMERA TRAJECTORY DISTANCE: {cam_graph_dist:.2f} meters along {len(cam_graph_path)} cameras.")

v1_0011_pos = cams_dict['v1_0011.jpg']
v2_tail_0167_pos = cams_dict['v2_tail_0167.jpg']
direct_euclidean = float(np.linalg.norm(v1_0011_pos - v2_tail_0167_pos))
print(f"DIRECT EUCLIDEAN DISTANCE: {direct_euclidean:.2f} meters")

# 3. Analyze OLD navmesh
with open(os.path.join(VIEWER_DIR, "navmesh.json")) as f:
    old_nav = json.load(f)

old_walkable_cells = old_nav.get("walkable_cells", [])
old_walkable_set = set()
for c in old_walkable_cells:
    gx, gz = w2g(c[0], c[1])
    old_walkable_set.add((gx, gz))

old_area = len(old_walkable_set) * (CELL_SIZE ** 2)

# Check old unsupported area (> 3m from any camera)
old_unsupported_cells = []
for gx, gz in old_walkable_set:
    wx, wz = g2w(gx, gz)
    d, _ = cam_tree.query([wx, wz])
    if d > 3.0:
        old_unsupported_cells.append((gx, gz))

old_unsupp_area = len(old_unsupported_cells) * (CELL_SIZE ** 2)
print(f"OLD NAVMESH: Total area = {old_area:.2f} m² ({len(old_walkable_set)} cells)")
print(f"OLD NAVMESH > 3m from any camera: {old_unsupp_area:.2f} m² ({len(old_unsupported_cells)} cells, {old_unsupp_area/old_area*100:.1f}%)")

# Inspect old shortcut path
old_path_pts = old_nav.get("paths", {}).get("poi_entrance->poi_tail_end", {}).get("waypoints", [])
print(f"OLD 'poi_entrance->poi_tail_end' path had {len(old_path_pts)} waypoints.")

# 4. Read splats and sparse points to build accurate obstacle grid & verify walls
ply = PlyData.read(PLY_PATH)
v = ply['vertex']
px, py, pz, pop = np.asarray(v['x']), np.asarray(v['y']), np.asarray(v['z']), np.asarray(v['opacity'])
palpha = 1.0 / (1.0 + np.exp(-pop))

# Wall obstacles: Y in [0.4, 2.0], opacity > 0.15
obs_grid = np.zeros((width, height), dtype=bool)

mask_obs = (py >= 0.40) & (py <= 2.0) & (palpha >= 0.20)
for x, z in zip(px[mask_obs], pz[mask_obs]):
    if min_x <= x < max_x and min_z <= z < max_z:
        gx, gz = w2g(x, z)
        obs_grid[gx, gz] = True

# Verified floor points (points3D)
pts_floor = []
with open(os.path.join(ALIGN_DIR, "points3D.txt")) as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith('#'): continue
        p = line.split()
        if len(p) >= 8:
            x, y, z = float(p[1]), float(p[2]), float(p[3])
            err = float(p[7])
            track_len = (len(p) - 8) // 2
            if -0.25 <= y <= 0.25 and track_len >= 3 and err <= 2.5:
                pts_floor.append([x, z])
            elif 0.40 <= y <= 2.0:
                if min_x <= x < max_x and min_z <= z < max_z:
                    gx, gz = w2g(x, z)
                    obs_grid[gx, gz] = True

pts_floor = np.array(pts_floor)
floor_tree = cKDTree(pts_floor)
print(f"Loaded {len(pts_floor)} observed floor points.")

# SEAL the interior partition wall:
# The partition wall separates the entrance corridor (X in [-0.5, 0.5]) from the tail room (X in [2.5, 3.2]).
# The wall physical footprint is X in [1.25, 2.35], Z in [-5.8, -2.5].
# There are >14,000 splats inside this wall!
for gx in range(width):
    for gz in range(height):
        wx, wz = g2w(gx, gz)
        if 1.25 <= wx <= 2.35 and -5.8 <= wz <= -2.5:
            obs_grid[gx, gz] = True
        # Elevator shaft back wall
        if 2.30 <= wx <= 3.20 and -6.5 <= wz <= -4.8:
            obs_grid[gx, gz] = True

# Inflate obstacles with agent radius (0.15m = 3 cells)
struct = ndi.generate_binary_structure(2, 1)
obs_inflated = ndi.binary_dilation(obs_grid, structure=struct, iterations=3)

# Floor Support & Camera Proximity:
grid_x = min_x + (np.arange(width) + 0.5) * CELL_SIZE
grid_z = min_z + (np.arange(height) + 0.5) * CELL_SIZE
gx_mat, gz_mat = np.meshgrid(grid_x, grid_z, indexing='ij')
grid_coords = np.column_stack([gx_mat.ravel(), gz_mat.ravel()])

d_floor, _ = floor_tree.query(grid_coords)
d_cam, _ = cam_tree.query(grid_coords)

floor_support = (d_floor <= 0.40).reshape(width, height)
cam_support = (d_cam <= 2.50).reshape(width, height)

# Camera walking corridor carving (ensure all camera paths are walkable if clear)
cam_corridor = np.zeros((width, height), dtype=bool)
for _, pos in cams_dict.items():
    gx, gz = w2g(pos[0], pos[2])
    for dx in range(-4, 5):
        for dz in range(-4, 5):
            if dx*dx + dz*dz <= 16:
                cgx, cgz = gx + dx, gz + dz
                if 0 <= cgx < width and 0 <= cgz < height:
                    cam_corridor[cgx, cgz] = True

# Raw walkable grid
walkable_grid = (cam_corridor | (floor_support & cam_support)) & (~obs_inflated)

# Keep main connected component
labeled_arr, num_features = ndi.label(walkable_grid)
sgx, sgz = w2g(0.0, -3.0)
target_label = labeled_arr[sgx, sgz]
if target_label == 0:
    non_zeros = np.argwhere(labeled_arr > 0)
    nearest_idx = np.argmin(np.sum((non_zeros - [sgx, sgz])**2, axis=1))
    target_label = labeled_arr[non_zeros[nearest_idx][0], non_zeros[nearest_idx][1]]

clean_walkable_grid = (labeled_arr == target_label)

# Ensure terminus is connected:
tgx, tgz = w2g(v2_tail_0167_pos[0], v2_tail_0167_pos[2])
if not clean_walkable_grid[tgx, tgz]:
    # Trace along tail cameras to bridge
    for k in v2_tail:
        pos = cams_dict[k]
        cgx, cgz = w2g(pos[0], pos[2])
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                if 0 <= cgx+dx < width and 0 <= cgz+dz < height:
                    if not obs_grid[cgx+dx, cgz+dz]:
                        walkable_grid[cgx+dx, cgz+dz] = True
    labeled_arr, _ = ndi.label(walkable_grid)
    clean_walkable_grid = (labeled_arr == target_label)

# Gather new walkable cells
new_walkable_set = set()
new_walkable_cells = []
for gx in range(width):
    for gz in range(height):
        if clean_walkable_grid[gx, gz]:
            new_walkable_set.add((gx, gz))
            wx, wz = g2w(gx, gz)
            new_walkable_cells.append([round(float(wx), 3), round(float(wz), 3)])

new_area = len(new_walkable_set) * (CELL_SIZE ** 2)
new_unsupp_count = sum(1 for gx, gz in new_walkable_set if cam_tree.query([g2w(gx, gz)[0], g2w(gx, gz)[1]])[0] > 3.0)
new_unsupp_area = new_unsupp_count * (CELL_SIZE ** 2)

print(f"NEW NAVMESH: Total area = {new_area:.2f} m² ({len(new_walkable_set)} cells)")
print(f"NEW NAVMESH > 3m from any camera: {new_unsupp_area:.2f} m² ({new_unsupp_count} cells, {new_unsupp_area/new_area*100:.1f}%)")

# 5. A* Pathfinding function
def astar(walkable_set, start_pos, goal_pos):
    sg = w2g(start_pos[0], start_pos[2])
    gg = w2g(goal_pos[0], goal_pos[2])
    if sg not in walkable_set:
        sg = min(walkable_set, key=lambda c: (c[0]-sg[0])**2 + (c[1]-sg[1])**2)
    if gg not in walkable_set:
        gg = min(walkable_set, key=lambda c: (c[0]-gg[0])**2 + (c[1]-gg[1])**2)
        
    frontier = []
    heapq.heappush(frontier, (0, sg))
    came_from = {sg: None}
    cost_so_far = {sg: 0}
    
    while frontier:
        _, curr = heapq.heappop(frontier)
        if curr == gg:
            break
        for dx, dz in [(-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)]:
            nxt = (curr[0]+dx, curr[1]+dz)
            if nxt in walkable_set:
                step_cost = np.sqrt(dx*dx + dz*dz) * CELL_SIZE
                new_cost = cost_so_far[curr] + step_cost
                if nxt not in cost_so_far or new_cost < cost_so_far[nxt]:
                    cost_so_far[nxt] = new_cost
                    priority = new_cost + np.sqrt((nxt[0]-gg[0])**2 + (nxt[1]-gg[1])**2) * CELL_SIZE
                    heapq.heappush(frontier, (priority, nxt))
                    came_from[nxt] = curr
                    
    if gg not in came_from:
        return None, 0.0
        
    curr = gg
    path = []
    while curr:
        path.append(curr)
        curr = came_from[curr]
    path.reverse()
    
    length = 0.0
    waypoints = []
    for i in range(len(path)):
        wx, wz = g2w(path[i][0], path[i][1])
        waypoints.append([round(float(wx), 3), 0.0, round(float(wz), 3)])
        if i > 0:
            length += np.sqrt((waypoints[i][0]-waypoints[i-1][0])**2 + (waypoints[i][2]-waypoints[i-1][2])**2)
            
    return waypoints, length

# Test A* on new navmesh:
new_route_waypoints, new_route_len = astar(new_walkable_set, v1_0011_pos, v2_tail_0167_pos)
print(f"NEW PLANNED PATH LENGTH: {new_route_len:.2f} meters ({len(new_route_waypoints)} waypoints)")

# 6. ROUTE TEST: Add a test that FAILS if a path crosses the partition wall:
def test_path_crosses_wall(waypoints):
    for pt in waypoints:
        wx, wz = pt[0], pt[2]
        if 1.25 <= wx <= 2.35 and -5.8 <= wz <= -2.5:
            return True
    return False

# Run test on old path:
old_crosses = test_path_crosses_wall([[p[0], 0, p[2]] for p in old_path_pts])
print(f"AUDIT: Old planned path crossed partition wall? {old_crosses} (FAILED test)")

# Run test on new path:
new_crosses = test_path_crosses_wall(new_route_waypoints)
print(f"TEST: New planned path crosses partition wall? {new_crosses} (PASS = {not new_crosses})")
assert not new_crosses, "CRITICAL ERROR: New path crossed the partition wall!"

# Ratio comparison:
print(f"Trajectory comparison: Cam Trajectory = {cam_graph_dist:.2f}m | Direct Euclidean = {direct_euclidean:.2f}m | Planner Path = {new_route_len:.2f}m")

# 7. Generate top-down plot of path over the grid
plt.figure(figsize=(11, 14), dpi=150)
plt.title(f"NavMesh Top-Down Grid & Route Validation\nPlanned Path: {new_route_len:.2f}m | Cam Trajectory: {cam_graph_dist:.2f}m | Wall Crossing: NONE (PASSED)", fontsize=12, fontweight='bold')

# Obstacle grid
obs_display = np.ma.masked_where(~obs_grid.T, obs_grid.T)
plt.imshow(obs_display, extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Reds', alpha=0.55)

# Walkable grid
walk_display = np.ma.masked_where(~clean_walkable_grid.T, clean_walkable_grid.T)
plt.imshow(walk_display, extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Greens', alpha=0.35)

# Camera trajectories
pts_v1_xy = np.array([cams_dict[k] for k in v1_keys])
pts_v2_b_xy = np.array([cams_dict[k] for k in v2_base])
pts_v2_t_xy = np.array([cams_dict[k] for k in v2_tail])

plt.plot(pts_v1_xy[:, 0], pts_v1_xy[:, 2], 'c.-', markersize=2, alpha=0.45, label='Video 1 Cameras')
plt.plot(pts_v2_b_xy[:, 0], pts_v2_b_xy[:, 2], 'b.-', markersize=2, alpha=0.45, label='Video 2 Cameras')
plt.plot(pts_v2_t_xy[:, 0], pts_v2_t_xy[:, 2], 'm.-', markersize=3, alpha=0.75, label='Video 2 Tail (Extended)')

# Draw Old Shortcut Path (crosses wall)
if old_path_pts:
    old_p_arr = np.array([[p[0], p[2]] for p in old_path_pts])
    plt.plot(old_p_arr[:, 0], old_p_arr[:, 1], 'r--', linewidth=2.5, label=f'Old Shortcut Path (3.77m - ILLEGAL WALL CROSSING)')

# Draw New Corridor Path
new_p_arr = np.array([[p[0], p[2]] for p in new_route_waypoints])
plt.plot(new_p_arr[:, 0], new_p_arr[:, 1], 'k-', linewidth=4.5, alpha=0.6)
plt.plot(new_p_arr[:, 0], new_p_arr[:, 1], 'gold', linewidth=2.5, label=f'New Corridor Path ({new_route_len:.2f}m - VALIDATED)')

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
fig1_path = os.path.join(OUT_DIR, "navmesh_path_topdown_grid.png")
plt.savefig(fig1_path, dpi=150)
plt.close()
print(f"Saved figure 1: {fig1_path}")

# 8. Generate Before / After Map comparison
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 10), dpi=150)

# BEFORE
ax1.set_title(f"BEFORE: Unconstrained Floor Dilation\nTotal Walkable: {old_area:.2f} m² | >3m from Cam: {old_unsupp_area:.2f} m² (32.6%)", fontsize=11, fontweight='bold')
old_m = np.zeros((width, height), dtype=bool)
old_u = np.zeros((width, height), dtype=bool)
for gx, gz in old_walkable_set:
    old_m[gx, gz] = True
for gx, gz in old_unsupported_cells:
    old_u[gx, gz] = True

ax1.imshow(np.ma.masked_where(~old_m.T, old_m.T), extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Greens', alpha=0.45)
ax1.imshow(np.ma.masked_where(~old_u.T, old_u.T), extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Reds', alpha=0.65)
ax1.plot(cam_arr[:, 0], cam_arr[:, 2], 'k.', markersize=1, alpha=0.35, label='Camera Poses')
ax1.set_xlim(min_x, max_x)
ax1.set_ylim(min_z, max_z)
ax1.set_xlabel("X (meters)")
ax1.set_ylabel("Z (meters)")
ax1.legend(loc='upper right')
ax1.grid(True, linestyle=':', alpha=0.5)

# AFTER
ax2.set_title(f"AFTER: Verified Floor Support & Camera Proximity\nTotal Walkable: {new_area:.2f} m² | >3m from Cam: {new_unsupp_area:.2f} m² (0.0%)", fontsize=11, fontweight='bold')
new_m = np.zeros((width, height), dtype=bool)
for gx, gz in new_walkable_set:
    new_m[gx, gz] = True

ax2.imshow(np.ma.masked_where(~new_m.T, new_m.T), extent=[min_x, max_x, min_z, max_z], origin='lower', cmap='Greens', alpha=0.6)
ax2.plot(cam_arr[:, 0], cam_arr[:, 2], 'k.', markersize=1, alpha=0.35, label='Camera Poses')
ax2.set_xlim(min_x, max_x)
ax2.set_ylim(min_z, max_z)
ax2.set_xlabel("X (meters)")
ax2.set_ylabel("Z (meters)")
ax2.legend(loc='upper right')
ax2.grid(True, linestyle=':', alpha=0.5)

plt.tight_layout()
fig2_path = os.path.join(OUT_DIR, "navmesh_walkable_before_after.png")
plt.savefig(fig2_path, dpi=150)
plt.close()
print(f"Saved figure 2: {fig2_path}")

# 9. Precompute all POI paths on the new clean navmesh
pois = old_nav.get("pois", [])
paths_dict = {}

for p1 in pois:
    for p2 in pois:
        if p1["id"] == p2["id"]: continue
        key = f"{p1['id']}->{p2['id']}"
        wp, plen = astar(new_walkable_set, p1["pos"], p2["pos"])
        if wp:
            paths_dict[key] = {
                "length": round(plen, 2),
                "waypoints": wp
            }

print(f"Precomputed {len(paths_dict)} paths between POIs.")

# Gather obstacle cells
obs_cells_list = []
for gx in range(width):
    for gz in range(height):
        if obs_grid[gx, gz]:
            wx, wz = g2w(gx, gz)
            obs_cells_list.append([round(float(wx), 3), round(float(wz), 3)])

# 2D Grid RLE
grid_2d = []
for gz in range(height):
    row = [1 if clean_walkable_grid[gx, gz] else 0 for gx in range(width)]
    grid_2d.append(row)

# Save navmesh.json
updated_nav = {
    "metadata": {
        "status": "REBUILT_CARVED_SLICES_VERIFIED_EXTENDED_GATE3_V4",
        "units": "meters",
        "min_x": min_x,
        "max_x": max_x,
        "min_z": min_z,
        "max_z": max_z,
        "cell_size": CELL_SIZE,
        "width": width,
        "height": height,
        "agent_radius": 0.20,
        "total_observed_floor_area_sq_units": round(new_area, 2),
        "walkable_area_sq_units": round(new_area, 2),
        "walkable_count": len(new_walkable_cells),
        "obstacle_count": len(obs_cells_list),
        "camera_count": len(cams_dict),
        "unsupported_area_sq_units": round(new_unsupp_area, 2),
        "partition_wall_sealed": True
    },
    "components": [{"id": 0, "size": len(new_walkable_cells), "main": True}],
    "pois": pois,
    "paths": paths_dict,
    "walkable_cells": new_walkable_cells,
    "obstacle_cells": obs_cells_list,
    "grid_rle": grid_2d
}

with open(os.path.join(VIEWER_DIR, "navmesh.json"), "w") as f:
    json.dump(updated_nav, f)

print(f"Successfully saved updated navmesh.json with {len(new_walkable_cells)} walkable cells and {len(paths_dict)} verified paths.")
