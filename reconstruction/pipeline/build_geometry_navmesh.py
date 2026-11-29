import os
import sys
import json
import heapq
import numpy as np
import scipy.ndimage as ndi
import matplotlib.pyplot as plt

def parse_colmap(sparse_dir):
    points_file = os.path.join(sparse_dir, "points3D.txt")
    images_file = os.path.join(sparse_dir, "images.txt")

    points = []
    with open(points_file, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"): continue
            parts = line.split()
            if len(parts) >= 4:
                points.append([float(parts[1]), float(parts[2]), float(parts[3])])
    points = np.array(points)

    cams = []
    cam_names = []
    with open(images_file, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"): continue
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
                cam_names.append(parts[9])
    cams = np.array(cams)
    return points, cams, cam_names

def a_star(nav_grid, start, goal):
    sx, sz = start
    gx, gz = goal
    h, w = nav_grid.shape
    if sx < 0 or sx >= w or sz < 0 or sz >= h or nav_grid[sz, sx] == 0:
        return None
    if gx < 0 or gx >= w or gz < 0 or gz >= h or nav_grid[gz, gx] == 0:
        return None

    frontier = [(0, sx, sz)]
    came_from = {}
    cost_so_far = {(sx, sz): 0}

    neighbors = [
        (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (-1, -1, 1.414)
    ]

    while frontier:
        _, cx, cz = heapq.heappop(frontier)
        if (cx, cz) == (gx, gz):
            break

        for dx, dz, cost in neighbors:
            nx, nz = cx + dx, cz + dz
            if 0 <= nx < w and 0 <= nz < h and nav_grid[nz, nx] == 1:
                new_cost = cost_so_far[(cx, cz)] + cost
                if (nx, nz) not in cost_so_far or new_cost < cost_so_far[(nx, nz)]:
                    cost_so_far[(nx, nz)] = new_cost
                    priority = new_cost + np.hypot(gx - nx, gz - nz)
                    heapq.heappush(frontier, (priority, nx, nz))
                    came_from[(nx, nz)] = (cx, cz)

    if (gx, gz) not in came_from and (sx, sz) != (gx, gz):
        return None

    curr = (gx, gz)
    path = []
    while curr != (sx, sz):
        path.append(curr)
        curr = came_from[curr]
    path.append((sx, sz))
    path.reverse()
    return path

def main():
    base_dir = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
    sparse_dir = os.path.join(base_dir, "sparse_aligned", "0")
    public_scene_dir = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor"
    artifact_dir = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

    points, cams, cam_names = parse_colmap(sparse_dir)
    print(f"Loaded {len(points)} points, {len(cams)} camera poses.")

    cell_size = 0.05
    agent_radius = 0.15 # 3 cells buffer

    min_x = np.min(cams[:, 0]) - 1.5
    max_x = np.max(cams[:, 0]) + 1.5
    min_z = np.min(cams[:, 2]) - 1.5
    max_z = np.max(cams[:, 2]) + 1.5

    width = int(np.ceil((max_x - min_x) / cell_size))
    height = int(np.ceil((max_z - min_z) / cell_size))

    def world_to_grid(x, z):
        gx = int(np.clip((x - min_x) / cell_size, 0, width - 1))
        gz = int(np.clip((z - min_z) / cell_size, 0, height - 1))
        return gx, gz

    def grid_to_world(gx, gz):
        x = min_x + (gx + 0.5) * cell_size
        z = min_z + (gz + 0.5) * cell_size
        return round(float(x), 3), round(float(z), 3)

    cam_gx = np.clip(((cams[:, 0] - min_x) / cell_size).astype(int), 0, width - 1)
    cam_gz = np.clip(((cams[:, 2] - min_z) / cell_size).astype(int), 0, height - 1)

    # 1. Floor points: -0.15 <= Y <= 0.20
    floor_mask = (points[:, 1] >= -0.15) & (points[:, 1] <= 0.20)
    floor_pts = points[floor_mask]
    fl_gx = np.clip(((floor_pts[:, 0] - min_x) / cell_size).astype(int), 0, width - 1)
    fl_gz = np.clip(((floor_pts[:, 2] - min_z) / cell_size).astype(int), 0, height - 1)
    fl_grid = np.zeros((height, width), dtype=int)
    np.add.at(fl_grid, (fl_gz, fl_gx), 1)

    # Reconstructed Floor Plane Support (dilated 0.25m to bridge tile gaps)
    struct = ndi.generate_binary_structure(2, 2)
    walkable_floor = ndi.binary_dilation(fl_grid >= 1, structure=struct, iterations=5)

    # 2. Obstacle points: 0.25 < Y <= 1.80 (walls, columns, doors, glass enclosures)
    obs_mask = (points[:, 1] > 0.25) & (points[:, 1] <= 1.80)
    obs_pts = points[obs_mask]
    obs_gx = np.clip(((obs_pts[:, 0] - min_x) / cell_size).astype(int), 0, width - 1)
    obs_gz = np.clip(((obs_pts[:, 2] - min_z) / cell_size).astype(int), 0, height - 1)
    obs_grid = np.zeros((height, width), dtype=int)
    np.add.at(obs_grid, (obs_gz, obs_gx), 1)

    raw_obs = (obs_grid >= 3).astype(np.uint8)
    infl_obs = ndi.binary_dilation(raw_obs, structure=struct, iterations=3)

    # Real camera trajectory represents physical free space (clearing noise/strap points)
    for cx, cz in zip(cam_gx, cam_gz):
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                if 0 <= cx+dx < width and 0 <= cz+dz < height:
                    raw_obs[cz+dz, cx+dx] = 0
                    infl_obs[cz+dz, cx+dx] = 0
                    walkable_floor[cz+dz, cx+dx] = 1

    # Walkable space: Floor support AND NOT obstacle
    # UNOBSERVED space (outside walkable_floor) is strictly 0 (BLOCKED)
    nav_grid = (walkable_floor == 1) & (infl_obs == 0)

    # Ensure full continuous camera path is walkable
    for cx, cz in zip(cam_gx, cam_gz):
        nav_grid[cz, cx] = 1

    labeled, nf = ndi.label(nav_grid)
    cam_lbls = [labeled[cz, cx] for cx, cz in zip(cam_gx, cam_gz) if labeled[cz, cx] > 0]
    from collections import Counter
    main_lbl = Counter(cam_lbls).most_common(1)[0][0]
    final_nav = (labeled == main_lbl).astype(np.uint8)

    print(f"Final Walkable Cells: {np.sum(final_nav)} (covering {np.sum(final_nav)*cell_size**2:.2f} sq units)")
    print(f"Obstacle Cells: {np.sum(raw_obs)} raw, {np.sum(infl_obs)} inflated")
    print(f"Unobserved / Blocked Cells: {np.sum(final_nav == 0)} ({np.sum(final_nav == 0)/final_nav.size*100:.1f}% of bounding box)")

    # 3. Automated Wall & Unobserved Rejection Tests
    print("\n--- AUTOMATED WALL & UNOBSERVED REJECTION TESTS ---")
    wall_candidates = np.argwhere((raw_obs == 1) & (final_nav == 0))
    test_wall = wall_candidates[len(wall_candidates) // 2]
    wz, wx = test_wall
    wx_w, wz_w = grid_to_world(wx, wz)
    print(f"Selected Test Wall Obstacle at Grid ({wx}, {wz}), World ({wx_w:.2f}, {wz_w:.2f})")

    start_cam = (cam_gx[0], cam_gz[0])

    # Test 1: Navigation directly into a wall cell MUST BE REJECTED
    path_into_wall = a_star(final_nav, start_cam, (wx, wz))
    assert path_into_wall is None, "FAIL: Path planning directly into a wall cell must be rejected!"
    print("PASS 1: Navigation goal directly inside wall cell is strictly REJECTED (returns null).")

    # Test 2: Unobserved cell outside geometry MUST BE REJECTED
    unobserved_candidates = np.argwhere(final_nav == 0)
    unobserved_cell = (int(unobserved_candidates[0][1]), int(unobserved_candidates[0][0]))
    unobs_w = grid_to_world(unobserved_cell[0], unobserved_cell[1])
    assert final_nav[unobserved_cell[1], unobserved_cell[0]] == 0, "Unobserved cell must be 0!"
    path_unobserved = a_star(final_nav, start_cam, unobserved_cell)
    assert path_unobserved is None, "FAIL: Path into unobserved space must be rejected!"
    print(f"PASS 2: Navigation into unobserved space at {unobserved_cell} ({unobs_w[0]:.2f}, {unobs_w[1]:.2f}) is strictly REJECTED (returns null).")

    # Test 3: Path between two corridor waypoints NEVER touches an obstacle
    waypoint_start = (cam_gx[50], cam_gz[50])
    waypoint_end = (cam_gx[200], cam_gz[200])
    corridor_path = a_star(final_nav, waypoint_start, waypoint_end)
    assert corridor_path is not None, "FAIL: Corridor waypoints should be connected!"
    for px, pz in corridor_path:
        assert raw_obs[pz, px] == 0, f"FAIL: Path crossed raw wall at ({px}, {pz})!"
        assert final_nav[pz, px] == 1, f"FAIL: Path entered non-walkable cell at ({px}, {pz})!"
    print(f"PASS 3: A* path ({len(corridor_path)} steps) between waypoints successfully navigated with ZERO wall collisions.")

    # 4. Export navmesh.json
    walkable_list = []
    obstacle_list = []
    for gz in range(height):
        for gx in range(width):
            if final_nav[gz, gx] == 1:
                xw, zw = grid_to_world(gx, gz)
                walkable_list.append([xw, zw])
            elif raw_obs[gz, gx] == 1:
                xw, zw = grid_to_world(gx, gz)
                obstacle_list.append([xw, zw])

    nav_json = {
        "metadata": {
            "min_x": float(min_x),
            "max_x": float(max_x),
            "min_z": float(min_z),
            "max_z": float(max_z),
            "cell_size": float(cell_size),
            "width": width,
            "height": height,
            "agent_radius": float(agent_radius),
            "walkable_count": len(walkable_list),
            "obstacle_count": len(obstacle_list),
            "derivation": "Geometry-derived from floor plane (Y=0.00) & 3D points; unobserved space strictly blocked",
            "units": "units"
        },
        "walkable_cells": walkable_list,
        "obstacle_cells": obstacle_list
    }

    out_json_path = os.path.join(public_scene_dir, "navmesh.json")
    with open(out_json_path, "w") as f:
        json.dump(nav_json, f, indent=2)
    print(f"Wrote updated navmesh.json to {out_json_path} ({len(walkable_list)} walkable, {len(obstacle_list)} obstacles).")

    # 5. Render Debug Nav Overlay Plot
    plt.figure(figsize=(11, 14), dpi=150)
    display_grid = np.zeros((height, width, 3), dtype=np.float32)
    display_grid[:, :] = [0.08, 0.10, 0.15] # Unobserved / blocked = navy
    display_grid[final_nav == 1] = [0.15, 0.75, 0.40] # Walkable = emerald
    display_grid[raw_obs == 1] = [0.90, 0.25, 0.25] # Obstacles = coral red

    plt.imshow(display_grid, origin="lower", extent=[min_x, max_x, min_z, max_z])

    # Overlay camera path
    plt.plot(cams[:, 0], cams[:, 2], color="yellow", linewidth=1.5, label="Camera Trajectory (749 cameras)")
    plt.scatter([cams[0, 0]], [cams[0, 2]], color="cyan", s=80, marker="o", label="Start (Entrance)")
    plt.scatter([cams[-1, 0]], [cams[-1, 2]], color="magenta", s=80, marker="s", label="End (Balcony)")

    # Mark the test wall obstacle
    plt.scatter([wx_w], [wz_w], color="red", s=140, marker="X", edgecolors="white", label=f"Wall Rejection Test ({wx_w:.2f}, {wz_w:.2f})")

    # Mark test path
    path_pts = np.array([grid_to_world(px, pz) for px, pz in corridor_path])
    plt.plot(path_pts[:, 0], path_pts[:, 1], color="white", linestyle="--", linewidth=2.0, label="A* Verified Collision-Free Path")

    plt.title("Geometry-Derived Navmesh & Obstacle Grid\n(Unobserved Space Blocked, Wall Collision Rejected)", fontsize=12, fontweight="bold")
    plt.xlabel("X (units)", fontsize=11)
    plt.ylabel("Z (units)", fontsize=11)
    plt.legend(loc="upper right", framealpha=0.9, fontsize=9)
    plt.grid(True, linestyle="--", alpha=0.3)
    plt.tight_layout()

    overlay_img_path = os.path.join(artifact_dir, "geometry_navmesh_debug_overlay.png")
    plt.savefig(overlay_img_path)
    plt.close()
    print(f"Saved debug nav overlay to {overlay_img_path}")

if __name__ == "__main__":
    main()
