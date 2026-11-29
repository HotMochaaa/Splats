import os
import shutil
import numpy as np
from scipy.spatial import cKDTree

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
         1 - 2 * qvec[1]**2 - 2 * qvec[2]**2]])

def rotmat2qvec(R):
    Rxx, Ryx, Rzx = R[0, 0], R[1, 0], R[2, 0]
    Rxy, Ryy, Rzy = R[0, 1], R[1, 1], R[2, 1]
    Rxz, Ryz, Rzz = R[0, 2], R[1, 2], R[2, 2]
    K = np.array([
        [Rxx - Ryy - Rzz, 0, 0, 0],
        [Ryx + Rxy, Ryy - Rxx - Rzz, 0, 0],
        [Rzx + Rxz, Rzy + Ryz, Rzz - Rxx - Ryy, 0],
        [Ryz - Rzy, Rzx - Rxz, Rxy - Ryx, Rxx + Ryy + Rzz]]) / 3.0
    vals, vecs = np.linalg.eigh(K)
    qvec = vecs[[3, 0, 1, 2], np.argmax(vals)]
    if qvec[0] < 0:
        qvec *= -1
    return qvec

def main():
    src_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/sparse/2"
    out_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/sparse_aligned/0"
    os.makedirs(out_dir, exist_ok=True)

    # 1. Load cameras
    images_txt = os.path.join(src_dir, "images.txt")
    images = {}
    cam_centers = []
    cam_ups = []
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
            qvec = np.array([float(x) for x in parts[1:5]])
            tvec = np.array([float(x) for x in parts[5:8]])
            cam_id = int(parts[8])
            name = parts[9]
            points2d_line = lines[i+1].strip() if i+1 < len(lines) else ""
            
            R = qvec2rotmat(qvec)
            C = -R.T @ tvec
            cam_centers.append(C)
            cam_ups.append(-R[1, :])
            images[img_id] = {
                "q": qvec, "t": tvec, "R": R, "C": C,
                "cam_id": cam_id, "name": name, "points2d_line": points2d_line
            }
            i += 2
        else:
            i += 1

    cam_centers = np.array(cam_centers)
    cam_ups = np.array(cam_ups)
    median_up = np.median(cam_ups, axis=0)
    median_up /= np.linalg.norm(median_up)
    tree = cKDTree(cam_centers)
    print(f"Loaded {len(images)} camera poses. Gravity UP vector: [{median_up[0]:.4f}, {median_up[1]:.4f}, {median_up[2]:.4f}]")

    # 2. Load and filter points3D
    points_txt = os.path.join(src_dir, "points3D.txt")
    pts_dict = {}
    pts_arr = []
    pt_ids = []
    with open(points_txt, "r") as f:
        for line in f:
            if line.startswith("#") or not line.strip(): continue
            tok = line.strip().split()
            pt_id = int(tok[0])
            xyz = np.array([float(tok[1]), float(tok[2]), float(tok[3])])
            rgb = [int(tok[4]), int(tok[5]), int(tok[6])]
            err = float(tok[7])
            trk = tok[8:]
            pts_dict[pt_id] = {"xyz": xyz, "rgb": rgb, "err": err, "trk": trk}
            pts_arr.append(xyz)
            pt_ids.append(pt_id)

    pts_arr = np.array(pts_arr)
    dists, _ = tree.query(pts_arr)
    keep_mask = dists <= 5.0
    cropped_pts_arr = pts_arr[keep_mask]
    kept_ids = set(np.array(pt_ids)[keep_mask])

    num_total = len(pts_arr)
    num_removed = num_total - len(cropped_pts_arr)
    pct_removed = (num_removed / num_total) * 100
    print(f"STEP 1 RESULT: Total points: {num_total}, Removed stray points: {num_removed} ({pct_removed:.2f}%), Kept: {len(cropped_pts_arr)} ({100-pct_removed:.2f}%) within 5.0 units.")

    # 3. Fit Floor Plane on kept points using gravity-guided RANSAC
    cam_heights = np.dot(cam_centers, median_up)
    median_cam_h = np.median(cam_heights)
    pt_heights = np.dot(cropped_pts_arr, median_up)
    floor_pts = cropped_pts_arr[pt_heights < median_cam_h - 0.3]

    best_inliers = 0
    best_plane = None
    np.random.seed(42)
    for _ in range(5000):
        sample = floor_pts[np.random.choice(len(floor_pts), 3, replace=False)]
        p1, p2, p3 = sample
        normal = np.cross(p2 - p1, p3 - p1)
        norm = np.linalg.norm(normal)
        if norm < 1e-6: continue
        normal /= norm
        if abs(np.dot(normal, median_up)) < 0.85:
            continue
        if np.dot(normal, median_up) < 0:
            normal = -normal
        d = -np.dot(normal, p1)
        ds = np.abs(np.dot(cropped_pts_arr, normal) + d)
        inliers = np.sum(ds < 0.08)
        if inliers > best_inliers:
            best_inliers = inliers
            best_plane = (normal, d)

    normal, d = best_plane
    print(f"Fitted floor plane normal: [{normal[0]:.4f}, {normal[1]:.4f}, {normal[2]:.4f}], d={d:.4f} (inliers: {best_inliers})")

    # 4. Compute Rotation Matrix R_align to make normal [0, 1, 0] (Y-up)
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

    floor_y_rot = -d

    # 5. Transform 3D points
    out_pts_file = os.path.join(out_dir, "points3D.txt")
    with open(out_pts_file, "w") as f:
        f.write("# 3D point list with one line of data per point:\n")
        f.write("#   POINT3D_ID, X, Y, Z, R, G, B, ERROR, TRACK[] as (IMAGE_ID, POINT2D_IDX)\n")
        f.write(f"# Number of points: {len(kept_ids)}, mean track length: 0\n")
        for pt_id in sorted(kept_ids):
            pt = pts_dict[pt_id]
            new_xyz = R_align @ pt["xyz"]
            new_xyz[1] -= floor_y_rot
            rgb_str = " ".join(map(str, pt["rgb"]))
            trk_str = " ".join(pt["trk"])
            f.write(f"{pt_id} {new_xyz[0]:.6f} {new_xyz[1]:.6f} {new_xyz[2]:.6f} {rgb_str} {pt['err']:.6f} {trk_str}\n")

    # 6. Transform Cameras
    out_img_file = os.path.join(out_dir, "images.txt")
    transformed_cam_centers = []
    with open(out_img_file, "w") as f:
        f.write("# Image list with two lines of data per image:\n")
        f.write("#   IMAGE_ID, QW, QX, QY, QZ, TX, TY, TZ, CAMERA_ID, NAME\n")
        f.write("#   POINTS2D[] as (X, Y, POINT3D_ID)\n")
        f.write(f"# Number of images: {len(images)}, mean observations per image: 0\n")
        for img_id in sorted(images.keys()):
            im = images[img_id]
            C_new = R_align @ im["C"]
            C_new[1] -= floor_y_rot
            transformed_cam_centers.append(C_new)

            R_new = im["R"] @ R_align.T
            t_new = -R_new @ C_new
            q_new = rotmat2qvec(R_new)
            f.write(f"{img_id} {q_new[0]:.6f} {q_new[1]:.6f} {q_new[2]:.6f} {q_new[3]:.6f} {t_new[0]:.6f} {t_new[1]:.6f} {t_new[2]:.6f} {im['cam_id']} {im['name']}\n")
            
            parts2d = im["points2d_line"].split()
            filtered_2d = []
            for k in range(0, len(parts2d), 3):
                x, y, pid = parts2d[k], parts2d[k+1], int(parts2d[k+2])
                if pid == -1 or pid in kept_ids:
                    filtered_2d.extend([x, y, str(pid)])
                else:
                    filtered_2d.extend([x, y, "-1"])
            f.write(" ".join(filtered_2d) + "\n")

    transformed_cam_centers = np.array(transformed_cam_centers)
    median_h = np.median(transformed_cam_centers[:, 1])
    min_h = transformed_cam_centers[:, 1].min()
    max_h = transformed_cam_centers[:, 1].max()
    print(f"STEP 2 RESULT: Model aligned to Y-up. Floor plane at Y=0.00 units.")
    print(f"Camera height above floor: min={min_h:.4f}, median={median_h:.4f}, max={max_h:.4f} units (scale=1.000, pure units preserved).")
    print(f"Aligned bounds: X [{transformed_cam_centers[:,0].min():.2f}, {transformed_cam_centers[:,0].max():.2f}], Y [{min_h:.2f}, {max_h:.2f}], Z [{transformed_cam_centers[:,2].min():.2f}, {transformed_cam_centers[:,2].max():.2f}]")

    shutil.copy(os.path.join(src_dir, "cameras.txt"), os.path.join(out_dir, "cameras.txt"))

    colmap_bin = "C:/tools/colmap_extracted/bin/colmap.exe"
    import subprocess
    subprocess.call([colmap_bin, "model_converter", "--input_path", out_dir, "--output_path", out_dir, "--output_type", "BIN"])
    
    ds_sparse = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun/training_dataset/sparse/0"
    os.makedirs(ds_sparse, exist_ok=True)
    for f in os.listdir(out_dir):
        shutil.copy2(os.path.join(out_dir, f), os.path.join(ds_sparse, f))
    print(f"Model synced to training dataset: {ds_sparse}")

if __name__ == "__main__":
    main()
