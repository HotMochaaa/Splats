import os
import sqlite3
import cv2
import numpy as np
import matplotlib.pyplot as plt

def get_sift_keypoints_count(db_path, image_name):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT image_id FROM images WHERE name = ?", (image_name,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return 0
    img_id = row[0]
    cur.execute("SELECT rows FROM keypoints WHERE image_id = ?", (img_id,))
    kp_row = cur.fetchone()
    conn.close()
    return kp_row[0] if kp_row else 0

def analyze_frames():
    images_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/images"
    db_path = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/database.db"
    qa_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/qa"
    os.makedirs(qa_dir, exist_ok=True)

    # 6 samples from v1_0001 - v1_0101 (at ~2.5 fps: frame_num * 0.4 seconds)
    v1_samples = ["v1_0001.jpg", "v1_0020.jpg", "v1_0040.jpg", "v1_0060.jpg", "v1_0080.jpg", "v1_0100.jpg"]
    # 6 samples from v2_0001 - v2_0169
    v2_samples = ["v2_0001.jpg", "v2_0035.jpg", "v2_0070.jpg", "v2_0105.jpg", "v2_0135.jpg", "v2_0165.jpg"]

    all_samples = [("Video 1 (Shaft Entrance)", v1_samples), ("Video 2 (Shaft Entrance & Threshold)", v2_samples)]
    results = []

    sift = cv2.SIFT_create()

    fig, axes = plt.subplots(2, 6, figsize=(20, 8), dpi=150, facecolor='#0b0d10')

    for row_idx, (group_name, sample_list) in enumerate(all_samples):
        for col_idx, img_name in enumerate(sample_list):
            ax = axes[row_idx, col_idx]
            img_path = os.path.join(images_dir, img_name)
            img = cv2.imread(img_path)
            if img is None:
                continue

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            h, w = gray.shape

            # Frame number to approximate timestamp in seconds
            # Sampling was ~2.5 fps -> frame_idx * 0.40s
            f_num = int(img_name.split('_')[1].split('.')[0])
            t_sec = (f_num - 1) * 0.40

            # 1. Blur score (Laplacian variance)
            blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()

            # 2. SIFT feature count (both from DB and fresh SIFT)
            db_kps = get_sift_keypoints_count(db_path, img_name)
            kps = sift.detect(gray, None)
            kp_count = len(kps) if db_kps == 0 else db_kps

            # 3. Mean Optical Flow to next frame
            next_num = f_num + 1
            prefix = img_name.split('_')[0]
            next_name = f"{prefix}_{next_num:04d}.jpg"
            next_path = os.path.join(images_dir, next_name)
            mean_flow = 0.0
            if os.path.exists(next_path):
                next_img = cv2.imread(next_path)
                if next_img is not None:
                    next_gray = cv2.cvtColor(next_img, cv2.COLOR_BGR2GRAY)
                    flow = cv2.calcOpticalFlowFarneback(gray, next_gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                    mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
                    mean_flow = float(np.mean(mag))

            # 4. Glare / saturation score (percentage of pixels > 245)
            glare_pct = float((gray > 245).sum() / (h * w) * 100.0)

            # Store result
            res_entry = {
                "name": img_name,
                "time_sec": round(t_sec, 2),
                "blur": round(blur_score, 1),
                "sift": kp_count,
                "flow": round(mean_flow, 2),
                "glare": round(glare_pct, 2)
            }
            results.append(res_entry)

            # Draw image thumbnail
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            ax.imshow(img_rgb)
            ax.axis('off')
            ax.set_title(
                f"{img_name} (t={t_sec:.1f}s)\nBlur: {blur_score:.0f} | SIFT: {kp_count}\nFlow: {mean_flow:.1f}px | Glare: {glare_pct:.1f}%",
                color='#38bdf8', fontsize=8, pad=5
            )

    plt.suptitle("Frame Diagnostics: SIFT Feature Density, Blur Score & Optical Flow Analysis",
                 color='#ffffff', fontsize=14, fontweight='bold', y=0.98)
    plt.tight_layout()

    out_fig = os.path.join(qa_dir, "failed_segments_analysis.png")
    plt.savefig(out_fig, facecolor='#0b0d10')
    plt.close()
    print(f"Saved diagnostic contact sheet: {out_fig}")

    artifact_fig = "C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/failed_segments_analysis.png"
    import shutil
    shutil.copy2(out_fig, artifact_fig)

    print("\n=== Frame Analysis Table ===")
    print(f"{'Image':<12} | {'Time (s)':<8} | {'Blur Score':<10} | {'SIFT KPs':<8} | {'Flow (px)':<9} | {'Glare %':<8}")
    print("-" * 65)
    for r in results:
        print(f"{r['name']:<12} | {r['time_sec']:<8.1f} | {r['blur']:<10.1f} | {r['sift']:<8} | {r['flow']:<9.2f} | {r['glare']:<8.1f}")

if __name__ == "__main__":
    analyze_frames()
