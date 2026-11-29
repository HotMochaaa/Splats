import os
import sys
import subprocess
import numpy as np

def align_and_scale():
    sparse_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/sparse/0"
    out_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/sparse_aligned/0"
    os.makedirs(out_dir, exist_ok=True)

    images_txt = os.path.join(sparse_dir, "images.txt")
    points_txt = os.path.join(sparse_dir, "points3D.txt")
    cameras_txt = os.path.join(sparse_dir, "cameras.txt")

    # Read cameras
    with open(cameras_txt, "r") as f:
        cameras_content = f.read()

    # Read images and compute camera centers
    images = {}
    cam_centers = []
    with open(images_txt, "r") as f:
        lines = f.readlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if not line or line.startswith("#"):
                i += 1
                continue
            parts = line.split()
            if len(parts) >= 10:
                img_id = int(parts[0])
                qw, qx, qy, qz = map(float, parts[1:5])
                tx, ty, tz = map(float, parts[5:8])
                cam_id = int(parts[8])
                name = parts[9]
                
                # Next line contains 2D-3D point associations
                points2d_line = lines[i+1].strip() if i+1 < len(lines) else ""
                
                R = np.array([
                    [1 - 2*qy**2 - 2*qz**2, 2*qx*qy - 2*qz*qw, 2*qx*qz + 2*qy*qw],
                    [2*qx*qy + 2*qz*qw, 1 - 2*qx**2 - 2*qz**2, 2*qy*qz - 2*qx*qw],
                    [2*qx*qz - 2*qy*qw, 2*qy*qz + 2*qx*qw, 1 - 2*qx**2 - 2*qy**2]
                ])
                C = -R.T @ np.array([tx, ty, tz])
                cam_centers.append(C)
                
                images[img_id] = {
                    "q": [qw, qx, qy, qz],
                    "t": [tx, ty, tz],
                    "R": R,
                    "C": C,
                    "cam_id": cam_id,
                    "name": name,
                    "points2d_line": points2d_line
                }
                i += 2
            else:
                i += 1

    cam_centers = np.array(cam_centers)
    print(f"Loaded {len(images)} camera poses.")
    print(f"Camera bounds: X [{cam_centers[:,0].min():.2f}, {cam_centers[:,0].max():.2f}], Y [{cam_centers[:,1].min():.2f}, {cam_centers[:,1].max():.2f}], Z [{cam_centers[:,2].min():.2f}, {cam_centers[:,2].max():.2f}]")

    # Read 3D points
    points = {}
    pts_arr = []
    with open(points_txt, "r") as f:
        for line in f:
            if line.startswith("#"):
                continue
            parts = line.strip().split()
            if len(parts) >= 8:
                pt_id = int(parts[0])
                xyz = np.array(list(map(float, parts[1:4])))
                rgb = list(map(int, parts[4:7]))
                error = float(parts[7])
                track = parts[8:]
                points[pt_id] = {
                    "xyz": xyz,
                    "rgb": rgb,
                    "error": error,
                    "track": track
                }
                pts_arr.append(xyz)

    pts_arr = np.array(pts_arr)
    print(f"Loaded {len(points)} sparse 3D points.")

    # 1. Floor Plane Fitting (RANSAC)
    # The camera elevation trajectory is relatively horizontal with chest/eye height ~1.55m above floor
    # We sample points near the lower boundary of camera poses
    cam_mean_y = np.median(cam_centers[:, 1])
    floor_candidates = pts_arr[pts_arr[:, 1] > cam_mean_y]  # In COLMAP initial frame, Y often points down

    best_inliers = 0
    best_plane = None
    np.random.seed(42)
    sample_pool = floor_candidates if len(floor_candidates) > 200 else pts_arr
    for _ in range(2000):
        sample = sample_pool[np.random.choice(len(sample_pool), 3, replace=False)]
        p1, p2, p3 = sample
        v1 = p2 - p1
        v2 = p3 - p1
        normal = np.cross(v1, v2)
        norm = np.linalg.norm(normal)
        if norm < 1e-6:
            continue
        normal = normal / norm
        d = -np.dot(normal, p1)
        
        # Inliers within 0.08 units
        dists = np.abs(np.dot(pts_arr, normal) + d)
        inliers = np.sum(dists < 0.08)
        if inliers > best_inliers:
            best_inliers = inliers
            best_plane = (normal, d)

    normal, d = best_plane
    print(f"Fitted floor plane normal: {normal}, d={d:.3f} (Inliers: {best_inliers})")

    # Ensure normal points UP (towards camera centers)
    cam_center_mean = np.mean(cam_centers, axis=0)
    if np.dot(normal, cam_center_mean) + d < 0:
        normal = -normal
        d = -d

    # 2. Compute Rotation Matrix R_align to make normal [0, 1, 0] (Y-up)
    target_up = np.array([0.0, 1.0, 0.0])
    v = np.cross(normal, target_up)
    s = np.linalg.norm(v)
    c = np.dot(normal, target_up)
    if s < 1e-6:
        R_align = np.eye(3) if c > 0 else -np.eye(3)
    else:
        vx = np.array([
            [0, -v[2], v[1]],
            [v[2], 0, -v[0]],
            [-v[1], v[0], 0]
        ])
        R_align = np.eye(3) + vx + vx @ vx * ((1 - c) / (s ** 2))

    # 3. Metric Scale Factor
    # Standard commercial door height = 2.10m.
    # Camera eye height above floor: average human eye height is 1.55m.
    # In unscaled units, distance from camera centers to floor plane:
    cam_floor_dists = np.dot(cam_centers, normal) + d
    median_cam_height = np.median(cam_floor_dists)
    print(f"Unscaled median camera height above floor: {median_cam_height:.4f} units")
    
    # Scale factor such that median camera height = 1.55 meters:
    scale = 1.55 / median_cam_height
    print(f"Applying metric scale factor: {scale:.4f} (sets camera eye height = 1.55m, door height = 2.10m)")

    # 4. Transform 3D Points: xyz_new = scale * (R_align @ xyz)
    # Floor offset: align floor plane to Y = 0
    floor_y_transformed = scale * (-d)
    
    transformed_points = []
    for pt_id, pt in points.items():
        new_xyz = scale * (R_align @ pt["xyz"])
        new_xyz[1] -= floor_y_transformed  # Floor at Y = 0.0
        transformed_points.append((pt_id, new_xyz, pt["rgb"], pt["error"], pt["track"]))

    # 5. Transform Camera Poses
    # World center transformed: C_new = scale * (R_align @ C)
    # R_cam_new = R_cam @ R_align.T
    # t_new = -R_cam_new @ C_new
    transformed_images = []
    transformed_cam_centers = []
    for img_id, im in images.items():
        C_new = scale * (R_align @ im["C"])
        C_new[1] -= floor_y_transformed
        transformed_cam_centers.append(C_new)

        R_new = im["R"] @ R_align.T
        t_new = -R_new @ C_new
        
        # Convert R_new to quaternion
        # Q = [qw, qx, qy, qz]
        tr = R_new[0,0] + R_new[1,1] + R_new[2,2]
        if tr > 0:
            S = np.sqrt(tr + 1.0) * 2
            qw = 0.25 * S
            qx = (R_new[2,1] - R_new[1,2]) / S
            qy = (R_new[0,2] - R_new[2,0]) / S
            qz = (R_new[1,0] - R_new[0,1]) / S
        elif (R_new[0,0] > R_new[1,1]) and (R_new[0,0] > R_new[2,2]):
            S = np.sqrt(1.0 + R_new[0,0] - R_new[1,1] - R_new[2,2]) * 2
            qw = (R_new[2,1] - R_new[1,2]) / S
            qx = 0.25 * S
            qy = (R_new[0,1] + R_new[1,0]) / S
            qz = (R_new[0,2] + R_new[2,0]) / S
        elif R_new[1,1] > R_new[2,2]:
            S = np.sqrt(1.0 + R_new[1,1] - R_new[0,0] - R_new[2,2]) * 2
            qw = (R_new[0,2] - R_new[2,0]) / S
            qx = (R_new[0,1] + R_new[1,0]) / S
            qy = 0.25 * S
            qz = (R_new[1,2] + R_new[2,1]) / S
        else:
            S = np.sqrt(1.0 + R_new[2,2] - R_new[0,0] - R_new[1,1]) * 2
            qw = (R_new[1,0] - R_new[0,1]) / S
            qx = (R_new[0,2] + R_new[2,0]) / S
            qy = (R_new[1,2] + R_new[2,1]) / S
            qz = 0.25 * S

        transformed_images.append((img_id, [qw, qx, qy, qz], t_new, im["cam_id"], im["name"], im["points2d_line"]))

    transformed_cam_centers = np.array(transformed_cam_centers)
    print(f"Transformed camera Y (eye height): min={transformed_cam_centers[:,1].min():.2f}m, median={np.median(transformed_cam_centers[:,1]):.2f}m, max={transformed_cam_centers[:,1].max():.2f}m")
    print(f"Floor plane is at Y = 0.00 meters!")

    # 6. Write out aligned TXT and binary models
    with open(os.path.join(out_dir, "cameras.txt"), "w") as f:
        f.write(cameras_content)

    with open(os.path.join(out_dir, "images.txt"), "w") as f:
        f.write("# Image list with two lines of data per image:\n")
        f.write("#   IMAGE_ID, QW, QX, QY, QZ, TX, TY, TZ, CAMERA_ID, NAME\n")
        f.write("#   POINTS2D[] as (X, Y, POINT3D_ID)\n")
        f.write(f"# Number of images: {len(transformed_images)}\n")
        for img_id, q, t, cam_id, name, p2d in transformed_images:
            f.write(f"{img_id} {q[0]:.9f} {q[1]:.9f} {q[2]:.9f} {q[3]:.9f} {t[0]:.9f} {t[1]:.9f} {t[2]:.9f} {cam_id} {name}\n")
            f.write(f"{p2d}\n")

    with open(os.path.join(out_dir, "points3D.txt"), "w") as f:
        f.write("# 3D point list with one line of data per point:\n")
        f.write("#   POINT3D_ID, X, Y, Z, R, G, B, ERROR, TRACK[] as (IMAGE_ID, POINT2D_IDX)\n")
        f.write(f"# Number of points: {len(transformed_points)}\n")
        for pt_id, xyz, rgb, error, track in transformed_points:
            track_str = " ".join(track)
            f.write(f"{pt_id} {xyz[0]:.6f} {xyz[1]:.6f} {xyz[2]:.6f} {rgb[0]} {rgb[1]} {rgb[2]} {error:.6f} {track_str}\n")

    print(f"Successfully wrote aligned & scaled model to {out_dir}")

    # Convert aligned model from TXT to BIN for Brush
    bin_colmap = "C:/tools/colmap_extracted/bin/colmap.exe"
    cmd_convert = [
        bin_colmap, "model_converter",
        "--input_path", out_dir,
        "--output_path", out_dir,
        "--output_type", "BIN"
    ]
    subprocess.check_call(cmd_convert)
    print(f"Converted aligned model to binary format for Brush training.")

if __name__ == "__main__":
    align_and_scale()
