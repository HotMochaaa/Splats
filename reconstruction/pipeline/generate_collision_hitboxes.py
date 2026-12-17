from __future__ import annotations

import argparse
import base64
import json
import math
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy import ndimage

from clean_splat import _parse_ply_buffer


def load_ply_xyz(ply_path: Path) -> tuple[list[str], np.ndarray]:
    """Loads x/y/z coordinates from binary or ASCII PLY files."""
    with ply_path.open("rb") as stream:
        header = b""
        while b"end_header\n" not in header:
            chunk = stream.read(1)
            if not chunk:
                raise ValueError(f"premature EOF without 'end_header' in {ply_path}")
            header += chunk

        header_lines = header.decode("ascii").splitlines()
        attrs = [
            line.split()[-1]
            for line in header_lines
            if line.startswith("property ")
        ]
        vertex_count = next(
            int(line.split()[2])
            for line in header_lines
            if line.startswith("element vertex ")
        )
        is_ascii = any(line.startswith("format ascii ") for line in header_lines)

        if is_ascii:
            data = np.asarray(
                [line.split() for line in stream.read().decode("ascii").splitlines() if line.strip()],
                dtype=np.float64,
            )
            if data.shape != (vertex_count, len(attrs)):
                raise ValueError(f"Unexpected ASCII PLY vertex shape in {ply_path}")
            return attrs, data

    _, attrs, mat = _parse_ply_buffer(str(ply_path))
    return attrs, mat


def carve_line(
    blocked: np.ndarray,
    origin: np.ndarray,
    cell_size: float,
    start: np.ndarray,
    end: np.ndarray,
    carve_xz: float,
    y0: int,
    y1: int,
) -> None:
    """Clears a 3D tunnel along an XZ line."""
    height, depth, width = blocked.shape
    delta = end - start
    distance = float(np.linalg.norm(delta))
    if distance <= 1e-6:
        points = [start]
    else:
        steps = max(1, int(math.ceil(distance / cell_size)))
        points = [start + delta * (step / steps) for step in range(steps + 1)]

    rx_c = int(math.ceil(carve_xz / cell_size))
    for point in points:
        cx = int(math.floor((point[0] - origin[0]) / cell_size))
        cz = int(math.floor((point[2] - origin[2]) / cell_size))
        for ddz in range(-rx_c, rx_c + 1):
            for ddx in range(-rx_c, rx_c + 1):
                if (ddx * ddx + ddz * ddz) * (cell_size * cell_size) > carve_xz * carve_xz:
                    continue
                xx, zz = cx + ddx, cz + ddz
                if 0 <= xx < width and 0 <= zz < depth:
                    blocked[y0:y1, zz, xx] = False


def rotate_points(points: np.ndarray, quaternion: list[float]) -> np.ndarray:
    """Rotates Nx3 points by Three.js-convention quaternion [qx, qy, qz, qw]."""
    u = np.asarray(quaternion[:3], dtype=np.float64)
    w = float(quaternion[3])
    t = 2.0 * np.cross(u, points)
    return points + w * t + np.cross(u, t)


def load_camera_centers(images_txt: Path, quaternion: list[float], origin: np.ndarray, maximum: np.ndarray) -> np.ndarray:
    """Loads COLMAP registered camera centers inside scene bounds in Y-up coordinates."""
    if not images_txt.exists():
        return np.empty((0, 3), dtype=np.float64)
    lines = [
        ln.strip()
        for ln in images_txt.read_text(encoding="utf-8", errors="ignore").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    centers = []
    for i in range(0, len(lines), 2):
        toks = lines[i].split()
        if len(toks) < 9:
            continue
        qw, qx, qy, qz = map(float, toks[1:5])
        tx, ty, tz = map(float, toks[5:8])
        rot = np.array([
            [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
            [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
            [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)],
        ])
        centers.append(-rot.T @ np.array([tx, ty, tz], dtype=np.float64))
    if not centers:
        return np.empty((0, 3), dtype=np.float64)
    transformed = rotate_points(np.asarray(centers, dtype=np.float64), quaternion)
    inside = np.all((transformed >= origin) & (transformed <= maximum), axis=1)
    return transformed[inside]


def estimate_walk_floor_delta(solid_pts: np.ndarray, cam_centers: np.ndarray, fallback_delta: float = 0.55) -> float:
    """Estimates vertical offset from camera center down to floor under the walkway."""
    if len(cam_centers) == 0:
        return fallback_delta
    deltas = []
    sample_cams = cam_centers[:: max(1, len(cam_centers) // 60)]
    for cam in sample_cams:
        dx = solid_pts[:, 0] - cam[0]
        dz = solid_pts[:, 2] - cam[2]
        dy = solid_pts[:, 1] - cam[1]
        mask = (dx * dx + dz * dz < 0.36) & (dy < -0.15) & (dy > -2.0)
        if np.any(mask):
            deltas.append(float(-np.median(dy[mask])))
    if not deltas:
        return fallback_delta
    return float(np.median(deltas))


def greedy_decompose_boxes(
    occupied_band: np.ndarray,
    col_y_min: np.ndarray,
    col_y_max: np.ndarray,
    origin: np.ndarray,
    cell_size: float,
    cam_floor_delta: float,
) -> list[dict]:
    """Merges 2D obstacle columns with matching height bands into clean, tight 3D AABB hitboxes."""
    depth, width = occupied_band.shape
    oy = float(origin[1])

    # Coarser 0.45m vertical height quantization merges serrated surface tops cleanly
    # while keeping low interior objects (seats, cabinets, stage) distinct from full walls.
    bin_size = max(0.45, cell_size * 4.0)
    lo_bin = np.where(occupied_band, np.floor(col_y_min * cell_size / bin_size).astype(np.int32), -9999)
    hi_bin = np.where(occupied_band, np.ceil((col_y_max + 1) * cell_size / bin_size).astype(np.int32), -9999)

    visited = np.zeros_like(occupied_band, dtype=bool)
    boxes = []
    tall_thresh = max(0.9, cam_floor_delta * 1.15)

    for z in range(depth):
        for x in range(width):
            if not occupied_band[z, x] or visited[z, x]:
                continue
            lb, hb = lo_bin[z, x], hi_bin[z, x]
            x2 = x
            while (
                x2 + 1 < width
                and occupied_band[z, x2 + 1]
                and not visited[z, x2 + 1]
                and lo_bin[z, x2 + 1] == lb
                and hi_bin[z, x2 + 1] == hb
            ):
                x2 += 1
            z2 = z
            while z2 + 1 < depth:
                row_ok = (
                    np.all(occupied_band[z2 + 1, x : x2 + 1])
                    and not np.any(visited[z2 + 1, x : x2 + 1])
                    and np.all(lo_bin[z2 + 1, x : x2 + 1] == lb)
                    and np.all(hi_bin[z2 + 1, x : x2 + 1] == hb)
                )
                if not row_ok:
                    break
                z2 += 1

            visited[z : z2 + 1, x : x2 + 1] = True
            patch_ymin = float(np.median(col_y_min[z : z2 + 1, x : x2 + 1]))
            patch_ymax = float(np.median(col_y_max[z : z2 + 1, x : x2 + 1]))

            min_x = float(origin[0]) + x * cell_size
            max_x = float(origin[0]) + (x2 + 1) * cell_size
            min_z = float(origin[2]) + z * cell_size
            max_z = float(origin[2]) + (z2 + 1) * cell_size
            min_y = oy + patch_ymin * cell_size
            max_y = oy + (patch_ymax + 1) * cell_size

            wx = max_x - min_x
            wy = max_y - min_y
            wz = max_z - min_z
            if wy < max(0.20, cell_size * 2.0):
                continue
            if (x2 - x + 1) * (z2 - z + 1) <= 2 and wy < 0.65:
                continue

            max_horiz = max(wx, wz)
            kind = "wall" if (wy >= tall_thresh and max_horiz >= 0.40) else "object"
            boxes.append({
                "min": [round(min_x, 4), round(min_y, 4), round(min_z, 4)],
                "max": [round(max_x, 4), round(max_y, 4), round(max_z, 4)],
                "kind": kind,
            })

    return boxes


def generate_collision_and_hitboxes(
    scene_path: Path,
    ply_path: Path,
    output_path: Path,
    images_txt: Path | None,
    cell_size: float,
    collision_radius: float,
    min_alpha: float = 0.08,
) -> dict:
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    origin = np.asarray(scene["bounds"]["min"], dtype=np.float64)
    maximum = np.asarray(scene["bounds"]["max"], dtype=np.float64)
    quaternion = scene["transform"]["quaternion"]

    attrs, mat = load_ply_xyz(ply_path)
    xyz = mat[:, [attrs.index("x"), attrs.index("y"), attrs.index("z")]].astype(np.float64)
    pts = rotate_points(xyz, quaternion)

    in_bounds = np.all((pts >= origin) & (pts < maximum), axis=1)
    keep = in_bounds.copy()
    if "opacity" in attrs:
        opac = 1.0 / (1.0 + np.exp(-mat[:, attrs.index("opacity")]))
        keep &= opac >= min_alpha
    if all(k in attrs for k in ("scale_0", "scale_1", "scale_2")):
        scales = np.exp(mat[:, [attrs.index("scale_0"), attrs.index("scale_1"), attrs.index("scale_2")]])
        max_scale = np.max(scales, axis=1)
        keep &= max_scale <= 0.45

    solid_pts = pts[keep]
    if len(solid_pts) == 0:
        solid_pts = pts[in_bounds]

    width, height, depth = [int(math.ceil((maximum[a] - origin[a]) / cell_size)) for a in range(3)]
    raw_grid = np.zeros((height, depth, width), dtype=bool)

    gx = np.clip(np.floor((solid_pts[:, 0] - origin[0]) / cell_size).astype(np.int32), 0, width - 1)
    gy = np.clip(np.floor((solid_pts[:, 1] - origin[1]) / cell_size).astype(np.int32), 0, height - 1)
    gz = np.clip(np.floor((solid_pts[:, 2] - origin[2]) / cell_size).astype(np.int32), 0, depth - 1)
    raw_grid[gy, gz, gx] = True

    # Prune single-voxel floating dust before inflating collision radius
    neighbor_count = ndimage.convolve(raw_grid.astype(np.uint8), np.ones((3, 3, 3), dtype=np.uint8), mode="constant")
    clean_grid = raw_grid & (neighbor_count >= 2)

    # Inflate solid surface voxels by collision_radius in 3D
    r_cells = max(1, int(math.ceil(collision_radius / cell_size)))
    offs = np.arange(-r_cells, r_cells + 1)
    dy, dz, dx = np.meshgrid(offs, offs, offs, indexing="ij")
    struct = (dx * dx + dy * dy + dz * dz) * (cell_size * cell_size) <= (collision_radius * collision_radius)
    blocked = ndimage.binary_dilation(clean_grid, structure=struct)

    cam_centers = load_camera_centers(images_txt, quaternion, origin, maximum) if images_txt else np.empty((0, 3))
    cam_floor_delta = estimate_walk_floor_delta(solid_pts, cam_centers, fallback_delta=0.55)

    # Always carve walk tunnel along registered camera centers & spawn so walkways remain traversable
    walk_points = list(cam_centers)
    if isinstance(scene.get("spawn", {}).get("position"), list):
        walk_points.append(np.asarray(scene["spawn"]["position"], dtype=np.float64))

    walk_pts = np.asarray(walk_points, dtype=np.float64) if walk_points else np.empty((0, 3))
    carve_dn_m = cam_floor_delta * 0.62
    carve_up_m = 0.28
    if len(walk_pts) > 0:
        carve_xz = max(0.24, collision_radius + 0.10)
        rx_c = int(math.ceil(carve_xz / cell_size))
        y_dn = max(1, int(math.ceil(carve_dn_m / cell_size)))
        y_up = max(1, int(math.ceil(carve_up_m / cell_size)))
        for pt in walk_pts:
            cx = int(math.floor((pt[0] - origin[0]) / cell_size))
            cy = int(math.floor((pt[1] - origin[1]) / cell_size))
            cz = int(math.floor((pt[2] - origin[2]) / cell_size))
            for ddz in range(-rx_c, rx_c + 1):
                for ddx in range(-rx_c, rx_c + 1):
                    if (ddx * ddx + ddz * ddz) * (cell_size * cell_size) > carve_xz * carve_xz:
                        continue
                    xx, zz = cx + ddx, cz + ddz
                    if 0 <= xx < width and 0 <= zz < depth:
                        y0 = max(0, cy - y_dn)
                        y1 = min(height, cy + y_up + 1)
                        blocked[y0:y1, zz, xx] = False

    route_y = float(scene.get("spawn", {}).get("position", [0, 0, 0])[1])
    route_cy = int(math.floor((route_y - origin[1]) / cell_size))
    route_y0 = max(0, route_cy - y_dn)
    route_y1 = min(height, route_cy + y_up + 3)
    for route in scene.get("collisionRoutes", []):
        points = route.get("points") if isinstance(route, dict) else None
        if not isinstance(points, list) or len(points) < 2:
            continue
        route_points = [
            np.asarray([point[0], route_y, point[1]], dtype=np.float64)
            for point in points
            if isinstance(point, list) and len(point) >= 2
        ]
        if len(route_points) < 2:
            continue
        for start, end in zip(route_points, route_points[1:]):
            carve_line(
                blocked, origin, cell_size, start, end,
                carve_xz, route_y0, route_y1,
            )

    # Build local body-height collision boxes excluding floor and ceiling
    xs_world = origin[0] + (np.arange(width) + 0.5) * cell_size
    zs_world = origin[2] + (np.arange(depth) + 0.5) * cell_size
    grid_x, grid_z = np.meshgrid(xs_world, zs_world)
    xz_coords = np.column_stack([grid_x.ravel(), grid_z.ravel()])

    if len(cam_centers) > 0:
        tree = cKDTree(cam_centers[:, [0, 2]])
        _, nn_idx = tree.query(xz_coords, k=1)
        local_cam_y = cam_centers[nn_idx, 1].reshape(depth, width)
    else:
        spawn_y = float(scene.get("spawn", {}).get("position", [0, 0, 0])[1])
        local_cam_y = np.full((depth, width), spawn_y, dtype=np.float64)

    check_below = min(0.45, cam_floor_delta * 0.48)
    check_above = min(0.22, carve_up_m * 0.8)
    body_y_min = local_cam_y - check_below
    body_y_max = local_cam_y + min(0.45, cam_floor_delta * 0.65)
    gy_lo = np.clip(np.floor((body_y_min - origin[1]) / cell_size).astype(np.int32), 0, height - 1)
    gy_hi = np.clip(np.ceil((body_y_max - origin[1]) / cell_size).astype(np.int32), 0, height - 1)

    ys = np.arange(height, dtype=np.int32)[:, None, None]
    in_body_band = (ys >= gy_lo[None, :, :]) & (ys <= gy_hi[None, :, :])
    band_blocked = blocked & in_body_band

    occupied_2d = np.any(band_blocked, axis=0)
    col_y_min = np.where(band_blocked, ys, height).min(axis=0)
    col_y_max = np.where(band_blocked, ys, -1).max(axis=0)

    boxes = greedy_decompose_boxes(occupied_2d, col_y_min, col_y_max, origin, cell_size, cam_floor_delta)

    flat_bits = blocked.astype(np.uint8).ravel()
    packed = np.packbits(flat_bits, bitorder="little").tobytes()
    blocked_count = int(flat_bits.sum())

    collision_data = {
        "metadata": {
            "origin": [round(float(v), 4) for v in origin],
            "width": width,
            "height": height,
            "depth": depth,
            "cell_size": cell_size,
            "collision_radius": collision_radius,
            "cam_floor_delta": round(cam_floor_delta, 4),
            "body_band": [round(check_below, 4), round(check_above, 4)],
            "blocked_count": blocked_count,
            "box_count": len(boxes),
            "source": ply_path.name,
            "encoding": "base64-lsb-bitset",
        },
        "boxes": boxes,
        "blocked_bitset": base64.b64encode(packed).decode("ascii"),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(collision_data, separators=(",", ":")), encoding="utf-8")

    n_obj = sum(1 for b in boxes if b["kind"] == "object")
    n_wall = sum(1 for b in boxes if b["kind"] == "wall")
    return {
        "scene": scene["id"],
        "voxels_total": int(flat_bits.size),
        "blocked_count": blocked_count,
        "boxes_total": len(boxes),
        "boxes_object": n_obj,
        "boxes_wall": n_wall,
        "cam_floor_delta": round(cam_floor_delta, 3),
    }


def main():
    p = argparse.ArgumentParser(description="Generate voxel + 3D AABB object/wall collision hitboxes.")
    p.add_argument("--scene", type=Path, required=True)
    p.add_argument("--ply", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--images-txt", type=Path, default=None)
    p.add_argument("--cell-size", type=float, default=0.10)
    p.add_argument("--collision-radius", type=float, default=0.14)
    p.add_argument("--min-alpha", type=float, default=0.08)
    args = p.parse_args()

    stats = generate_collision_and_hitboxes(
        args.scene, args.ply, args.output, args.images_txt,
        args.cell_size, args.collision_radius, args.min_alpha,
    )
    print(json.dumps(stats), flush=True)


if __name__ == "__main__":
    main()
