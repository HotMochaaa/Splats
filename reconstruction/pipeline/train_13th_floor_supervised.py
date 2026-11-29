import os
import sys
import time
import subprocess
import threading
import glob
import psutil

BRUSH_BIN = r"C:\tools\brush_extracted\brush_app.exe"
WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
DATASET_DIR = os.path.join(WORKSPACE, "training_dataset")
CHECKPOINT_DIR = os.path.join(WORKSPACE, "checkpoints")
TELEMETRY_CSV = os.path.join(WORKSPACE, "gpu_training_telemetry.csv")
PUBLIC_SPLAT_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\splat"
PUBLIC_SCENE_JSON = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\scene.json"
CONVERT_MJS = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\convert-ksplat.mjs"

os.makedirs(CHECKPOINT_DIR, exist_ok=True)
os.makedirs(PUBLIC_SPLAT_DIR, exist_ok=True)

with open(TELEMETRY_CSV, "w") as f:
    f.write("timestamp_iso,gpu_temp_c,vram_used_mb,vram_total_mb,gpu_util_pct,thermal_throttled\n")

stop_monitor = threading.Event()

def telemetry_and_thermal_monitor(brush_proc):
    is_paused = False
    pause_start_time = 0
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

            # Thermal pause condition: if GPU temp >= 87.0°C
            if temp >= 87.0:
                if not is_paused:
                    print(f"\n[THERMAL ALERT] GPU temperature reached {temp:.1f}C >= 87C! Pausing Brush process to cool...", flush=True)
                    try:
                        p.suspend()
                        is_paused = True
                        pause_start_time = time.time()
                    except Exception as e:
                        print(f"Error pausing process: {e}", flush=True)
            else:
                # Recovery condition: cool down to <= 80C or at least 15s pause elapsed and temp < 85C
                if is_paused:
                    pause_elapsed = time.time() - pause_start_time
                    if (temp <= 80.0) or (pause_elapsed >= 15.0 and temp < 85.0):
                        print(f"\n[THERMAL RECOVERY] GPU temperature dropped to {temp:.1f}C (paused {pause_elapsed:.1f}s). Resuming training...", flush=True)
                        try:
                            p.resume()
                            is_paused = False
                        except Exception as e:
                            print(f"Error resuming process: {e}", flush=True)

        except Exception as ex:
            pass
        time.sleep(3)

def checkpoint_converter_loop():
    converted_plys = set()
    while not stop_monitor.is_set():
        ply_files = glob.glob(os.path.join(CHECKPOINT_DIR, "*.ply"))
        for ply in sorted(ply_files):
            if ply not in converted_plys:
                try:
                    s1 = os.path.getsize(ply)
                    time.sleep(2)
                    s2 = os.path.getsize(ply)
                    if s1 == s2 and s1 > 100000:
                        print(f"\n[CHECKPOINT DETECTED] New checkpoint: {os.path.basename(ply)} ({s1/1e6:.2f} MB)", flush=True)
                        target_ksplat = os.path.join(PUBLIC_SPLAT_DIR, "scene.ksplat")
                        cmd_conv = ["node", CONVERT_MJS, ply, target_ksplat, "1", "1", "15"]
                        rc = subprocess.call(cmd_conv)
                        if rc == 0 and os.path.exists(target_ksplat):
                            print(f"[VIEWER READY] Latest checkpoint converted to {target_ksplat} and loadable in viewer!", flush=True)
                            converted_plys.add(ply)
                except Exception as e:
                    print(f"Error converting checkpoint {ply}: {e}", flush=True)
        time.sleep(5)

def main():
    # Brush training command with tuned resolution and refine frequency to reduce peak thermal load
    cmd = [
        BRUSH_BIN,
        os.path.normpath(DATASET_DIR),
        "--total-steps", "15000",
        "--max-resolution", "960",
        "--eval-split-every", "10",
        "--eval-every", "1000",
        "--eval-save-to-disk",
        "--max-splats", "350000",
        "--growth-stop-iter", "10000",
        "--growth-grad-threshold", "0.00004",
        "--growth-select-fraction", "0.08",
        "--sh-degree", "1",
        "--refine-every", "200",
        "--export-every", "1000",
        "--export-path", os.path.normpath(CHECKPOINT_DIR),
        "--export-name", "checkpoint_{iter}.ply"
    ]

    print("==================================================================", flush=True)
    print("STARTING 13TH FLOOR 3DGS FULL SUPERVISED TRAINING", flush=True)
    print(f"Dataset: {DATASET_DIR}")
    print(f"Max Resolution: 960 (optimized load to maintain safe thermal profile <87C)")
    print(f"Max Splats: 350,000 (Hard Cap)")
    print(f"Validation Holdout: 10% (eval-split-every 10 = ~75 holdout views)")
    print(f"Checkpoints: Every 1,000 steps (auto-converted to viewer)")
    print(f"Thermal Limit: 87°C safety pause (cooldown to <=80°C)")
    print("Command:", " ".join(cmd), flush=True)
    print("==================================================================", flush=True)

    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)

    t_thread = threading.Thread(target=telemetry_and_thermal_monitor, args=(proc,), daemon=True)
    c_thread = threading.Thread(target=checkpoint_converter_loop, daemon=True)
    t_thread.start()
    c_thread.start()

    eval_results = []
    for line in iter(proc.stdout.readline, ""):
        print(line, end="", flush=True)
        if "eval" in line.lower() or "psnr" in line.lower() or "step" in line.lower():
            eval_results.append(line.strip())

    proc.stdout.close()
    return_code = proc.wait()
    stop_monitor.set()

    print(f"\nTraining process exited with code {return_code} in {time.time() - t0:.1f}s", flush=True)

    final_plys = sorted(glob.glob(os.path.join(CHECKPOINT_DIR, "*.ply")))
    if final_plys:
        latest_ply = final_plys[-1]
        print(f"Final model checkpoint: {latest_ply}", flush=True)
        target_ksplat = os.path.join(PUBLIC_SPLAT_DIR, "scene.ksplat")
        subprocess.call(["node", CONVERT_MJS, latest_ply, target_ksplat, "1", "1", "15"])
        print(f"Final model deployed to viewer: {target_ksplat}", flush=True)

    print("\n================ EVALUATION SUMMARY ================", flush=True)
    for r in eval_results[-20:]:
        print(r, flush=True)
    print("====================================================", flush=True)

if __name__ == "__main__":
    main()
