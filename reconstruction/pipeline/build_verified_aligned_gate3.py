import os
import sys
import subprocess
import shutil

SPLAT_TRANSFORM = r"C:\Users\abhij\AppData\Roaming\npm\splat-transform.cmd"
GATE3_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended"
VIEWER_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer"
CONVERT_MJS = os.path.join(VIEWER_DIR, "convert-ksplat.mjs")
NODE_BIN = r"C:\Program Files\nodejs\node.exe"

IN_PLY = os.path.join(GATE3_DIR, "export_15000.ply")
ALIGNED_PLY = os.path.join(GATE3_DIR, "scene_gate3_aligned.ply")
ALIGNED_KSPLAT = os.path.join(GATE3_DIR, "scene_gate3_aligned.ksplat")
VIEWER_KSPLAT = os.path.join(VIEWER_DIR, "public", "scenes", "13th-floor", "scene_gate3_aligned.ksplat")

print("="*80)
print("BUILDING VERIFIED ALIGNED GATE 3 SPLAT (15,000 STEPS)")
print(f"Input:  {IN_PLY}")
print(f"Output: {ALIGNED_PLY}")
print(f"KSplat: {ALIGNED_KSPLAT}")
print("="*80)

if not os.path.exists(IN_PLY):
    print(f"Error: {IN_PLY} does not exist yet!")
    sys.exit(1)

# 1. Apply SAME splat-transform alignment command used for Gate 2
# -r 4.760045,6.733817,-109.519186 -t -0.480751,0.900266,0.180839
cmd_trans = [
    SPLAT_TRANSFORM,
    IN_PLY,
    ALIGNED_PLY,
    "-r", "4.760045,6.733817,-109.519186",
    "-t", "-0.480751,0.900266,0.180839"
]
print("Running splat-transform...")
print(" ".join(cmd_trans))
subprocess.run(cmd_trans, check=True)

in_size = os.path.getsize(IN_PLY) / 1e6
out_size = os.path.getsize(ALIGNED_PLY) / 1e6
print(f"Transformed PLY generated: {ALIGNED_PLY} ({out_size:.1f} MB, from {in_size:.1f} MB)")

# 2. Build KSPLAT with minimumAlpha=1
# Usage: node convert-ksplat.mjs <in.ply> <out.ksplat> [comp] [sh] [minAlpha]
cmd_ksplat = [
    NODE_BIN,
    CONVERT_MJS,
    ALIGNED_PLY,
    ALIGNED_KSPLAT,
    "1",  # comp 1
    "1",  # sh 1
    "1"   # minAlpha 1
]
print("\nConverting to KSPLAT with minimumAlpha=1...")
print(" ".join(cmd_ksplat))
subprocess.run(cmd_ksplat, check=True)

ksplat_size = os.path.getsize(ALIGNED_KSPLAT) / 1e6
print(f"KSplat successfully built: {ALIGNED_KSPLAT} ({ksplat_size:.1f} MB)")

# 3. Copy KSPLAT to viewer public directory
print(f"\nDeploying KSPLAT to viewer: {VIEWER_KSPLAT}")
shutil.copy2(ALIGNED_KSPLAT, VIEWER_KSPLAT)
print("Deployment complete. scene_gate3_aligned.ksplat is live in viewer.")
