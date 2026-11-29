import os
import sys
import glob
import shutil
import subprocess
import time

def main():
    brush_bin = "C:/tools/brush_extracted/brush_app.exe"
    python_bin = "C:/Users/abhij/AppData/Local/Python/bin/python.exe"
    workspace = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor"
    splat_dir = os.path.join(workspace, "splat")
    os.makedirs(splat_dir, exist_ok=True)

    print("=======================================================", flush=True)
    print("STEP 4: Training 3D Gaussian Splatting (13th Floor)", flush=True)
    print("GPU: NVIDIA GeForce RTX 4050 Laptop GPU", flush=True)
    print("=======================================================\n", flush=True)

    total_steps = 10000
    cmd_brush = [
        brush_bin,
        workspace,
        "--total-steps", str(total_steps),
        "--growth-stop-iter", "5000",
        "--growth-grad-threshold", "0.00004",
        "--max-splats", "350000",
        "--sh-degree", "1",
        "--refine-every", "150",
        "--export-every", str(total_steps),
        "--export-path", splat_dir,
        "--export-name", "export_{iter}.ply"
    ]

    print("Executing Brush command:", flush=True)
    print(" ".join(cmd_brush), flush=True)
    t0 = time.time()
    rc = subprocess.call(cmd_brush)
    t1 = time.time()

    if rc != 0:
        print(f"[Error] Brush training failed with exit code {rc}", file=sys.stderr, flush=True)
        return rc

    print(f"\n[Brush] Training finished in {t1 - t0:.1f}s ({((t1 - t0)/60):.2f} mins).", flush=True)

    # Find the exported ply
    exported_plys = glob.glob(os.path.join(splat_dir, "export_*.ply"))
    if not exported_plys:
        print(f"[Error] No export_*.ply found in {splat_dir}", file=sys.stderr, flush=True)
        return 1

    latest_ply = sorted(exported_plys, key=os.path.getmtime)[-1]
    scene_ply = os.path.join(splat_dir, "scene.ply")
    shutil.copy2(latest_ply, scene_ply)
    sz_raw = os.path.getsize(scene_ply) / (1024 * 1024)
    print(f"[Brush] Raw model saved: {scene_ply} ({sz_raw:.2f} MB)", flush=True)

    # Post-processing: clean floaters
    clean_script = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/clean_splat.py"
    clean_ply = os.path.join(splat_dir, "scene_superclean.ply")
    cmd_clean = [
        python_bin, clean_script,
        "--in", scene_ply,
        "--out", clean_ply,
        "--voxel-div", "64",
        "--min-voxel-count", "2",
        "--min-alpha", "0.02",
        "--sor-k", "16",
        "--std-ratio", "1.5"
    ]
    print("\n--- Running Floater and Needle Filtering (SuperClean Pass) ---", flush=True)
    print(" ".join(cmd_clean), flush=True)
    rc_clean = subprocess.call(cmd_clean)
    if rc_clean != 0:
        print("[Error] Floater cleaning failed", file=sys.stderr, flush=True)
        return rc_clean

    sz_clean = os.path.getsize(clean_ply) / (1024 * 1024)
    print(f"[SuperClean] Cleaned splat saved: {clean_ply} ({sz_clean:.2f} MB)", flush=True)

    # Convert to compressed ksplat
    viewer_dir = "c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer"
    convert_script = os.path.join(viewer_dir, "convert-ksplat.mjs")
    ksplat_out = os.path.join(splat_dir, "scene.ksplat")

    cmd_convert = [
        "node", convert_script,
        clean_ply, ksplat_out,
        "1", "1", "15"
    ]
    print("\n--- Converting to Compressed .ksplat ---", flush=True)
    print(" ".join(cmd_convert), flush=True)
    rc_convert = subprocess.call(cmd_convert, cwd=viewer_dir)
    if rc_convert != 0:
        print("[Error] Conversion to ksplat failed", file=sys.stderr, flush=True)
        return rc_convert

    sz_ksplat = os.path.getsize(ksplat_out) / (1024 * 1024)
    print(f"[KSplat] Web-ready splat saved: {ksplat_out} ({sz_ksplat:.2f} MB)", flush=True)

    # Deploy to viewer public directory
    public_scene_dir = os.path.join(viewer_dir, "public", "scenes", "13th-floor", "splat")
    os.makedirs(public_scene_dir, exist_ok=True)
    shutil.copy2(ksplat_out, os.path.join(public_scene_dir, "scene.ksplat"))
    shutil.copy2(clean_ply, os.path.join(public_scene_dir, "scene_superclean.ply"))
    print(f"[Deploy] Copied assets to {public_scene_dir}", flush=True)

    return 0

if __name__ == "__main__":
    sys.exit(main())
