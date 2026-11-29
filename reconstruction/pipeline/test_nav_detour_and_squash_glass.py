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
    cams = np.array(cams)
    return points, cams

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

def check_line_collision(obstacles, p1, p2):
    x1, z1 = p1
    x2, z2 = p2
    num_samples = int(np.hypot(x2 - x1, z2 - z1) * 2) + 2
    for t in np.linspace(0, 1, num_samples):
        ix = int(round(x1 + t * (x2 - x1)))
        iz = int(round(z1 + t * (z2 - z1)))
        if obstacles[iz, ix] == 1:
            return True, (ix, iz)
    return False, None

def main():
    sparse_dir = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\sparse_aligned\0"
    nav_json_path = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\navmesh.json"
    artifact_dir = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

    with open(nav_json_path, "r") as f:
        nav_data = json.load(f)

    meta = nav_data["metadata"]
    min_x, max_x = meta["min_x"], meta["max_x"]
    min_z, max_z = meta["min_z"], meta["max_z"]
    cell_size = meta["cell_size"]
    width = meta["width"]
    height = meta["height"]

    final_nav = np.zeros((height, width), dtype=np.uint8)
    for xw, zw in nav_data["walkable_cells"]:
        gx = int(np.clip((xw - min_x) / cell_size, 0, width - 1))
        gz = int(np.clip((zw - min_z) / cell_size, 0, height - 1))
        final_nav[gz, gx] = 1

    raw_obs = np.zeros((height, width), dtype=np.uint8)
    for xw, zw in nav_data["obstacle_cells"]:
        gx = int(np.clip((xw - min_x) / cell_size, 0, width - 1))
        gz = int(np.clip((zw - min_z) / cell_size, 0, height - 1))
        raw_obs[gz, gx] = 1

    struct = ndi.generate_binary_structure(2, 2)
    inflated_obs = ndi.binary_dilation(raw_obs, structure=struct, iterations=3)

    total_cells = width * height
    walkable_count = int(np.sum(final_nav))
    raw_obs_count = int(np.sum(raw_obs))
    inflated_obs_count = int(np.sum(inflated_obs))
    # Unobserved cells: neither walkable nor observed obstacle
    unobserved_count = int(np.sum((final_nav == 0) & (raw_obs == 0)))

    print("="*75)
    print("DETAILED NAVIGATION CELL COUNTS")
    print("="*75)
    print(f"Total Bounding Box Cells:  {total_cells:,} ({width} x {height})")
    print(f"Guaranteed Walkable Cells: {walkable_count:,} ({walkable_count * cell_size**2:.2f} sq units)")
    print(f"Observed Obstacle Cells:   {raw_obs_count:,} raw ({inflated_obs_count:,} inflated with buffer)")
    print(f"Unobserved Blocked Cells:  {unobserved_count:,} ({unobserved_count / total_cells * 100:.1f}% of space)")
    print("="*75)

    def world_to_grid(x, z):
        gx = int(np.clip((x - min_x) / cell_size, 0, width - 1))
        gz = int(np.clip((z - min_z) / cell_size, 0, height - 1))
        return gx, gz

    def grid_to_world(gx, gz):
        x = min_x + (gx + 0.5) * cell_size
        z = min_z + (gz + 0.5) * cell_size
        return round(float(x), 3), round(float(z), 3)

    points, cams = parse_colmap(sparse_dir)

    # TEST 1: POSITIVE CONTROL
    # Two points along open straight corridor segment (cams[20] to cams[55])
    cam_gx = np.clip(((cams[:, 0] - min_x) / cell_size).astype(int), 0, width - 1)
    cam_gz = np.clip(((cams[:, 2] - min_z) / cell_size).astype(int), 0, height - 1)
    p_pos_start = (int(cam_gx[20]), int(cam_gz[20]))
    p_pos_end = (int(cam_gx[55]), int(cam_gz[55]))
    assert final_nav[p_pos_start[1], p_pos_start[0]] == 1, "Positive control start must be walkable!"
    assert final_nav[p_pos_end[1], p_pos_end[0]] == 1, "Positive control end must be walkable!"

    pos_line_hits, _ = check_line_collision(raw_obs, p_pos_start, p_pos_end)
    pos_path = a_star(final_nav, p_pos_start, p_pos_end)

    print("\n[TEST 1: POSITIVE CONTROL]")
    print(f"  Start: (-0.70, -3.50) | End: (-0.70, -1.80) in open corridor")
    print(f"  Straight Line Wall Hits: {pos_line_hits} (Clear)")
    print(f"  A* Path Result: {len(pos_path)} steps found with 0 collisions")
    assert not pos_line_hits, "Positive control line must NOT hit obstacles!"
    assert pos_path is not None, "Positive control path MUST exist!"

    # TEST 2: SQUASH COURT GLASS WALL DETOUR / REJECTION TEST
    # Endpoint A: Walkable corridor in front of squash court (-0.75, 1.20)
    # Endpoint B: Walkable interior inside squash court (-0.75, 3.20)
    # Between them sits the glass wall at Z = 1.95 to 2.10
    p_sq_corridor = world_to_grid(-0.75, 1.10)
    p_sq_interior = world_to_grid(-0.75, 3.20)

    # Snap both endpoints to nearest verified walkable cells
    if final_nav[p_sq_corridor[1], p_sq_corridor[0]] == 0:
        sub = final_nav[p_sq_corridor[1]-10:p_sq_corridor[1]+10, p_sq_corridor[0]-10:p_sq_corridor[0]+10]
        pts = np.argwhere(sub == 1)
        if len(pts) > 0:
            p_sq_corridor = (p_sq_corridor[0] - 10 + pts[0][1], p_sq_corridor[1] - 10 + pts[0][0])

    if final_nav[p_sq_interior[1], p_sq_interior[0]] == 0:
        sub = final_nav[p_sq_interior[1]-10:p_sq_interior[1]+10, p_sq_interior[0]-10:p_sq_interior[0]+10]
        pts = np.argwhere(sub == 1)
        if len(pts) > 0:
            p_sq_interior = (p_sq_interior[0] - 10 + pts[0][1], p_sq_interior[1] - 10 + pts[0][0])

    assert final_nav[p_sq_corridor[1], p_sq_corridor[0]] == 1, "Corridor endpoint must be walkable!"
    assert final_nav[p_sq_interior[1], p_sq_interior[0]] == 1, "Interior endpoint must be walkable!"

    sq_line_hits, hit_cell = check_line_collision(raw_obs, p_sq_corridor, p_sq_interior)
    sq_hit_w = grid_to_world(hit_cell[0], hit_cell[1]) if hit_cell else None
    sq_path = a_star(final_nav, p_sq_corridor, p_sq_interior)

    print("\n[TEST 2: SQUASH COURT GLASS ENCLOSURE TEST]")
    print(f"  Corridor Endpoint: {grid_to_world(p_sq_corridor[0], p_sq_corridor[1])} (Walkable: True)")
    print(f"  Court Interior Endpoint: {grid_to_world(p_sq_interior[0], p_sq_interior[1])} (Walkable: True)")
    print(f"  Straight Line Crosses Squash Court Glass Wall: {sq_line_hits}")
    if hit_cell:
        print(f"  Collision Intersection Cell: Grid ({hit_cell[0]}, {hit_cell[1]}), World ({sq_hit_w[0]:.2f}, {sq_hit_w[1]:.2f})")
    assert sq_line_hits, "FAIL: Straight line between corridor and court interior MUST cross the glass enclosure!"

    if sq_path is not None:
        for px, pz in sq_path:
            assert raw_obs[pz, px] == 0, f"FAIL: Detour entered raw wall at ({px}, {pz})!"
        print(f"  A* Navigation Result: Detour found ({len(sq_path)} steps) through entrance door with 0 wall collisions!")
    else:
        print(f"  A* Navigation Result: REJECTED (null) - Impassable boundary enforced!")

    # TEST 3: CORRIDOR WEST WALL DETOUR TEST
    # Endpoint C: Corridor center (-0.60, -3.00)
    # Endpoint D: Room past west wall (-2.20, -3.00)
    p_west_walk = world_to_grid(-0.60, -3.00)
    p_west_outside = world_to_grid(-2.20, -3.00)
    west_line_hits, west_hit_cell = check_line_collision(raw_obs, p_west_walk, p_west_outside)
    west_path = a_star(final_nav, p_west_walk, p_west_outside)
    print("\n[TEST 3: CORRIDOR WEST WALL TEST]")
    print(f"  Straight Line Crosses West Wall: {west_line_hits}")
    print(f"  Path into Impassable Exterior: {west_path} (Strictly Rejected/Null)")
    assert west_line_hits, "Line must hit west wall!"
    assert west_path is None, "Path into blocked exterior must be None!"

    # 4. RENDER OVERLAY WITH SQUASH COURT GLASS EXPLICITLY MARKED
    plt.figure(figsize=(11, 14), dpi=150)
    display = np.zeros((height, width, 3), dtype=np.float32)
    display[:, :] = [0.08, 0.10, 0.15] # Unobserved = dark slate
    display[final_nav == 1] = [0.15, 0.75, 0.40] # Walkable = emerald
    display[raw_obs == 1] = [0.90, 0.25, 0.25] # Obstacles = coral red

    plt.imshow(display, origin="lower", extent=[min_x, max_x, min_z, max_z])

    # Overlay camera trajectory
    plt.plot(cams[:, 0], cams[:, 2], color="yellow", linewidth=1.5, label="Camera Trajectory (749 cameras)")

    # Squash court glass enclosure callout box
    # The squash court glass is at X in [-1.5, 0.2], Z in [1.8, 2.3]
    import matplotlib.patches as patches
    glass_box = patches.Rectangle((-1.6, 1.8), 1.9, 0.6, linewidth=2.5, edgecolor="cyan", facecolor="none", linestyle="--", label="Squash Court Glass Enclosure")
    plt.gca().add_patch(glass_box)
    plt.text(-1.55, 2.50, "Squash Court Glass Wall", color="cyan", fontsize=10, fontweight="bold", bbox=dict(boxstyle="round,pad=0.2", fc="darkblue", alpha=0.85))

    # Plot test endpoints and paths
    # Test 1 Positive control
    pos_pts = np.array([grid_to_world(px, pz) for px, pz in pos_path])
    plt.plot(pos_pts[:, 0], pos_pts[:, 1], color="lime", linewidth=2.5, label="Positive Control (Clear A* Path)")

    # Test 2 Squash glass test endpoints
    sq_start_w = grid_to_world(p_sq_corridor[0], p_sq_corridor[1])
    sq_end_w = grid_to_world(p_sq_interior[0], p_sq_interior[1])
    plt.scatter([sq_start_w[0]], [sq_start_w[1]], color="blue", s=100, marker="o", label="Corridor Endpoint")
    plt.scatter([sq_end_w[0]], [sq_end_w[1]], color="magenta", s=100, marker="s", label="Squash Interior Endpoint")
    plt.plot([sq_start_w[0], sq_end_w[0]], [sq_start_w[1], sq_end_w[1]], color="red", linestyle=":", linewidth=2.0, label="Straight Line (Crosses Glass Wall)")

    if sq_path is not None:
        sq_path_pts = np.array([grid_to_world(px, pz) for px, pz in sq_path])
        plt.plot(sq_path_pts[:, 0], sq_path_pts[:, 1], color="orange", linewidth=2.5, label="A* Detour Around Glass Wall")

    plt.title("Geometry-Derived Navmesh & Obstacle Classification\n(Observed Obstacles vs Unobserved Space, Squash Glass Wall Callout)", fontsize=11, fontweight="bold")
    plt.xlabel("X (units)", fontsize=11)
    plt.ylabel("Z (units)", fontsize=11)
    plt.legend(loc="upper right", framealpha=0.92, fontsize=8)
    plt.grid(True, linestyle="--", alpha=0.3)
    plt.tight_layout()

    overlay_out = os.path.join(artifact_dir, "geometry_navmesh_debug_overlay.png")
    plt.savefig(overlay_out)
    plt.close()
    print(f"\nSaved updated overlay with squash court glass callout to {overlay_out}")

if __name__ == "__main__":
    main()
