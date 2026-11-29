import os
import glob
import cv2
import numpy as np

def curate_dataset():
    v1_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/frames/v1"
    v2_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/frames/v2"
    out_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/images"
    os.makedirs(out_dir, exist_ok=True)

    v1_files = sorted(glob.glob(os.path.join(v1_dir, "*.webp")))
    v2_files = sorted(glob.glob(os.path.join(v2_dir, "*.webp")))

    print(f"Loaded {len(v1_files)} frames from Video 1 (IMG_4099)")
    print(f"Loaded {len(v2_files)} frames from Video 2 (IMG_4100)")

    # 1. Process Video 1 in buckets of 4 (10 fps -> 2.5 fps)
    bucket_size = 4
    v1_selected = []
    v1_scores = []
    for i in range(0, len(v1_files), bucket_size):
        bucket = v1_files[i:i+bucket_size]
        best_file = None
        best_score = -1.0
        for f in bucket:
            img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            score = cv2.Laplacian(img, cv2.CV_64F).var()
            if score > best_score:
                best_score = score
                best_file = f
        if best_file is not None:
            v1_selected.append((best_file, best_score))
            v1_scores.append(best_score)

    print(f"Video 1: Selected {len(v1_selected)} sharpest frames out of {len(v1_files)} (Sharpness mean: {np.mean(v1_scores):.1f})")

    # 2. Process Video 2 in buckets of 4, dropping pedestrian frames >= 1600 (02:40 to 03:04)
    # Frames 1600 to 1842 contain three people walking ahead in the perimeter corridor
    v2_valid_files = v2_files[:1599]
    v2_dropped_pedestrians = len(v2_files) - len(v2_valid_files)
    print(f"Video 2: Dropped {v2_dropped_pedestrians} pedestrian dynamic frames (frames 1600-1842)")

    v2_selected = []
    v2_scores = []
    for i in range(0, len(v2_valid_files), bucket_size):
        bucket = v2_valid_files[i:i+bucket_size]
        best_file = None
        best_score = -1.0
        for f in bucket:
            img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            score = cv2.Laplacian(img, cv2.CV_64F).var()
            if score > best_score:
                best_score = score
                best_file = f
        if best_file is not None:
            v2_selected.append((best_file, best_score))
            v2_scores.append(best_score)

    print(f"Video 2: Selected {len(v2_selected)} sharpest frames out of {len(v2_valid_files)} (Sharpness mean: {np.mean(v2_scores):.1f})")

    # 3. Export curated frames to workspace/13th_floor/images as high-quality JPG
    print(f"\nExporting frames to {out_dir}...")
    count = 0
    for idx, (f, score) in enumerate(v1_selected):
        img = cv2.imread(f)
        out_name = f"v1_{idx+1:04d}.jpg"
        cv2.imwrite(os.path.join(out_dir, out_name), img, [cv2.IMWRITE_JPEG_QUALITY, 96])
        count += 1

    for idx, (f, score) in enumerate(v2_selected):
        img = cv2.imread(f)
        out_name = f"v2_{idx+1:04d}.jpg"
        cv2.imwrite(os.path.join(out_dir, out_name), img, [cv2.IMWRITE_JPEG_QUALITY, 96])
        count += 1

    print(f"\n=======================================================")
    print(f"CURATION COMPLETE: {count} total frames written to images/")
    print(f"  - Video 1 (IMG_4099): {len(v1_selected)} frames")
    print(f"  - Video 2 (IMG_4100): {len(v2_selected)} frames")
    print(f"  - Dynamic Pedestrian Frames Purged: {v2_dropped_pedestrians} frames")
    print(f"  - Comparison to v3D SuperClean (370 frames): {count} frames ({count/370:.2f}x density)")
    print(f"=======================================================")

if __name__ == "__main__":
    curate_dataset()
