import os
import shutil
import numpy as np
import matplotlib.pyplot as plt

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

    if 'f_dc_0' in lookup:
        c0 = data[:, lookup['f_dc_0']]
        c1 = data[:, lookup['f_dc_1']]
        c2 = data[:, lookup['f_dc_2']]
        rgb = np.clip(0.5 + 0.28209479177387814 * np.stack([c0, c1, c2], axis=-1), 0.0, 1.0)
    elif 'red' in lookup:
        rgb = np.clip(data[:, [lookup['red'], lookup['green'], lookup['blue']]] / 255.0, 0.0, 1.0)
    else:
        rgb = np.ones((len(coords), 3)) * 0.7

    return coords, rgb

def main():
    ply_path = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/splat_test/export_3000.ply"
    qa_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/qa"
    coords, rgb = parse_ply_points_rgb(ply_path)

    views = [
        {"title": "Panel 1: Global Scene Orbit (Azim 30°, Elev 15°)", "azim": 30, "elev": 15},
        {"title": "Panel 2: Global Scene Orbit (Azim 65°, Elev 18°)", "azim": 65, "elev": 18},
        {"title": "Panel 3: Global Scene Orbit (Azim 115°, Elev 15°)", "azim": 115, "elev": 15},
        {"title": "Panel 4: Global Scene Orbit (Azim 150°, Elev 15°)", "azim": 150, "elev": 15}
    ]

    fig, axes = plt.subplots(2, 2, figsize=(16, 12), dpi=150, facecolor='#0b0d10')
    axes = axes.flatten()

    for idx, (ax, v) in enumerate(zip(axes, views)):
        ax.set_facecolor('#0f1318')
        rad_az = np.radians(v["azim"])
        rad_el = np.radians(v["elev"])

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
        proj = coords @ rot.T

        # Depth sort
        order = np.argsort(proj[:, 2])
        p_sorted = proj[order]
        rgb_sorted = rgb[order]

        ax.scatter(p_sorted[:, 0], p_sorted[:, 1], c=rgb_sorted, s=1.8, alpha=0.85, edgecolors='none')
        ax.set_title(v["title"], color='#38bdf8', fontsize=12, fontweight='bold', pad=10)
        ax.axis('off')

    plt.suptitle("3,000-Step Test Run: 95,840 Splats (Global Point Cloud from 4 Orbit Angles)", color='#ffffff', fontsize=15, fontweight='bold', y=0.98)
    plt.tight_layout()

    out_file = os.path.join(qa_dir, "splat_test_3000_multiview.png")
    plt.savefig(out_file, facecolor='#0b0d10')
    plt.close()
    print(f"Render saved: {out_file}")

    artifact_file = "C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/splat_test_3000_multiview.png"
    shutil.copy2(out_file, artifact_file)
    print(f"Copied to artifact: {artifact_file}")

if __name__ == "__main__":
    main()
