import argparse
import base64
import json
import math
import struct
from pathlib import Path


PLY_TYPES = {
    "char": "b",
    "int8": "b",
    "uchar": "B",
    "uint8": "B",
    "short": "h",
    "int16": "h",
    "ushort": "H",
    "uint16": "H",
    "int": "i",
    "int32": "i",
    "uint": "I",
    "uint32": "I",
    "float": "f",
    "float32": "f",
    "double": "d",
    "float64": "d",
}


def read_ply_vertices(ply_path):
    with ply_path.open("rb") as source:
        if source.readline().strip() != b"ply":
            raise ValueError(f"{ply_path} is not a PLY file.")

        vertex_count = None
        properties = []
        is_binary_little_endian = False
        while True:
            line = source.readline()
            if not line:
                raise ValueError(f"{ply_path} has no end_header marker.")
            parts = line.decode("ascii").strip().split()
            if not parts:
                continue
            if parts[0] == "format":
                is_binary_little_endian = parts[1] == "binary_little_endian"
            elif parts[0] == "element" and parts[1] == "vertex":
                vertex_count = int(parts[2])
            elif parts[0] == "property":
                if len(parts) != 3 or parts[1] == "list":
                    raise ValueError("PLY vertex properties must be scalar values.")
                properties.append((parts[2], PLY_TYPES.get(parts[1])))
            elif parts[0] == "end_header":
                break

        if not is_binary_little_endian or vertex_count is None:
            raise ValueError("Expected a binary little-endian PLY with vertex data.")
        if any(ply_type is None for _, ply_type in properties):
            raise ValueError("PLY contains an unsupported scalar property type.")

        property_names = [name for name, _ in properties]
        if any(axis not in property_names for axis in ("x", "y", "z")):
            raise ValueError("PLY vertices must contain x, y, and z properties.")
        coordinate_indices = tuple(property_names.index(axis) for axis in ("x", "y", "z"))
        record = struct.Struct("<" + "".join(ply_type for _, ply_type in properties))

        for _ in range(vertex_count):
            data = source.read(record.size)
            if len(data) != record.size:
                raise ValueError(f"{ply_path} ended before all vertex records were read.")
            values = record.unpack(data)
            yield tuple(values[index] for index in coordinate_indices)


def rotate_point(point, quaternion):
    x, y, z = point
    qx, qy, qz, qw = quaternion
    ix = qw * x + qy * z - qz * y
    iy = qw * y + qz * x - qx * z
    iz = qw * z + qx * y - qy * x
    iw = -qx * x - qy * y - qz * z
    return (
        ix * qw + iw * -qx + iy * -qz - iz * -qy,
        iy * qw + iw * -qy + iz * -qx - ix * -qz,
        iz * qw + iw * -qz + ix * -qy - iy * -qx,
    )


def generate_collision_grid(scene_path, ply_path, output_path, cell_size, collision_radius):
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    bounds = scene.get("bounds")
    quaternion = scene.get("transform", {}).get("quaternion")
    if not bounds or not isinstance(quaternion, list) or len(quaternion) != 4:
        raise ValueError(f"{scene_path} is missing bounds or a scene rotation quaternion.")

    origin = bounds.get("min")
    maximum = bounds.get("max")
    if (not isinstance(origin, list) or len(origin) != 3
            or not isinstance(maximum, list) or len(maximum) != 3
            or any(not math.isfinite(value) for value in origin + maximum)
            or any(maximum[i] <= origin[i] for i in range(3))):
        raise ValueError(f"{scene_path} contains invalid scene bounds.")
    if any(not math.isfinite(value) for value in quaternion):
        raise ValueError(f"{scene_path} contains an invalid rotation quaternion.")
    if not math.isfinite(cell_size) or cell_size <= 0:
        raise ValueError("Cell size must be a positive finite number.")
    if not math.isfinite(collision_radius) or collision_radius <= 0:
        raise ValueError("Collision radius must be a positive finite number.")

    width, height, depth = [
        math.ceil((maximum[axis] - origin[axis]) / cell_size) for axis in range(3)
    ]
    voxel_count = width * height * depth
    blocked_bits = bytearray((voxel_count + 7) // 8)
    radius_squared = collision_radius * collision_radius
    points_in_bounds = 0
    blocked_count = 0

    for point in read_ply_vertices(ply_path):
        if any(not math.isfinite(value) for value in point):
            raise ValueError(f"{ply_path} contains a non-finite vertex.")
        x, y, z = rotate_point(point, quaternion)
        if not all(origin[i] <= (x, y, z)[i] < maximum[i] for i in range(3)):
            continue
        points_in_bounds += 1

        min_x = max(0, math.floor((x - collision_radius - origin[0]) / cell_size))
        max_x = min(width - 1, math.floor((x + collision_radius - origin[0]) / cell_size))
        min_y = max(0, math.floor((y - collision_radius - origin[1]) / cell_size))
        max_y = min(height - 1, math.floor((y + collision_radius - origin[1]) / cell_size))
        min_z = max(0, math.floor((z - collision_radius - origin[2]) / cell_size))
        max_z = min(depth - 1, math.floor((z + collision_radius - origin[2]) / cell_size))

        for grid_y in range(min_y, max_y + 1):
            center_y = origin[1] + (grid_y + 0.5) * cell_size
            dy_squared = (center_y - y) ** 2
            for grid_z in range(min_z, max_z + 1):
                center_z = origin[2] + (grid_z + 0.5) * cell_size
                dz_squared = (center_z - z) ** 2
                for grid_x in range(min_x, max_x + 1):
                    center_x = origin[0] + (grid_x + 0.5) * cell_size
                    if ((center_x - x) ** 2 + dy_squared + dz_squared) > radius_squared:
                        continue

                    index = (grid_y * depth + grid_z) * width + grid_x
                    byte_index = index >> 3
                    bit = 1 << (index & 7)
                    if not blocked_bits[byte_index] & bit:
                        blocked_bits[byte_index] |= bit
                        blocked_count += 1

    if points_in_bounds == 0:
        raise ValueError("No transformed PLY vertices fall inside the scene bounds.")

    collision_data = {
        "metadata": {
            "origin": origin,
            "width": width,
            "height": height,
            "depth": depth,
            "cell_size": cell_size,
            "collision_radius": collision_radius,
            "blocked_count": blocked_count,
            "source": ply_path.name,
            "encoding": "base64-lsb-bitset",
        },
        "blocked_bitset": base64.b64encode(blocked_bits).decode("ascii"),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(collision_data, separators=(",", ":")), encoding="utf-8")
    return points_in_bounds, voxel_count, blocked_count


def main():
    repo_root = Path(__file__).resolve().parents[2]
    scene_dir = repo_root / "viewer" / "public" / "scenes" / "custom-video-v3D"
    parser = argparse.ArgumentParser(description="Generate a voxel collision grid from a SuperClean PLY scene.")
    parser.add_argument("--scene", type=Path, default=scene_dir / "scene.json")
    parser.add_argument("--ply", type=Path, default=scene_dir / "splat" / "scene_superclean.ply")
    parser.add_argument("--output", type=Path, default=scene_dir / "collision.json")
    parser.add_argument("--cell-size", type=float, default=0.05)
    parser.add_argument("--collision-radius", type=float, default=0.12)
    args = parser.parse_args()

    points_in_bounds, voxel_count, blocked_count = generate_collision_grid(
        args.scene, args.ply, args.output, args.cell_size, args.collision_radius
    )
    print(
        f"Generated {args.output}: {blocked_count}/{voxel_count} blocked voxels "
        f"from {points_in_bounds} in-bounds splats."
    )


if __name__ == "__main__":
    main()
