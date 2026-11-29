import os
import sys
import time
import subprocess
import threading
import glob
import psutil

BRUSH_BIN = r"C:\tools\brush_extracted\brush_app.exe"
WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
DATASET_DIR = os.path.join(WORKSPACE, "undistorted")
CHECKPOINT_DIR = os.path.join(WORKSPACE, "test_3k_undistorted", "checkpoints")
TELEMETRY_CSV = os.path.join(WORKSPACE, "test_3k_undistorted", "telemetry.csv")
SPLAT_LOG_TXT = os.path.join(WORKSPACE, "test_3k_undistorted", "splat_counts.txt")

os.makedirs(CHECKPOINT_DIR, exist_ok=True)

with open(TELEMETRY_CSV, "w") as f:
    f.write("timestamp_iso,gpu_temp_c,vram_used_mb,vram_total_mb,gpu_util_pct,thermal_throttled\n")

with open(SPLAT_LOG_TXT, "w") as f:
    f.write("step,splat_count,file_size_mb,mean_psnr_db\n")

stop_monitor = threading.Event()

def telemetry_and_thermal_monitor(brush_proc):
    is_paused = False
    pause_start = 0
    p = psutil.Process(brush_proc.pid)

    while not stop_monitor.is_set():
        if brush_proc.poll() is not None:
            break
        try:
            res = subprocess.check_output([
                "nvidia-smi",
                "--query-gpu=temperature.gpu,memory.used,memory.total,utilization.gpu",
                "--format=csv,noheader,nounits"
            ], text=True, timeout=5).strip()
            
            parts = [x.strip() for x in res.split(",")]
            temp = float(parts[0])
            vram_used = float(parts[1])
            vram_total = float(parts[2])
            gpu_util = float(parts[3])
            
            iso_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            with open(TELEMETRY_CSV, "a") as f:
                f.write(f"{iso_ts},{temp},{vram_used},{vram_total},{gpu_util},{is_paused}\n")

            if temp >= 87.0:
                if not is_paused:
                    print(f"\n[THERMAL ALERT] GPU temp {temp:.1f}C >= 87C! Pausing...", flush=True)
                    try:
                        p.suspend()
                        is_paused = True
                        pause_start = time.time()
                    except Exception as e:
                        print(f"Error pausing: {e}", flush=True)
            else:
                if is_paused:
                    elapsed = time.time() - pause_start
                    if (temp <= 82.0) or (elapsed >= 15.0 and temp < 85.0):
                        print(f"\n[THERMAL RECOVERY] GPU cooled to {temp:.1f}C (paused {elapsed:.1f}s). Resuming...", flush=True)
                        try:
                            p.resume()
                            is_paused = False
                        except Exception as e:
                            print(f"Error resuming: {e}", flush=True)

        except Exception:
            pass
        time.sleep(3)

def count_ply_splats(ply_path):
    try:
        with open(ply_path, "rb") as f:
            for _ in range(30):
                line = f.readline().decode("ascii", errors="ignore").strip()
                if line.startswith("element vertex"):
                    return int(line.split()[2])
                if line == "end_header":
                    break
    except Exception as e:
        print(f"Error reading {ply_path}: {e}")
    return 0

def checkpoint_splat_logger_loop():
    logged_checkpoints = set()
    while not stop_monitor.is_set():
        ply_files = glob.glob(os.path.join(CHECKPOINT_DIR, "*.ply"))
        for ply in sorted(ply_files):
            if ply not in logged_checkpoints:
                try:
                    s1 = os.path.getsize(ply)
                    time.sleep(2)
                    s2 = os.path.getsize(ply)
                    if s1 == s2 and s1 > 100000:
                        splats = count_ply_splats(ply)
                        bname = os.path.basename(ply)
                        print(f"\n>>> [SPLAT LOG] Checkpoint {bname}: {splats:,} splats ({s1/1e6:.2f} MB)", flush=True)
                        logged_checkpoints.add(ply)
                        with open(SPLAT_LOG_TXT, "a") as f:
                            f.write(f"{bname},{splats},{s1/1e6:.2f},0.0\n")
                except Exception as e:
                    print(f"Error inspecting {ply}: {e}", flush=True)
        time.sleep(4)

def main():
    cmd = [
        BRUSH_BIN,
        os.path.normpath(DATASET_DIR),
        "--total-steps", "3000",
        "--max-resolution", "1280",
        "--eval-split-every", "10",
        "--eval-every", "500",
        "--eval-save-to-disk",
        "--max-splats", "1000000",
        "--growth-stop-iter", "3000",
        "--refine-every", "100",
        "--growth-grad-threshold", "0.000015",
        "--growth-select-fraction", "0.35",
        "--sh-degree", "1",
        "--export-every", "500",
        "--export-path", os.path.normpath(CHECKPOINT_DIR),
        "--export-name", "checkpoint_{iter}.ply"
    ]

    print("==================================================================", flush=True)
    print("3,000-STEP AGGRESSIVE GROWTH TEST (UNDISTORTED PINHOLE INPUT)", flush=True)
    print(f"Dataset: {DATASET_DIR}")
    print(f"Max Resolution: 1280p (above 960p, VRAM actively supervised)")
    print(f"Aggressive Growth: refine_every=100, grad_thresh=0.000015, select_frac=0.35")
    print(f"Target: >300,000 splats with logging every 500 steps")
    print("Command:", " ".join(cmd), flush=True)
    print("==================================================================", flush=True)

    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)

    t_thread = threading.Thread(target=telemetry_and_thermal_monitor, args=(proc,), daemon=True)
    l_thread = threading.Thread(target=checkpoint_splat_logger_loop, daemon=True)
    t_thread.start()
    l_thread.start()

    eval_lines = []
    for line in iter(proc.stdout.readline, ""):
        print(line, end="", flush=True)
        if "eval" in line.lower() or "psnr" in line.lower() or "step" in line.lower():
            eval_lines.append(line.strip())

    proc.stdout.close()
    return_code = proc.wait()
    stop_monitor.set()

    print(f"\n3,000-step test finished with code {return_code} in {time.time() - t0:.1f}s", flush=True)

    # Final summary of splat counts
    print("\n================ SPLAT COUNT LOG SUMMARY ================", flush=True)
    final_plys = sorted(glob.glob(os.path.join(CHECKPOINT_DIR, "*.ply")))
    for p in final_plys:
        cnt = count_ply_splats(p)
        print(f"{os.path.basename(p)}: {cnt:,} splats ({os.path.getsize(p)/1e6:.2f} MB)")
    print("==========================================================", flush=True)

if __name__ == "__main__":
    main()
