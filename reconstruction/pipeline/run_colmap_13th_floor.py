import os
import sys
import subprocess
import shutil
import glob
import numpy as np

def run_sfm():
    bin_colmap = "C:/tools/colmap_extracted/bin/colmap.exe"
    workspace = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor"
    images_dir = os.path.join(workspace, "images")
    database_file = os.path.join(workspace, "database.db")
    sparse_dir = os.path.join(workspace, "sparse")
    qa_dir = os.path.join(workspace, "qa")

    os.makedirs(sparse_dir, exist_ok=True)
    os.makedirs(qa_dir, exist_ok=True)

    print("\n--- STEP 1 & 2: SIFT features and Sequential Matching ALREADY COMPLETE in database.db ---")

    # 3. Cross-Video Image Pairs Matching using matches_importer
    print("\n--- STEP 3: Cross-Video Pair Matching (matches_importer) ---")
    pairs_file = os.path.join(workspace, "cross_pairs.txt")
    v1_images = [f"v1_{i:04d}.jpg" for i in range(1, 249)]
    v2_images = [f"v2_{i:04d}.jpg" for i in range(1, 401)]

    pairs = []
    # Cross tie at the red shaft doors (first 30 frames of each)
    for f1 in v1_images[:30]:
        for f2 in v2_images[:30]:
            pairs.append(f"{f1} {f2}")
    
    # Cross tie at the squash court observation area
    for f1 in v1_images[50:80]:
        for f2 in v2_images[20:50]:
            pairs.append(f"{f1} {f2}")

    with open(pairs_file, "w") as f:
        f.write("\n".join(pairs) + "\n")
    print(f"Generated {len(pairs)} cross-video tie pairs in {pairs_file}")

    cmd_pairs = [
        bin_colmap, "matches_importer",
        "--database_path", database_file,
        "--match_list_path", pairs_file,
        "--match_type", "pairs",
        "--FeatureMatching.use_gpu", "0"
    ]
    print(" ".join(cmd_pairs))
    subprocess.check_call(cmd_pairs)

    # 4. Mapper (Sparse 3D Reconstruction)
    print("\n--- STEP 4: Mapper (Sparse 3D Reconstruction) ---")
    cmd_map = [
        bin_colmap, "mapper",
        "--database_path", database_file,
        "--image_path", images_dir,
        "--output_path", sparse_dir
    ]
    print(" ".join(cmd_map))
    subprocess.check_call(cmd_map)

    # 5. Cluster Promotion
    clusters = [d for d in os.listdir(sparse_dir) if os.path.isdir(os.path.join(sparse_dir, d)) and d.isdigit()]
    print(f"\nSparse reconstruction generated clusters: {clusters}")
    if not clusters:
        raise RuntimeError("COLMAP mapper produced 0 clusters!")

    def cluster_size(cid):
        p = os.path.join(sparse_dir, cid, "images.bin")
        return os.path.getsize(p) if os.path.exists(p) else 0

    dominant = max(clusters, key=cluster_size)
    if dominant != "0":
        print(f"Promoting dominant cluster {dominant} -> 0")
        target_0 = os.path.join(sparse_dir, "0")
        src_d = os.path.join(sparse_dir, dominant)
        staging = os.path.join(sparse_dir, "_temp_0")
        if os.path.exists(target_0):
            shutil.move(target_0, staging)
        shutil.copytree(src_d, target_0, dirs_exist_ok=True)
        if os.path.exists(staging):
            shutil.rmtree(staging, ignore_errors=True)

    # 6. Convert Model to TXT
    target_cluster = os.path.join(sparse_dir, "0")
    cmd_convert = [
        bin_colmap, "model_converter",
        "--input_path", target_cluster,
        "--output_path", target_cluster,
        "--output_type", "TXT"
    ]
    print(" ".join(cmd_convert))
    subprocess.check_call(cmd_convert)

    # 7. Model Analysis & Metrics
    images_txt = os.path.join(target_cluster, "images.txt")
    points_txt = os.path.join(target_cluster, "points3D.txt")

    registered_images = 0
    cam_positions = []
    v1_reg = 0
    v2_reg = 0

    with open(images_txt, "r") as f:
        for line in f:
            if line.startswith("#"):
                continue
            parts = line.strip().split()
            if len(parts) >= 10:
                img_name = parts[9]
                if img_name.endswith(".jpg"):
                    registered_images += 1
                    if img_name.startswith("v1_"):
                        v1_reg += 1
                    elif img_name.startswith("v2_"):
                        v2_reg += 1
                    qw, qx, qy, qz = map(float, parts[1:5])
                    tx, ty, tz = map(float, parts[5:8])
                    R = np.array([
                        [1 - 2*qy**2 - 2*qz**2, 2*qx*qy - 2*qz*qw, 2*qx*qz + 2*qy*qw],
                        [2*qx*qy + 2*qz*qw, 1 - 2*qx**2 - 2*qz**2, 2*qy*qz - 2*qx*qw],
                        [2*qx*qz - 2*qy*qw, 2*qy*qz + 2*qx*qw, 1 - 2*qx**2 - 2*qy**2]
                    ])
                    C = -R.T @ np.array([tx, ty, tz])
                    cam_positions.append(C)

    point_count = 0
    errors = []
    points3d_coords = []
    with open(points_txt, "r") as f:
        for line in f:
            if line.startswith("#"):
                continue
            parts = line.strip().split()
            if len(parts) >= 8:
                point_count += 1
                points3d_coords.append([float(parts[1]), float(parts[2]), float(parts[3])])
                errors.append(float(parts[7]))

    mean_error = np.mean(errors) if errors else 0.0

    print("\n=======================================================")
    print("COLMAP RECONSTRUCTION SUMMARY (13th Floor)")
    print(f"  Total Images Registered: {registered_images} / 648")
    print(f"    - Video 1 Registered: {v1_reg} / 248 ({v1_reg/248*100:.1f}%)")
    print(f"    - Video 2 Registered: {v2_reg} / 400 ({v2_reg/400*100:.1f}%)")
    print(f"  Sparse 3D Points: {point_count:,}")
    print(f"  Mean Reprojection Error: {mean_error:.4f} pixels")
    print(f"  Sub-clusters: {len(clusters)} (Dominant cluster {dominant} promoted to sparse/0)")
    print("=======================================================")

    # 8. Render Camera Trajectory & Sparse Point Cloud Screenshot
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt

        cam_positions = np.array(cam_positions)
        points3d_coords = np.array(points3d_coords)

        sub_pts = points3d_coords[np.random.choice(len(points3d_coords), min(15000, len(points3d_coords)), replace=False)]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7), facecolor='#0b0d10')
        ax1.set_facecolor('#0f1318')
        ax2.set_facecolor('#0f1318')

        # Top-down view (X vs Z)
        ax1.scatter(sub_pts[:, 0], sub_pts[:, 2], s=0.3, c='#475569', alpha=0.5, label='Sparse 3D Points')
        ax1.plot(cam_positions[:v1_reg, 0], cam_positions[:v1_reg, 2], 'c.-', markersize=3, linewidth=1, label='Video 1 Path (IMG_4099)')
        ax1.plot(cam_positions[v1_reg:, 0], cam_positions[v1_reg:, 2], 'm.-', markersize=3, linewidth=1, label='Video 2 Path (IMG_4100)')
        ax1.set_title(f"13th Floor: Top-Down Camera Path & Sparse Cloud\n({registered_images} Registered Cameras, {point_count:,} Points)", color='#e2e8f0', fontsize=12)
        ax1.set_xlabel("X (meters/units)", color='#94a3b8')
        ax1.set_ylabel("Z (meters/units)", color='#94a3b8')
        ax1.tick_params(colors='#64748b')
        ax1.legend(facecolor='#1e293b', edgecolor='#334155', labelcolor='#e2e8f0')

        # Elevation view (X vs Y)
        ax2.scatter(sub_pts[:, 0], sub_pts[:, 1], s=0.3, c='#475569', alpha=0.5, label='Sparse 3D Points')
        ax2.plot(cam_positions[:v1_reg, 0], cam_positions[:v1_reg, 1], 'c.-', markersize=3, linewidth=1, label='Video 1 Path')
        ax2.plot(cam_positions[v1_reg:, 0], cam_positions[v1_reg:, 1], 'm.-', markersize=3, linewidth=1, label='Video 2 Path')
        ax2.set_title(f"Elevation Profile (Y-Level Distribution)\nMean Reprojection Error: {mean_error:.3f} px", color='#e2e8f0', fontsize=12)
        ax2.set_xlabel("X (meters/units)", color='#94a3b8')
        ax2.set_ylabel("Y (meters/units)", color='#94a3b8')
        ax2.tick_params(colors='#64748b')
        ax2.legend(facecolor='#1e293b', edgecolor='#334155', labelcolor='#e2e8f0')

        plt.tight_layout()
        plot_path = os.path.join(qa_dir, "colmap_camera_path.png")
        plt.savefig(plot_path, dpi=200, facecolor=fig.get_facecolor(), edgecolor='none')
        plt.close()
        print(f"Generated QA screenshot: {plot_path}")
    except Exception as e:
        print(f"Warning: Failed to render matplotlib plot: {e}")

if __name__ == "__main__":
    run_sfm()
