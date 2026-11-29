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
GATE2_DIR = os.path.join(WORKSPACE, "gate2_full")
CHECKPOINT_DIR = os.path.join(GATE2_DIR, "checkpoints")
SPLAT_LOG_TXT = os.path.join(GATE2_DIR, "splat_counts.txt")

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
            
            # Check VRAM limit
            if latest_vram_mb > 5300.0:
                print(f"[WARNING] VRAM {latest_vram_mb:.1f} MB exceeded 5.3 GB threshold!")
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
            bname = os.path.basename(p)
            if bname not in logged:
                logged.add(bname)
                sz_mb = os.path.getsize(p) / (1024 * 1024)
                cnt = count_ply_splats(p)
                step_str = bname.replace("export_", "").replace(".ply", "")
                iso_now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                line = f"{bname},{step_str},{cnt},{sz_mb:.2f},{latest_vram_mb},{latest_temp_c},{iso_now}\n"
                with open(SPLAT_LOG_TXT, "a") as f:
                    f.write(line)
                print(f"[CHECKPOINT LOGGED] {bname}: {cnt:,} splats ({sz_mb:.2f} MB) | VRAM: {latest_vram_mb:.0f} MB | Temp: {latest_temp_c:.0f} C")
        time.sleep(2)

def main():
    print("="*80)
    print("STARTING GATE 2 FULL RECONSTRUCTION RUN (15,000 STEPS AT 1280P)")
    print(f"Dataset:     {DATASET_DIR}")
    print(f"Checkpoints: {CHECKPOINT_DIR}")
    print("="*80)

    cmd = [
        BRUSH_BIN,
        DATASET_DIR,
        "--total-steps", "15000",
        "--max-resolution", "1280",
        "--max-splats", "1200000",
        "--eval-split-every", "10",
        "--eval-every", "2500",
        "--eval-save-to-disk",
        "--export-every", "1000",
        "--export-path", CHECKPOINT_DIR,
        "--export-name", "export_{iter}.ply"
    ]

    print(f"Running command:\n{' '.join(cmd)}\n")
    start_t = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=GATE2_DIR)

    t_tel = threading.Thread(target=telemetry_monitor, args=(proc,), daemon=True)
    t_chk = threading.Thread(target=checkpoint_logger, daemon=True)
    t_tel.start()
    t_chk.start()

    for line in iter(proc.stdout.readline, ''):
        line_s = line.strip()
        if line_s:
            print(f"[Brush] {line_s}", flush=True)

    proc.wait()
    stop_monitor.set()
    elapsed = time.time() - start_t
    print(f"\n[DONE] Gate 2 training finished with return code {proc.returncode} in {elapsed:.1f}s ({elapsed/60:.1f} min)")

if __name__ == "__main__":
    main()
