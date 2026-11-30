import os
import sys
import numpy as np

# 1. Camera heights from aligned extended model
SPARSE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\alignment\model_aligned_extended"
IMAGES_TXT = os.path.join(SPARSE_DIR, "images.txt")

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

cams = []
with open(IMAGES_TXT) as f:
    for line in f:
        p = line.strip().split()
        if len(p) >= 10 and p[9].endswith(".jpg"):
            qw, qx, qy, qz = [float(x) for x in p[1:5]]
            tx, ty, tz = [float(x) for x in p[5:8]]
            R = qvec2rotmat([qw, qx, qy, qz])
            C = -R.T @ np.array([tx, ty, tz])
            cams.append(C)

cams = np.array(cams)
print("="*80)
print(f"916 CAMERAS IN ALIGNED EXTENDED MODEL (Y HEIGHT ANALYSIS):")
print(f"  Count:  {len(cams)}")
print(f"  Min Y:  {np.min(cams[:, 1]):.4f} units")
print(f"  Mean Y: {np.mean(cams[:, 1]):.4f} units")
print(f"  Max Y:  {np.max(cams[:, 1]):.4f} units")
print(f"  Height range within [1.1, 1.5]? {np.all((cams[:, 1] >= 1.1) & (cams[:, 1] <= 1.5))}")
print("="*80)

# 2. Gate 3 Splat Y bounds
PLY_PATH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended\scene_gate3_aligned_v2.ply"

# Read binary PLY coordinates
print(f"\nAnalyzing Splats in {PLY_PATH}...")
header_lines = 0
num_verts = 0
with open(PLY_PATH, "rb") as f:
    while True:
        line = f.readline().decode("latin1", errors="ignore").strip()
        header_lines += 1
        if line.startswith("element vertex"):
            num_verts = int(line.split()[2])
        if line == "end_header":
            break

print(f"Header lines: {header_lines}, Vertices: {num_verts:,}")

# Let's read x, y, z float32 per vertex
# We can read first 3 floats (12 bytes) per vertex using struct or numpy memmap
# Since PLY properties usually start with x, y, z (float32 each)
# Let's verify property types from header
prop_types = []
with open(PLY_PATH, "rb") as f:
    for _ in range(header_lines):
        line = f.readline().decode("latin1", errors="ignore").strip()
        if line.startswith("property"):
            prop_types.append(line.split())

stride = 0
type_map = {"float": 4, "double": 8, "uchar": 1, "uint": 4, "int": 4}
for pt in prop_types:
    stride += type_map.get(pt[1], 4)

print(f"Vertex stride: {stride} bytes, properties count: {len(prop_types)}")

# Read all XYZ
y_vals = []
with open(PLY_PATH, "rb") as f:
    # Skip header
    for _ in range(header_lines):
        f.readline()
    
    # Read chunks
    chunk_size = 50000
    for _ in range(0, num_verts, chunk_size):
        n_read = min(chunk_size, num_verts - len(y_vals))
        raw = f.read(n_read * stride)
        if not raw:
            break
        # x is 0..4, y is 4..8, z is 8..12
        arr = np.frombuffer(raw, dtype=np.float32)
        # arr has shape (n_read * (stride//4),) if all float32
        # let's extract y per stride
        # if all properties are float:
        floats_per_vert = stride // 4
        y_chunk = arr[1::floats_per_vert]
        y_vals.extend(y_chunk)

y_vals = np.array(y_vals)
print(f"Extracted {len(y_vals):,} splat Y values.")

# Compute scene percentiles near camera trajectory
# Focus on splats within horizontal bounding box of camera trajectory +/- 2.0m
min_x, max_x = np.min(cams[:, 0]) - 2.0, np.max(cams[:, 0]) + 2.0
min_z, max_z = np.min(cams[:, 2]) - 2.0, np.max(cams[:, 2]) + 2.0

print(f"\nGATE 3 ALIGNED V2 SPLAT GEOMETRY BOUNDS:")
print(f"  1st Percentile (Floor base):      {np.percentile(y_vals, 1):.3f} units")
print(f"  5th Percentile (Floor surface):   {np.percentile(y_vals, 5):.3f} units (Expected ~0.00)")
print(f"  10th Percentile:                  {np.percentile(y_vals, 10):.3f} units")
print(f"  Median Splats Y:                  {np.median(y_vals):.3f} units")
print(f"  90th Percentile:                  {np.percentile(y_vals, 90):.3f} units")
print(f"  95th Percentile (Ceiling level):  {np.percentile(y_vals, 95):.3f} units (Expected ~2.38)")
print(f"  98th Percentile:                  {np.percentile(y_vals, 98):.3f} units")
print("="*80)
