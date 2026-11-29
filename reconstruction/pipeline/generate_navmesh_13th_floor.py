import os
import sys
import json
import numpy as np
import scipy.ndimage as ndi
import matplotlib.pyplot as plt

def parse_colmap_sparse(sparse_dir):
    points_file = os.path.join(sparse_dir, "points3D.txt")
    images_file = os.path.join(sparse_dir, "images.txt")

    points = []
    with open(points_file, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 4:
                points.append([float(parts[1]), float(parts[2]), float(parts[3])])
    points = np.array(points)

    cams = []
    with open(images_file, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 10 and (parts[9].endswith(".jpg") or parts[9].endswith(".png")):
                qw, qx, qy, qz = float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])
                tx, ty, tz = float(parts[5]), float(parts[6]), float(parts[7])
                R = np.zeros((3, 3))
                R[0, 0] = 1 - 2*qy**2 - 2*qz**2
                R[0, 1] = 2*qx*qy - 2*qz*qw
                R[0, 2] = 2*qx*qz + 2*qy*qw
                R[1, 0] = 2*qx*qy + 2*qz*qw
                R[1, 1] = 1 - 2*qx**2 - 2*qz**2
                R[1, 2] = 2*qy*qz - 2*qx*qw
                R[2, 0] = 2*qx*qz - 2*qy*qw
                R[2, 1] = 2*qy*qz + 2*qx*qw
                R[2, 2] = 1 - 2*qx**2 - 2*qy**2
                c_world = -R.T @ np.array([tx, ty, tz])
                cams.append(c_world)
    cams = np.array(cams)

    return points, cams

def build_occupancy_grid(points, cams, cell_size=0.05, agent_radius=0.30):
    # Height band for obstacles: 0.20m to 1.80m
    obs_mask = (points[:, 1] >= 0.20) & (points[:, 1] <= 1.80)
    obs_pts = points[obs_mask]

    # Grid bounds from camera trajectory and obstacle points
    all_x = np.concatenate([cams[:, 0], obs_pts[:, 0]])
    all_z = np.concatenate([cams[:, 2], obs_pts[:, 2]])

    # Bound to relevant walkway perimeter
    min_x = np.percentile(all_x, 1) - 1.5
    max_x = np.percentile(all_x, 99) + 1.5
    min_z = np.percentile(all_z, 1) - 1.5
    max_z = np.percentile(all_z, 99) + 1.5

    width = int(np.ceil((max_x - min_x) / cell_size))
    height = int(np.ceil((max_z - min_z) / cell_size))

    grid = np.zeros((height, width), dtype=np.uint8)

    # Bin obstacle points into grid
    obs_gx = np.clip(((obs_pts[:, 0] - min_x) / cell_size).astype(int), 0, width - 1)
    obs_gz = np.clip(((obs_pts[:, 2] - min_z) / cell_size).astype(int), 0, height - 1)

    # Count density per cell
    counts = np.zeros((height, width), dtype=int)
    np.add.at(counts, (obs_gz, obs_gx), 1)
    raw_obstacles = (counts >= 2).astype(np.uint8)

    # Inflate obstacles by agent radius
    inflation_cells = int(np.ceil(agent_radius / cell_size))
    struct = ndi.generate_binary_structure(2, 2)
    inflated_obstacles = ndi.binary_dilation(raw_obstacles, structure=struct, iterations=inflation_cells).astype(np.uint8)

    # Walkable area along camera corridor
    walkable_mask = np.zeros((height, width), dtype=np.uint8)
    cam_gx = np.clip(((cams[:, 0] - min_x) / cell_size).astype(int), 0, width - 1)
    cam_gz = np.clip(((cams[:, 2] - min_z) / cell_size).astype(int), 0, height - 1)

    corridor_cells = int(np.ceil(0.55 / cell_size))
    for cx, cz in zip(cam_gx, cam_gz):
        z0, z1 = max(0, cz - corridor_cells), min(height, cz + corridor_cells + 1)
        x0, x1 = max(0, cx - corridor_cells), min(width, cx + corridor_cells + 1)
        walkable_mask[z0:z1, x0:x1] = 1

    # Final nav walkable space: walkable corridor minus inflated obstacles
    final_nav = (walkable_mask == 1) & (inflated_obstacles == 0)

    # Keep largest connected component to ensure contiguous navigation
    labeled, num_features = ndi.label(final_nav)
    if num_features > 0:
        sizes = ndi.sum(final_nav, labeled, range(1, num_features + 1))
        largest_label = np.argmax(sizes) + 1
        final_nav = (labeled == largest_label).astype(np.uint8)

    meta = {
        "min_x": float(min_x),
        "max_x": float(max_x),
        "min_z": float(min_z),
        "max_z": float(max_z),
        "cell_size": float(cell_size),
        "width": width,
        "height": height,
        "agent_radius": float(agent_radius),
        "inflation_cells": inflation_cells
    }

    return meta, raw_obstacles, inflated_obstacles, final_nav, obs_pts

def astar_search(grid, start_node, goal_node):
    import heapq
    h, w = grid.shape
    sx, sz = start_node
    gx, gz = goal_node

    walkable_pts = np.argwhere(grid == 1) # [z, x]
    if len(walkable_pts) == 0:
        return None

    if not (0 <= sx < w and 0 <= sz < h and grid[sz, sx] == 1):
        dists = (walkable_pts[:, 1] - sx)**2 + (walkable_pts[:, 0] - sz)**2
        best_idx = np.argmin(dists)
        sz, sx = int(walkable_pts[best_idx][0]), int(walkable_pts[best_idx][1])

    if not (0 <= gx < w and 0 <= gz < h and grid[gz, gx] == 1):
        dists = (walkable_pts[:, 1] - gx)**2 + (walkable_pts[:, 0] - gz)**2
        best_idx = np.argmin(dists)
        gz, gx = int(walkable_pts[best_idx][0]), int(walkable_pts[best_idx][1])

    def heuristic(x1, z1, x2, z2):
        return np.hypot(x1 - x2, z1 - z2)

    pq = []
    heapq.heappush(pq, (0, 0, (sx, sz), [(sx, sz)]))
    visited = {}

    while pq:
        f, g, (cx, cz), path = heapq.heappop(pq)
        if (cx, cz) == (gx, gz):
            return path
        if (cx, cz) in visited and visited[(cx, cz)] <= g:
            continue
        visited[(cx, cz)] = g

        for dx, dz in [(-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)]:
            nx, nz = cx + dx, cz + dz
            if 0 <= nx < w and 0 <= nz < h and grid[nz, nx] == 1:
                cost = 1.414 if (dx != 0 and dz != 0) else 1.0
                ng = g + cost
                if (nx, nz) not in visited or ng < visited[(nx, nz)]:
                    nf = ng + heuristic(nx, nz, gx, gz)
                    heapq.heappush(pq, (nf, ng, (nx, nz), path + [(nx, nz)]))
    return None

def smooth_path(path, grid, meta):
    if not path or len(path) <= 2:
        return path
    # Raycast string pulling
    smoothed = [path[0]]
    curr_idx = 0
    while curr_idx < len(path) - 1:
        next_idx = len(path) - 1
        while next_idx > curr_idx + 1:
            x0, z0 = path[curr_idx]
            x1, z1 = path[next_idx]
            # Bresenham / line check
            num_steps = max(abs(x1 - x0), abs(z1 - z0)) * 2
            xs = np.linspace(x0, x1, num_steps + 1).round().astype(int)
            zs = np.linspace(z0, z1, num_steps + 1).round().astype(int)
            if np.all(grid[zs, xs] == 1):
                break
            next_idx -= 1
        smoothed.append(path[next_idx])
        curr_idx = next_idx
    return smoothed

def main():
    sparse_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/sparse_aligned/0"
    qa_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/qa"
    public_scene_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor"
    os.makedirs(qa_dir, exist_ok=True)
    os.makedirs(public_scene_dir, exist_ok=True)

    points, cams = parse_colmap_sparse(sparse_dir)
    print(f"[NavMesh] Loaded {len(points)} sparse points, {len(cams)} camera poses.")

    meta, raw_obs, inflated_obs, final_nav, obs_pts = build_occupancy_grid(points, cams, cell_size=0.05, agent_radius=0.30)
    print(f"[NavMesh] Grid generated: {meta['width']}x{meta['height']} cells ({meta['cell_size']*100:.0f}cm resolution)")

    # POI Definitions anchored to exact registered keyframe clusters (Floor Y = 0.00)
    pois = [
        {"id": "poi_shaft_doors", "name": "Red Utility & Fire Shaft Doors (Datum)", "category": "Entrance & Utility", "pos": [3.40, 0.00, -0.30], "viewPos": [3.40, 1.55, 0.50]},
        {"id": "poi_squash_court", "name": "Glass Squash Court Arena", "category": "Sports & Recreation", "pos": [1.20, 0.00, 0.30], "viewPos": [1.20, 1.55, 1.10]},
        {"id": "poi_elevator_lobby", "name": "Elevator Bank & Central Lobby", "category": "Transit & Vertical Circulation", "pos": [-5.00, 0.00, 0.20], "viewPos": [-5.00, 1.55, 1.00]},
        {"id": "poi_refuge_area", "name": "Refuge Area & Emergency Staircase", "category": "Life Safety & Egress", "pos": [-10.20, 0.00, 0.30], "viewPos": [-10.20, 1.55, 1.10]},
        {"id": "poi_balcony_gallery", "name": "Perimeter Balcony Gallery", "category": "Observation & Architecture", "pos": [-15.60, 0.00, 0.20], "viewPos": [-15.60, 1.55, 1.00]}
    ]

    def world_to_grid(x, z):
        gx = int(np.clip((x - meta["min_x"]) / meta["cell_size"], 0, meta["width"] - 1))
        gz = int(np.clip((z - meta["min_z"]) / meta["cell_size"], 0, meta["height"] - 1))
        return gx, gz

    def grid_to_world(gx, gz):
        x = meta["min_x"] + (gx + 0.5) * meta["cell_size"]
        z = meta["min_z"] + (gz + 0.5) * meta["cell_size"]
        return round(float(x), 3), round(float(z), 3)

    # Compute verified paths between all POIs
    paths_data = {}
    sample_path_pts = None
    for i, p1 in enumerate(pois):
        for j, p2 in enumerate(pois):
            if i >= j: continue
            sg = world_to_grid(p1["pos"][0], p1["pos"][2])
            gg = world_to_grid(p2["pos"][0], p2["pos"][2])
            raw_p = astar_search(final_nav, sg, gg)
            if raw_p:
                sm_p = smooth_path(raw_p, final_nav, meta)
                w_path = [[grid_to_world(x, z)[0], 0.05, grid_to_world(x, z)[1]] for x, z in sm_p]
                # Calculate metric distance and walking ETA (1.4 m/s walking speed)
                dist = sum(np.hypot(w_path[k+1][0] - w_path[k][0], w_path[k+1][2] - w_path[k][2]) for k in range(len(w_path)-1))
                eta_s = dist / 1.4
                paths_data[f"{p1['id']}->{p2['id']}"] = {
                    "from": p1["id"], "to": p2["id"],
                    "waypoints": w_path, "distance_m": round(dist, 2), "eta_seconds": round(eta_s, 1)
                }
                if p1["id"] == "poi-shaft" and p2["id"] == "poi-elevator":
                    sample_path_pts = sm_p

    print(f"[NavMesh] Precomputed {len(paths_data)} optimal obstacle-avoiding paths between POIs.")

    # Export navmesh.json
    navmesh_export = {
        "metadata": meta,
        "grid_rle": final_nav.tolist(),
        "pois": pois,
        "paths": paths_data
    }
    navmesh_path = os.path.join(public_scene_dir, "navmesh.json")
    with open(navmesh_path, "w") as f:
        json.dump(navmesh_export, f, indent=2)
    print(f"[NavMesh] Saved {navmesh_path}")

    # Generate QA Plot
    plt.figure(figsize=(14, 6), dpi=150)
    plt.style.use('dark_background')
    
    # Background: inflated obstacles
    display_grid = np.zeros_like(final_nav, dtype=float)
    display_grid[raw_obs == 1] = 0.9 # bright obstacles
    display_grid[(inflated_obs == 1) & (raw_obs == 0)] = 0.4 # inflation zone
    display_grid[final_nav == 1] = 0.25 # walkable floor

    extent = [meta["min_x"], meta["max_x"], meta["max_z"], meta["min_z"]]
    plt.imshow(display_grid, extent=extent, cmap='magma', aspect='equal')

    # Plot camera trajectory
    plt.plot(cams[:, 0], cams[:, 2], color='#00e5ff', linewidth=1.5, alpha=0.85, label='Camera Walking Trajectory')

    # Plot sample path
    if sample_path_pts:
        sp_world = np.array([grid_to_world(gx, gz) for gx, gz in sample_path_pts])
        plt.plot(sp_world[:, 0], sp_world[:, 1], color='#39ff14', linewidth=3.0, label='A* Nav Path: Shaft -> Elevator Lobby')

    # Plot POIs
    for p in pois:
        plt.plot(p["pos"][0], p["pos"][2], 'o', color='#ff007f', markersize=8)
        plt.text(p["pos"][0] + 0.2, p["pos"][2] + 0.3, p["name"], color='#ffffff', fontsize=9, fontweight='bold',
                 bbox=dict(boxstyle='round,pad=0.2', facecolor='#111118', edgecolor='#ff007f', alpha=0.85))

    plt.title("13th Floor — 5cm Occupancy Grid, Obstacle Inflation (0.3m) & A* NavMesh", fontsize=12, pad=12)
    plt.xlabel("Metric X (meters)")
    plt.ylabel("Metric Z (meters)")
    plt.grid(True, color='#333344', linestyle='--', alpha=0.5)
    plt.legend(loc='upper right', framealpha=0.8)
    plt.tight_layout()

    qa_plot_path = os.path.join(qa_dir, "navmesh_occupancy_grid.png")
    plt.savefig(qa_plot_path)
    plt.close()
    print(f"[QA] Rendered NavMesh plot: {qa_plot_path}")

    # Copy to artifacts directory
    artifact_path = "C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/navmesh_occupancy_grid.png"
    import shutil
    shutil.copy2(qa_plot_path, artifact_path)
    print(f"[Artifact] Copied plot to {artifact_path}")

if __name__ == "__main__":
    main()
