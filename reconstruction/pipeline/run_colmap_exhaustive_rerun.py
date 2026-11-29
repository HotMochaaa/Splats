import os
import sys
import glob
import subprocess
import time
import sqlite3

workspace = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor_rerun"
images_dir = os.path.join(workspace, "images")
sparse_dir = os.path.join(workspace, "sparse")
os.makedirs(sparse_dir, exist_ok=True)
db_path = os.path.join(workspace, "database.db")
colmap_bin = "C:/tools/colmap_extracted/bin/colmap.exe"

# Check if features exist
conn = sqlite3.connect(db_path)
c = conn.cursor()
c.execute("SELECT count(*) FROM keypoints")
kp_count = c.fetchone()[0]
conn.close()

print(f"Database contains keypoints for {kp_count} images.", flush=True)

# STEP 3: Exhaustive Matching with Guided Verification
print("\n=== STEP 3: COLMAP Exhaustive Matching with Guided Verification ===", flush=True)
cmd_match = [
    colmap_bin, "exhaustive_matcher",
    "--database_path", db_path,
    "--FeatureMatching.use_gpu", "0",
    "--FeatureMatching.guided_matching", "1"
]
print("Running:", " ".join(cmd_match), flush=True)
t0 = time.time()
subprocess.check_call(cmd_match)
print(f"Exhaustive matching completed in {time.time() - t0:.1f}s", flush=True)

# STEP 4: Sparse Reconstruction (Mapper)
print("\n=== STEP 4: COLMAP Mapper ===", flush=True)
cmd_map = [
    colmap_bin, "mapper",
    "--database_path", db_path,
    "--image_path", images_dir,
    "--output_path", sparse_dir
]
print("Running:", " ".join(cmd_map), flush=True)
t0 = time.time()
subprocess.check_call(cmd_map)
print(f"Mapping completed in {time.time() - t0:.1f}s", flush=True)

# STEP 5: Audit Results
clusters = [d for d in os.listdir(sparse_dir) if os.path.isdir(os.path.join(sparse_dir, d))]
print(f"\n=======================================================", flush=True)
print(f"COLMAP RERUN COMPLETE: Produced {len(clusters)} models: {clusters}", flush=True)

for c in sorted(clusters):
    c_path = os.path.join(sparse_dir, c)
    cmd_conv = [
        colmap_bin, "model_converter",
        "--input_path", c_path,
        "--output_path", c_path,
        "--output_type", "TXT"
    ]
    subprocess.call(cmd_conv)
    
    txt_img = os.path.join(c_path, "images.txt")
    if os.path.exists(txt_img):
        with open(txt_img, "r") as f:
            lines = [l for l in f if not l.startswith("#") and l.strip()]
        names = [lines[i].split()[9] for i in range(0, len(lines), 2)]
        v1_cnt = sum(1 for n in names if n.startswith("v1_"))
        v2_cnt = sum(1 for n in names if n.startswith("v2_"))
        print(f"Model {c}: Total {len(names)} images (V1: {v1_cnt}, V2: {v2_cnt})", flush=True)
print(f"=======================================================", flush=True)
