import os
import sys
import time
import subprocess
import threading
import glob
import psutil

BRUSH_BIN = r"C:\tools\brush_extracted\brush_app.exe"
WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
DATASET_DIR = os.path.join(WORKSPACE, "undistorted_raw")
GATE1_DIR = os.path.join(WORKSPACE, "gate1_baseline")
CHECKPOINT_DIR = os.path.join(GATE1_DIR, "checkpoints")
SPLAT_LOG_TXT = os.path.join(GATE1_DIR, "splat_counts.txt")

os.makedirs(CHECKPOINT_DIR, exist_ok=True)

with open(SPLAT_LOG_TXT, "w") as f:
    f.write("checkpoint,step,splat_count,file_size_mb,vram_mb,temp_c,timestamp_iso\n")

stop_monitor = threading.Event()
latest_vram_mb = 0.0
latest_temp_c = 0.0

def telemetry_monitor(proc):
    global latest_vram_mb, latest_temp_c
    while not stop_monitor.is_set():
        if proc.poll() is not None:
            break
        try:
            res = subprocess.check_output([
                "nvidia-smi",
                "--query-gpu=temperature.gpu,memory.used,memory.total,utilization.gpu",
                "--format=csv,noheader,nounits"
            ], text=True, timeout=5).strip()
            parts = [x.strip() for x in res.split(",")]
            latest_temp_c = float(parts[0])
            latest_vram_mb = float(parts[1])
        except Exception:
            pass
        time.sleep(2)

def count_ply_splats(ply_path):
    try:
        with open(ply_path, "rb") as f:
            for _ in range(30):
                line = f.readline().decode("latin1", errors="ignore").strip()
                if line.startswith("element vertex"):
                    return int(line.split()[2])
                if line == "end_header":
                    break
    except Exception as e:
        print(f"Error reading {ply_path}: {e}")
    return 0

def checkpoint_logger():
    logged = set()
    while not stop_monitor.is_set():
        plys = glob.glob(os.path.join(CHECKPOINT_DIR, "export_*.ply"))
        for p in sorted(plys):
            if p not in logged:
                try:
                    s1 = os.path.getsize(p)
                    time.sleep(1)
                    s2 = os.path.getsize(p)
                    if s1 == s2 and s1 > 1000:
                        splats = count_ply_splats(p)
                        bname = os.path.basename(p)
                        step_num = int(bname.replace("export_", "").replace(".ply", ""))
                        iso_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                        print(f">>> [GATE 1 CHECKPOINT {step_num}] {bname}: {splats:,} splats ({s1/1e6:.2f} MB) | VRAM: {latest_vram_mb:.0f} MB | Temp: {latest_temp_c:.1f}C", flush=True)
                        logged.add(p)
                        with open(SPLAT_LOG_TXT, "a") as f:
                            f.write(f"{bname},{step_num},{splats},{s1/1e6:.2f},{latest_vram_mb:.1f},{latest_temp_c:.1f},{iso_ts}\n")
                except Exception as e:
                    print(f"Error checking {p}: {e}")
        time.sleep(3)

def main():
    # Gate 1 Minimal Baseline: Documented flags only, no custom growth/refine/opacity flags
    cmd = [
        BRUSH_BIN,
        os.path.normpath(DATASET_DIR),
        "--total-steps", "7000",
        "--max-resolution", "960",
        "--max-splats", "1000000",
        "--eval-split-every", "10",
        "--eval-every", "1000",
        "--eval-save-to-disk",
        "--export-every", "1000",
        "--export-path", os.path.normpath(CHECKPOINT_DIR),
        "--export-name", "export_{iter}.ply"
    ]

    print("="*80, flush=True)
    print("STARTING GATE 1: MINIMAL BASELINE ON RAW SFM PINHOLE DATASET", flush=True)
    print(f"Dataset: {DATASET_DIR}")
    print(f"Resolution: 960p | Total Steps: 7,000 | Max Splats: 1,000,000")
    print(f"Flags: Documented options only (no custom growth/refine/opacity overrides)")
    print("Command:", " ".join(cmd), flush=True)
    print("="*80, flush=True)

    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)

    t_thread = threading.Thread(target=telemetry_monitor, args=(proc,), daemon=True)
    l_thread = threading.Thread(target=checkpoint_logger, daemon=True)
    t_thread.start()
    l_thread.start()

    for line in iter(proc.stdout.readline, ""):
        if "step" in line.lower() or "eval" in line.lower() or "loss" in line.lower() or "splat" in line.lower():
            print(line, end="", flush=True)

    proc.stdout.close()
    rc = proc.wait()
    stop_monitor.set()

    print(f"\nGate 1 run finished with code {rc} in {time.time() - t0:.1f}s", flush=True)

if __name__ == "__main__":
    main()
