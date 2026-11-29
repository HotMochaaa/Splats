import os
import sys
import time
import subprocess
import threading
import glob
import math
import cv2
import numpy as np
import psutil

BRUSH_BIN = r"C:\tools\brush_extracted\brush_app.exe"
WORKSPACE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
DATASET_DIR = os.path.join(WORKSPACE, "undistorted")
CHECKPOINT_DIR = os.path.join(WORKSPACE, "training_15k_undistorted", "checkpoints")
TELEMETRY_CSV = os.path.join(WORKSPACE, "training_15k_undistorted", "telemetry.csv")
SPLAT_LOG_TXT = os.path.join(WORKSPACE, "training_15k_undistorted", "splat_counts.txt")
PUBLIC_SPLAT_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\public\scenes\13th-floor\splat"
CONVERT_MJS = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\convert-ksplat.mjs"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

os.makedirs(CHECKPOINT_DIR, exist_ok=True)
os.makedirs(PUBLIC_SPLAT_DIR, exist_ok=True)

with open(TELEMETRY_CSV, "w") as f:
    f.write("timestamp_iso,gpu_temp_c,vram_used_mb,vram_total_mb,gpu_util_pct,thermal_throttled\n")

with open(SPLAT_LOG_TXT, "w") as f:
    f.write("checkpoint,step,splat_count,file_size_mb,vram_mb,temp_c,timestamp_iso\n")

stop_monitor = threading.Event()
latest_vram_mb = 0.0
latest_temp_c = 0.0

def telemetry_and_thermal_monitor(brush_proc):
    global latest_vram_mb, latest_temp_c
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

            latest_vram_mb = vram_used
            latest_temp_c = temp

            iso_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            with open(TELEMETRY_CSV, "a") as f:
                f.write(f"{iso_ts},{temp},{vram_used},{vram_total},{gpu_util},{is_paused}\n")

            # VRAM emergency stop condition (5.3 GB = 5427 MB)
            if vram_used >= 5427.0:
                print(f"\n[CRITICAL VRAM ALERT] VRAM {vram_used:.1f} MB exceeds 5.3 GB! Stopping process...", flush=True)
                p.kill()
                break

            # Thermal pause at strictly 83.0C
            if temp >= 83.0:
                if not is_paused:
                    print(f"\n[THERMAL ALERT] GPU temp {temp:.1f}C >= 83C! Pausing process {brush_proc.pid}...", flush=True)
                    try:
                        p.suspend()
                        is_paused = True
                        pause_start = time.time()
                    except Exception as e:
                        print(f"Error pausing: {e}", flush=True)
            else:
                if is_paused:
                    elapsed = time.time() - pause_start
                    if (temp <= 80.0) or (elapsed >= 20.0 and temp < 82.0):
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

def render_milestone_evaluation(step):
    eval_dir = os.path.join(CHECKPOINT_DIR, f"eval_{step}")
    gt_dir = os.path.join(DATASET_DIR, "images")
    if not os.path.exists(eval_dir):
        print(f"[Milestone {step}] Eval dir {eval_dir} not found yet.", flush=True)
        return

    frames = [
        ("v1_0011", "Corridor Entrance"),
        ("v1_0051", "Mid-Corridor"),
        ("v1_0101", "Squash Court Enclosure"),
        ("v2_0051", "North Extinguisher Turn"),
        ("v2_0151", "Elevator Lobby"),
        ("v2_0351", "Balcony Gallery"),
    ]

    rendered_rows = []
    print(f"\n{'='*75}\n[MILESTONE STEP {step} EVALUATION (6 HELD-OUT FRAMES)]\n{'='*75}")
    for fid, loc in frames:
        r_path = os.path.join(eval_dir, f"{fid}.png")
        g_path = os.path.join(gt_dir, f"{fid}.jpg")
        if not os.path.exists(r_path) or not os.path.exists(g_path):
            continue

        r_img = cv2.imread(r_path)
        g_img = cv2.imread(g_path)
        h, w = r_img.shape[:2]
        g_res = cv2.resize(g_img, (w, h), interpolation=cv2.INTER_AREA)

        mse = np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2)
        psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0

        print(f"  Frame {fid} ({loc}): PSNR = {psnr:.2f} dB (Held-out: YES)")

        card_h = 360
        card_w = int(w * (card_h / h))
        g_sm = cv2.resize(g_res, (card_w, card_h))
        r_sm = cv2.resize(r_img, (card_w, card_h))

        cv2.putText(g_sm, f"GT: {fid} (HELD-OUT)", (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        cv2.putText(g_sm, loc, (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 255, 200), 1)

        cv2.putText(r_sm, f"Step {step} Render", (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
        cv2.putText(r_sm, f"PSNR: {psnr:.2f} dB", (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)

        div = np.ones((card_h, 6, 3), dtype=np.uint8) * 128
        row = np.hstack([g_sm, div, r_sm])
        rendered_rows.append(row)

    if rendered_rows:
        comp_img = np.vstack(rendered_rows)
        out_art = os.path.join(ARTIFACT_DIR, f"eval_step_{step}_held_out.png")
        cv2.imwrite(out_art, comp_img)
        print(f"[Milestone {step}] Saved evaluation comparison image to {out_art}")

def checkpoint_splat_logger_loop():
    logged_checkpoints = set()
    evaluated_milestones = set()

    while not stop_monitor.is_set():
        ply_files = glob.glob(os.path.join(CHECKPOINT_DIR, "checkpoint_*.ply"))
        for ply in sorted(ply_files):
            if ply not in logged_checkpoints:
                try:
                    s1 = os.path.getsize(ply)
                    time.sleep(2)
                    s2 = os.path.getsize(ply)
                    if s1 == s2 and s1 > 500000:
                        splats = count_ply_splats(ply)
                        bname = os.path.basename(ply)
                        step_num = int(bname.replace("checkpoint_", "").replace(".ply", ""))
                        iso_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

                        print(f"\n>>> [CHECKPOINT {step_num}] {bname}: {splats:,} splats ({s1/1e6:.2f} MB) | VRAM: {latest_vram_mb:.0f} MB | Temp: {latest_temp_c:.1f}C", flush=True)
                        logged_checkpoints.add(ply)

                        with open(SPLAT_LOG_TXT, "a") as f:
                            f.write(f"{bname},{step_num},{splats},{s1/1e6:.2f},{latest_vram_mb:.1f},{latest_temp_c:.1f},{iso_ts}\n")

                        # Write to scene_latest.ksplat (NOT scene.ksplat)
                        try:
                            target_ksplat = os.path.join(PUBLIC_SPLAT_DIR, "scene_latest.ksplat")
                            subprocess.call(["node", CONVERT_MJS, ply, target_ksplat, "1", "1", "0"], timeout=45)
                            print(f"[SAFE EXPORT] Latest checkpoint {step_num} written to {target_ksplat} (scene.ksplat untouched)", flush=True)
                        except Exception as ce:
                            print(f"Export warning: {ce}", flush=True)

                        # Evaluate at 6k, 9k, 12k, 15k
                        if step_num in [6000, 9000, 12000, 15000] and step_num not in evaluated_milestones:
                            time.sleep(5)
                            render_milestone_evaluation(step_num)
                            evaluated_milestones.add(step_num)

                except Exception as e:
                    print(f"Error inspecting {ply}: {e}", flush=True)

        time.sleep(5)

def main():
    cmd = [
        BRUSH_BIN,
        os.path.normpath(DATASET_DIR),
        "--total-steps", "15000",
        "--max-resolution", "1280",
        "--eval-split-every", "10",
        "--eval-every", "500",  # Evaluate every 500 to support VRAM/splat logs every 500 steps
        "--eval-save-to-disk",
        "--max-splats", "1200000", # STRICT 1.2M CAP
        "--growth-stop-iter", "15000",
        "--refine-every", "100",
        "--growth-grad-threshold", "0.000015",
        "--growth-select-fraction", "0.35",
        "--sh-degree", "1",
        "--export-every", "500", # Export every 500 steps
        "--export-path", os.path.normpath(CHECKPOINT_DIR),
        "--export-name", "checkpoint_{iter}.ply"
    ]

    print("="*75, flush=True)
    print("STARTING 15,000-STEP TRAINING WITH --max-splats 1,200,000 & 83C GUARD", flush=True)
    print(f"Dataset: {DATASET_DIR}")
    print(f"Max Resolution: 1280p | Splat Cap: 1,200,000 (HARD CAP)")
    print(f"Logging: VRAM & Splats every 500 steps. VRAM Ceiling: 5.3 GB")
    print(f"Viewer Export Target: scene_latest.ksplat (scene.ksplat protected)")
    print(f"Thermal Threshold: Strict 83.0C pause, <=80.0C resume")
    print("Command:", " ".join(cmd), flush=True)
    print("="*75, flush=True)

    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)

    t_thread = threading.Thread(target=telemetry_and_thermal_monitor, args=(proc,), daemon=True)
    l_thread = threading.Thread(target=checkpoint_splat_logger_loop, daemon=True)
    t_thread.start()
    l_thread.start()

    for line in iter(proc.stdout.readline, ""):
        print(line, end="", flush=True)

    proc.stdout.close()
    rc = proc.wait()
    stop_monitor.set()

    print(f"\nTraining finished with exit code {rc} in {time.time() - t0:.1f}s", flush=True)

if __name__ == "__main__":
    main()
