import os
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

def main():
    aligned_file = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/sparse_aligned/0/images.txt'
    qa_dir = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/qa'
    os.makedirs(qa_dir, exist_ok=True)

    cams_v1 = []
    cams_v2 = []

    with open(aligned_file, 'r') as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) >= 10 and (parts[9].endswith('.jpg') or parts[9].endswith('.png')):
                qw, qx, qy, qz = map(float, parts[1:5])
                tx, ty, tz = map(float, parts[5:8])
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
                img_name = parts[9]
                if img_name.startswith('v1_'):
                    cams_v1.append((img_name, c_world))
                elif img_name.startswith('v2_'):
                    cams_v2.append((img_name, c_world))

    cams_v1 = sorted(cams_v1, key=lambda x: x[0])
    cams_v2 = sorted(cams_v2, key=lambda x: x[0])

    p_v1 = np.array([c[1] for c in cams_v1])
    p_v2 = np.array([c[1] for c in cams_v2])

    print(f'V1 poses: {len(p_v1)}, X: [{p_v1[:, 0].min():.2f}, {p_v1[:, 0].max():.2f}], Z: [{p_v1[:, 2].min():.2f}, {p_v1[:, 2].max():.2f}]')
    print(f'V2 poses: {len(p_v2)}, X: [{p_v2[:, 0].min():.2f}, {p_v2[:, 0].max():.2f}], Z: [{p_v2[:, 2].min():.2f}, {p_v2[:, 2].max():.2f}]')

    # Define accurate architectural POI Floor Zone Polygons based on actual trajectory coverage
    poi_zones = [
        {
            "id": "poi_shaft_doors",
            "name": "Red Utility & Fire Shaft Doors (Datum)",
            "poly": [[2.4, -1.2], [4.4, -1.2], [4.4, 0.6], [2.4, 0.6]],
            "center": [3.4, 0.0, -0.3],
            "color": "#ef4444"
        },
        {
            "id": "poi_squash_court",
            "name": "Glass Squash Court Arena",
            "poly": [[0.0, -1.2], [2.4, -1.2], [2.4, 1.8], [0.0, 1.8]],
            "center": [1.2, 0.0, 0.3],
            "color": "#38bdf8"
        },
        {
            "id": "poi_elevator_lobby",
            "name": "Elevator Bank & Central Lobby",
            "poly": [[-3.5, -1.2], [-6.5, -1.2], [-6.5, 1.6], [-3.5, 1.6]],
            "center": [-5.0, 0.0, 0.2],
            "color": "#a855f7"
        },
        {
            "id": "poi_refuge_area",
            "name": "Refuge Area & Emergency Staircase",
            "poly": [[-8.5, -1.2], [-12.0, -1.2], [-12.0, 1.8], [-8.5, 1.8]],
            "center": [-10.2, 0.0, 0.3],
            "color": "#f59e0b"
        },
        {
            "id": "poi_balcony_gallery",
            "name": "Perimeter Balcony Gallery",
            "poly": [[-14.0, -1.2], [-17.2, -1.2], [-17.2, 1.6], [-14.0, 1.6]],
            "center": [-15.6, 0.0, 0.2],
            "color": "#10b981"
        }
    ]

    # Plot
    fig, ax = plt.subplots(figsize=(16, 7), dpi=150, facecolor='#0b0d10')
    ax.set_facecolor('#0f1318')

    # Plot POI Zone Polygons
    for z in poi_zones:
        poly_patch = Polygon(z["poly"], closed=True, facecolor=z["color"], alpha=0.25, edgecolor=z["color"], linewidth=2.0, linestyle='--')
        ax.add_patch(poly_patch)
        ax.plot(z["center"][0], z["center"][2], 'o', color=z["color"], markersize=9, markeredgecolor='#ffffff', markeredgewidth=1.5)
        ax.text(z["center"][0], z["poly"][2][1] + 0.35, z["name"], color='#ffffff', fontsize=10, fontweight='bold', ha='center',
                bbox=dict(boxstyle='round,pad=0.3', facecolor='#151b23', edgecolor=z["color"], alpha=0.9))

    # Plot Camera Paths
    ax.plot(p_v1[:, 0], p_v1[:, 2], color='#06b6d4', linewidth=2.5, label=f'Video 1 Camera Path (103 frames: v1_0102 - v1_0248)', marker='.', markersize=4)
    ax.plot(p_v2[:, 0], p_v2[:, 2], color='#22c55e', linewidth=2.5, label=f'Video 2 Camera Path (222 frames: v2_0170 - v2_0393)', marker='.', markersize=4)

    # Highlight overlap anchor
    ax.scatter([3.8], [-0.85], s=180, facecolor='none', edgecolor='#facc15', linewidth=3.0, zorder=10, label='Shared Video Tie-In (Red Doors)')

    ax.set_title("13th Floor Aligned Coordinate Frame: Camera Trajectories & 5 POI Floor Zone Polygons", color='#ffffff', fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel("Aligned X Axis (units / corridor length: +4.2 to -16.5)", color='#94a3b8', fontsize=11)
    ax.set_ylabel("Aligned Z Axis (units / corridor width: -1.0 to +2.5)", color='#94a3b8', fontsize=11)
    ax.tick_params(colors='#94a3b8')
    ax.grid(True, color='#21262d', linestyle='--', alpha=0.7)
    ax.set_xlim(-18.5, 5.5)
    ax.set_ylim(-2.5, 3.2)
    ax.set_aspect('equal')
    ax.legend(loc='lower left', facecolor='#151b23', edgecolor='#30363d', labelcolor='#e2e8f0', fontsize=10)

    plt.tight_layout()
    out_path = os.path.join(qa_dir, "camera_trajectory_and_poi_zones.png")
    plt.savefig(out_path, facecolor='#0b0d10')
    plt.close()
    print(f"Saved QA plot: {out_path}")

    # Copy to artifacts directory
    artifact_path = "C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/camera_trajectory_and_poi_zones.png"
    import shutil
    shutil.copy2(out_path, artifact_path)
    print(f"Copied to artifact directory: {artifact_path}")

if __name__ == "__main__":
    main()
