import os
import sys
import time
import shutil
import subprocess
import numpy as np
from plyfile import PlyData, PlyElement

print("="*80)
print("PART A: GENERATING EXPORT CLEANUP VARIANTS FROM SCENE_GATE3_ALIGNED_V2.PLY")
print("="*80)

SRC_PLY = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended\scene_gate3_aligned_v2.ply"
VIEWER_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer"
PUBLIC_DIR = os.path.join(VIEWER_DIR, "public", "scenes", "13th-floor")
VARIANTS_DIR = os.path.join(PUBLIC_DIR, "variants")
os.makedirs(VARIANTS_DIR, exist_ok=True)

# 1. Copy full PLY to public dir for direct PLY SH rendering tests
DEST_FULL_PLY = os.path.join(PUBLIC_DIR, "scene_gate3_aligned_v2.ply")
if not os.path.exists(DEST_FULL_PLY):
    print(f"Copying full aligned PLY to {DEST_FULL_PLY}...")
    shutil.copy2(SRC_PLY, DEST_FULL_PLY)
    print(f"Copied full PLY: {os.path.getsize(DEST_FULL_PLY)/(1024*1024):.1f} MB")
else:
    print(f"Full PLY already exists in public scene: {DEST_FULL_PLY}")

# 2. Read PLY
print("\nReading source PLY...")
t0 = time.time()
ply = PlyData.read(SRC_PLY)
v = ply['vertex']
total_splats = len(v)
print(f"Loaded {total_splats} splats in {time.time()-t0:.2f} s.")

# Opacity and Alpha
op = np.asarray(v['opacity'])
alpha = 1.0 / (1.0 + np.exp(-op))

# Scale: log-scale in PLY -> scale = exp(scale_i)
s0 = np.exp(np.asarray(v['scale_0']))
s1 = np.exp(np.asarray(v['scale_1']))
s2 = np.exp(np.asarray(v['scale_2']))
# Standard measure: maximum dimension of the Gaussian ellipsoid
scale_max = np.maximum.reduce([s0, s1, s2])

# Variants definitions:
# Variant (a): alpha >= 0.06
mask_a = (alpha >= 0.06)
# Variant (b): alpha >= 0.10
mask_b = (alpha >= 0.10)
# Variant (c): alpha >= 0.10 plus largest 2% by scale removed
scale_b = scale_max[mask_b]
p98 = np.percentile(scale_b, 98.0)
mask_c = mask_b & (scale_max <= p98)

variants = [
    ("a", "gate3_clean_alpha006", mask_a, "alpha >= 0.06 (dropped alpha < 0.06)"),
    ("b", "gate3_clean_alpha010", mask_b, "alpha >= 0.10 (dropped alpha < 0.10)"),
    ("c", "gate3_clean_alpha010_scale98", mask_c, f"alpha >= 0.10 & scale_max <= {p98:.4f} (dropped top 2% scale)")
]

NODE_BIN = r"C:\Program Files\nodejs\node.exe"
CONVERT_MJS = os.path.join(VIEWER_DIR, "convert-ksplat.mjs")

stats = {}

for key, name, mask, desc in variants:
    count = np.sum(mask)
    drop_count = total_splats - count
    drop_pct = (drop_count / total_splats) * 100.0
    print(f"\n--- Variant ({key}): {name} ---")
    print(f"Description: {desc}")
    print(f"Splat count: {count} (dropped {drop_count} / {drop_pct:.2f}%)")
    
    out_ply = os.path.join(VARIANTS_DIR, f"{name}.ply")
    out_ksplat = os.path.join(VARIANTS_DIR, f"{name}.ksplat")
    
    # Filter vertices
    filtered_v = v.data[mask]
    new_el = PlyElement.describe(filtered_v, 'vertex')
    
    t_w0 = time.time()
    PlyData([new_el], text=False).write(out_ply)
    ply_size_mb = os.path.getsize(out_ply) / (1024 * 1024)
    print(f"Saved PLY: {out_ply} ({ply_size_mb:.2f} MB) in {time.time()-t_w0:.2f} s")
    
    # Convert to .ksplat (minAlpha=1, comp=1, sh=1)
    t_c0 = time.time()
    cmd = [NODE_BIN, CONVERT_MJS, out_ply, out_ksplat, "1", "1", "1"]
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=VIEWER_DIR)
    if res.returncode != 0:
        print("Conversion failed:", res.stderr)
    else:
        ksplat_size_mb = os.path.getsize(out_ksplat) / (1024 * 1024)
        print(f"Saved KSPLAT: {out_ksplat} ({ksplat_size_mb:.2f} MB) in {time.time()-t_c0:.2f} s")
        
    stats[key] = {
        "name": name,
        "count": int(count),
        "ply_size_mb": round(ply_size_mb, 2),
        "ksplat_size_mb": round(os.path.getsize(out_ksplat)/(1024*1024), 2) if os.path.exists(out_ksplat) else None
    }

print("\n" + "="*80)
print("VARIANT SUMMARY STATS:")
for k, s in stats.items():
    print(f"  Variant ({k}): {s['count']:,} splats | PLY: {s['ply_size_mb']} MB | KSPLAT: {s['ksplat_size_mb']} MB")
print("="*80)
