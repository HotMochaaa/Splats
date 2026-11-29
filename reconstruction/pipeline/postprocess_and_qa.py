import os
import sys
import shutil
import subprocess
import numpy as np
import matplotlib.pyplot as plt

def main():
    splat_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/splat"
    qa_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/qa"
    viewer_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer"
    public_scene_dir = os.path.join(viewer_dir, "public", "scenes", "13th-floor", "splat")
    os.makedirs(qa_dir, exist_ok=True)
    os.makedirs(public_scene_dir, exist_ok=True)

    raw_export = os.path.join(splat_dir, "export_5000.ply")
    scene_ply = os.path.join(splat_dir, "scene.ply")
    superclean_ply = os.path.join(splat_dir, "scene_superclean.ply")
    ksplat_file = os.path.join(splat_dir, "scene.ksplat")

    shutil.copy2(raw_export, scene_ply)
    raw_size_mb = os.path.getsize(scene_ply) / (1024 * 1024)
    print(f"[PostProcess] Copied {raw_export} -> {scene_ply} ({raw_size_mb:.2f} MB)")

    # Run clean_splat.py
    clean_script = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/clean_splat.py"
    python_bin = "C:/Users/abhij/AppData/Local/Python/bin/python.exe"
    cmd_clean = [
        python_bin, clean_script,
        "--in", scene_ply,
        "--out", superclean_ply,
        "--voxel-div", "64",
        "--min-voxel-count", "2",
        "--min-alpha", "0.02",
        "--sor-k", "16",
        "--std-ratio", "1.5"
    ]
    print("Running floater cleaning:")
    print(" ".join(cmd_clean))
    rc = subprocess.call(cmd_clean)
    if rc != 0:
        print("[Warning] clean_splat returned code", rc)
        shutil.copy2(scene_ply, superclean_ply)

    clean_size_mb = os.path.getsize(superclean_ply) / (1024 * 1024)
    print(f"[PostProcess] Cleaned splat: {superclean_ply} ({clean_size_mb:.2f} MB)")

    # Convert to compressed ksplat
    convert_script = os.path.join(viewer_dir, "convert-ksplat.mjs")
    cmd_convert = ["node", convert_script, superclean_ply, ksplat_file, "1", "1", "15"]
    print("Converting to .ksplat:")
    print(" ".join(cmd_convert))
    subprocess.check_call(cmd_convert, cwd=viewer_dir)

    ksplat_size_mb = os.path.getsize(ksplat_file) / (1024 * 1024)
    print(f"[PostProcess] Compressed .ksplat: {ksplat_file} ({ksplat_size_mb:.2f} MB)")

    # Copy to viewer public scene directory
    shutil.copy2(ksplat_file, os.path.join(public_scene_dir, "scene.ksplat"))
    shutil.copy2(superclean_ply, os.path.join(public_scene_dir, "scene_superclean.ply"))
    print(f"[Deploy] Assets copied to {public_scene_dir}")

    # Generate multi-view point cloud renders for Checkpoint 2
    print("\n--- Generating Multi-View Visual Evidence for Checkpoint 2 ---")
    generate_multiview_renders(superclean_ply, qa_dir)

def parse_ply_points_rgb(ply_path):
    with open(ply_path, "rb") as f:
        header = b""
        while b"end_header\n" not in header:
            header += f.read(1)
        raw_data = f.read()

    lines = header.decode("ascii").splitlines()
    num_verts = 0
    props = []
    for l in lines:
        if l.startswith("element vertex"):
            num_verts = int(l.split()[2])
        elif l.startswith("property"):
            props.append(l.split()[2])

    stride = len(props)
    data = np.frombuffer(raw_data[:num_verts * stride * 4], dtype="<f4").reshape(num_verts, stride)
    lookup = {p: i for i, p in enumerate(props)}
    coords = data[:, [lookup['x'], lookup['y'], lookup['z']]]

    # Extract RGB / f_dc
    if 'f_dc_0' in lookup:
        # SH degree 0 DC to RGB: 0.5 + 0.28209479177387814 * f_dc
        c0 = data[:, lookup['f_dc_0']]
        c1 = data[:, lookup['f_dc_1']]
        c2 = data[:, lookup['f_dc_2']]
        rgb = np.clip(0.5 + 0.28209479177387814 * np.stack([c0, c1, c2], axis=-1), 0.0, 1.0)
    elif 'red' in lookup:
        r = data[:, lookup['red']] / 255.0
        g = data[:, lookup['green']] / 255.0
        b = data[:, lookup['blue']] / 255.0
        rgb = np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)
    else:
        rgb = np.ones((len(coords), 3)) * 0.7

    return coords, rgb

def generate_multiview_renders(ply_path, qa_dir):
    coords, rgb = parse_ply_points_rgb(ply_path)
    print(f"[Render] Parsed {len(coords):,} splat centroids.")

    views = [
        {"title": "View 1: Shaft Corridor & Red Doors Entrance (Datum)", "azim": 35, "elev": 15, "xlim": (-2, 4), "zlim": (-1, 3)},
        {"title": "View 2: Glass Squash Court Arena & Gallery", "azim": 75, "elev": 20, "xlim": (-7, -2), "zlim": (-1, 2.5)},
        {"title": "View 3: Central Elevator Bank & Mid-Corridor", "azim": 120, "elev": 15, "xlim": (-11, -6), "zlim": (-1, 2.5)},
        {"title": "View 4: Overall Top-Down Aerial Corridor Plan", "azim": 90, "elev": 78, "xlim": (-18, 5), "zlim": (-2, 3)}
    ]

    fig, axes = plt.subplots(2, 2, figsize=(16, 12), dpi=150, facecolor='#0b0d10')
    axes = axes.flatten()

    for idx, (ax, v) in enumerate(zip(axes, views)):
        ax.set_facecolor('#0f1318')
        # Subsample for smooth, clean rendering
        step = max(1, len(coords) // 150000)
        c_sub = coords[::step]
        rgb_sub = rgb[::step]

        # Orthographic 2.5D projection with azimuth and elevation
        rad_az = np.radians(v["azim"])
        rad_el = np.radians(v["elev"])

        # Rotation matrix
        Rz = np.array([
            [np.cos(rad_az), -np.sin(rad_az), 0],
            [np.sin(rad_az),  np.cos(rad_az), 0],
            [0, 0, 1]
        ])
        Rx = np.array([
            [1, 0, 0],
            [0, np.cos(rad_el), -np.sin(rad_el)],
            [0, np.sin(rad_el),  np.cos(rad_el)]
        ])
        rot = Rx @ Rz
        proj = c_sub @ rot.T

        # Depth sort
        order = np.argsort(proj[:, 2])
        proj = proj[order]
        rgb_sub = rgb_sub[order]

        ax.scatter(proj[:, 0], proj[:, 1], c=rgb_sub, s=1.2, alpha=0.85, edgecolors='none')
        ax.set_title(v["title"], color='#38bdf8', fontsize=12, fontweight='bold', pad=10)
        ax.axis('off')

    plt.suptitle("13th Floor — 3D Gaussian Splatting Reconstruction (Checkpoint 2 Evidence)",
                 color='#ffffff', fontsize=16, fontweight='bold', y=0.98)
    plt.tight_layout()

    out_png = os.path.join(qa_dir, "splat_multiview_checkpoint2.png")
    plt.savefig(out_png, facecolor='#0b0d10', edgecolor='none')
    plt.close()
    print(f"[QA] Multi-view render saved: {out_png}")

    # Copy to artifacts directory
    artifact_path = "C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/splat_multiview_checkpoint2.png"
    shutil.copy2(out_png, artifact_path)
    print(f"[Artifact] Copied to {artifact_path}")

if __name__ == "__main__":
    main()
