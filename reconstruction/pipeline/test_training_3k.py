import os
import sys
import shutil
import subprocess
import time

def main():
    brush_bin = "C:/tools/brush_extracted/brush_app.exe"
    workspace = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor"
    test_out = os.path.join(workspace, "splat_test")
    os.makedirs(test_out, exist_ok=True)

    print("=======================================================", flush=True)
    print("STEP 5 TEST: 3,000-Step Brush Training Validation", flush=True)
    print("Settings: growth_thresh=0.000015, max_splats=150,000, refine=100", flush=True)
    print("=======================================================\n", flush=True)

    cmd = [
        brush_bin,
        workspace,
        "--total-steps", "3000",
        "--growth-stop-iter", "2500",
        "--growth-grad-threshold", "0.000015",
        "--max-splats", "150000",
        "--sh-degree", "1",
        "--refine-every", "100",
        "--export-every", "3000",
        "--export-path", test_out,
        "--export-name", "export_{iter}.ply"
    ]

    print("Command:", " ".join(cmd), flush=True)
    t0 = time.time()
    rc = subprocess.call(cmd)
    t1 = time.time()

    if rc != 0:
        print(f"[Error] Test training exited with code {rc}", flush=True)
        return rc

    exported_ply = os.path.join(test_out, "export_3000.ply")
    if not os.path.exists(exported_ply):
        print(f"[Error] {exported_ply} not found!", flush=True)
        return 1

    sz_mb = os.path.getsize(exported_ply) / (1024 * 1024)
    print(f"\n[Test Training Success] Exported {exported_ply} ({sz_mb:.2f} MB) in {t1 - t0:.1f}s", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
