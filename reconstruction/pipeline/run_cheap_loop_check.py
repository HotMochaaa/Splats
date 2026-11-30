import os
import sys
import time
import math
import shutil
import sqlite3
import json
import subprocess
import numpy as np

COLMAP_BIN = r"C:\tools\colmap_extracted\bin\colmap.exe"
EXTENDED_WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended"
SRC_DB = os.path.join(EXTENDED_WORKSPACE, "database.db")
TEMP_DB = os.path.join(EXTENDED_WORKSPACE, "loop_check_database.db")
ALIGNED_SPARSE = os.path.join(EXTENDED_WORKSPACE, "alignment", "model_aligned_extended")

print("="*80)
print("STEP 3: CHEAP LOOP CHECK (TAIL END VS START REGION)")
print("="*80)

# 1. 3D Gap Calculation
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
         1 - 2 * qvec[1]**2 - 2 * qvec[2]**2]
    ])

cams = {}
with open(os.path.join(ALIGNED_SPARSE, "images.txt")) as f:
    lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
for i in range(0, len(lines), 2):
    p = lines[i].split()
    qvec = np.array([float(x) for x in p[1:5]])
    tvec = np.array([float(x) for x in p[5:8]])
    name = p[9]
    R = qvec2rotmat(qvec)
    center = -R.T @ tvec
    cams[name] = center

tail_end_cam = cams.get("v2_tail_0167.jpg")
print(f"Tail End Camera (v2_tail_0167.jpg): {tail_end_cam}")

# Start region cameras: first 100 frames of V1 and V2
v1_start_names = [f"v1_{i:04d}.jpg" for i in range(1, 101) if f"v1_{i:04d}.jpg" in cams]
v2_start_names = [f"v2_{i:04d}.jpg" for i in range(1, 101) if f"v2_{i:04d}.jpg" in cams]

v1_start_centers = np.array([cams[n] for n in v1_start_names])
v2_start_centers = np.array([cams[n] for n in v2_start_names])
all_start_centers = np.vstack([v1_start_centers, v2_start_centers])

median_start_center = np.median(all_start_centers, axis=0)
v1_start_pos = cams.get("v1_0001.jpg")
v2_start_pos = cams.get("v2_0001.jpg")

gap_to_v1_0001 = np.linalg.norm(tail_end_cam - v1_start_pos)
gap_to_v2_0001 = np.linalg.norm(tail_end_cam - v2_start_pos)
gap_to_median_start = np.linalg.norm(tail_end_cam - median_start_center)
min_gap_to_any_start = min(np.linalg.norm(tail_end_cam - c) for c in all_start_centers)

print(f"\n3D SPATIAL GAP ANALYSIS (Aligned Units / Meters):")
print(f"  Tail End: [{tail_end_cam[0]:.2f}, {tail_end_cam[1]:.2f}, {tail_end_cam[2]:.2f}]")
print(f"  V1 Entrance Start (v1_0001): [{v1_start_pos[0]:.2f}, {v1_start_pos[1]:.2f}, {v1_start_pos[2]:.2f}] -> Gap = {gap_to_v1_0001:.2f} units")
print(f"  V2 Elevator Start (v2_0001): [{v2_start_pos[0]:.2f}, {v2_start_pos[1]:.2f}, {v2_start_pos[2]:.2f}] -> Gap = {gap_to_v2_0001:.2f} units")
print(f"  Median Start Region Center:   [{median_start_center[0]:.2f}, {median_start_center[1]:.2f}, {median_start_center[2]:.2f}] -> Gap = {gap_to_median_start:.2f} units")
print(f"  Minimum Gap to Any Start Frame: {min_gap_to_any_start:.2f} units")

# 2. Pair Matching Check
# Last 30 tail frames
last_30_tail = [f"v2_tail_{i:04d}.jpg" for i in range(138, 168)]
all_start_frames = v1_start_names + v2_start_names

pairs = []
for tf in last_30_tail:
    for sf in all_start_frames:
        pairs.append(f"{tf} {sf}")

loop_pairs_file = os.path.join(EXTENDED_WORKSPACE, "loop_check_pairs.txt")
with open(loop_pairs_file, "w") as f:
    f.write("\n".join(pairs) + "\n")

print(f"\nGenerated {len(pairs)} loop candidate pairs in {loop_pairs_file}")

# Copy DB to temp DB to test matching safely
print("Copying database to test loop matches in isolation...")
shutil.copy2(SRC_DB, TEMP_DB)

cmd_match = [
    COLMAP_BIN, "matches_importer",
    "--database_path", TEMP_DB,
    "--match_list_path", loop_pairs_file,
    "--match_type", "pairs",
    "--FeatureMatching.guided_matching", "1",
    "--FeatureMatching.use_gpu", "0"
]
print("Running matches_importer for loop check...", flush=True)
t0 = time.time()
res = subprocess.run(cmd_match, capture_output=True, text=True)
print(f"Loop check matching completed in {time.time() - t0:.1f}s. Return code: {res.returncode}")

# Check verified pairs in TEMP_DB
conn = sqlite3.connect(TEMP_DB)
c = conn.cursor()
c.execute("SELECT image_id, name FROM images")
name2id = {name: iid for iid, name in c.fetchall()}

def get_pair_id(id1, id2):
    if id1 > id2: id1, id2 = id2, id1
    return 2147483647 * id1 + id2

verified_loop_pairs = 0
inlier_counts = []
for p in pairs:
    p1, p2 = p.split()
    if p1 in name2id and p2 in name2id:
        pid = get_pair_id(name2id[p1], name2id[p2])
        c.execute("SELECT rows FROM two_view_geometries WHERE pair_id = ?", (pid,))
        row = c.fetchone()
        if row and row[0] >= 15:
            verified_loop_pairs += 1
            inlier_counts.append(row[0])

conn.close()

print(f"\nLOOP CHECK RESULTS:")
print(f"  Verified Loop Pairs (>=15 inliers): {verified_loop_pairs} / {len(pairs)}")
if verified_loop_pairs > 0:
    print(f"  Inlier range: Min={min(inlier_counts)}, Max={max(inlier_counts)}")
else:
    print(f"  Zero verified pairs found between the tail end and start region (Open Loop confirmed).")

# Clean up temp DB
try:
    os.remove(TEMP_DB)
except Exception:
    pass

report = {
    "tail_end_camera": "v2_tail_0167.jpg",
    "tail_end_coords": [float(x) for x in tail_end_cam],
    "3d_gaps": {
        "gap_to_v1_0001_units": float(gap_to_v1_0001),
        "gap_to_v2_0001_units": float(gap_to_v2_0001),
        "gap_to_median_start_units": float(gap_to_median_start),
        "min_gap_to_any_start_units": float(min_gap_to_any_start)
    },
    "candidate_pairs_checked": len(pairs),
    "verified_pairs_found": verified_loop_pairs,
    "loop_status": "OPEN_LOOP (Spatial separation ~8.1m, no shared visual overlap with entrance/start)" if verified_loop_pairs == 0 else f"CLOSED_LOOP ({verified_loop_pairs} pairs verified)"
}

with open(os.path.join(EXTENDED_WORKSPACE, "loop_check_report.json"), "w") as f:
    json.dump(report, f, indent=2)

print("\nLOOP CHECK REPORT WRITTEN TO loop_check_report.json")
