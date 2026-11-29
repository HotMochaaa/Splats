import os
import sys
import time
import shutil
import subprocess
import threading
import glob

BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
GATE1_SRC_PLY = os.path.join(BASE_DIR, "gate1_baseline", "checkpoints", "export_7000.ply")
GATE1_SRC_KSPLAT = os.path.join(BASE_DIR, "gate1_baseline", "checkpoints", "export_7000.ksplat")

GATE1_DEST_DIR = os.path.join(BASE_DIR, "splats", "gate1_known_good")
GATE2_DEST_DIR = os.path.join(BASE_DIR, "splats", "gate2")
DATASET_DIR = os.path.join(BASE_DIR, "undistorted_raw")
BRUSH_BIN = r"C:\tools\brush_extracted\brush_app.exe"

os.makedirs(GATE1_DEST_DIR, exist_ok=True)
os.makedirs(GATE2_DEST_DIR, exist_ok=True)

# 1. Preserve Gate 1 known-good
dest_ply = os.path.join(GATE1_DEST_DIR, "export_7000.ply")
dest_ksplat = os.path.join(GATE1_DEST_DIR, "export_7000.ksplat")

if not os.path.exists(dest_ply):
    shutil.copy2(GATE1_SRC_PLY, dest_ply)
    print(f"[PRESERVED] Gate 1 PLY copied to: {dest_ply} ({os.path.getsize(dest_ply)/(1024*1024):.1f} MB)")
else:
    print(f"[PRESERVED] Gate 1 PLY already safely archived in: {dest_ply}")

if os.path.exists(GATE1_SRC_KSPLAT) and not os.path.exists(dest_ksplat):
    shutil.copy2(GATE1_SRC_KSPLAT, dest_ksplat)
    print(f"[PRESERVED] Gate 1 KSPLAT copied to: {dest_ksplat}")

# Write log header
log_path = os.path.join(GATE2_DEST_DIR, "gate2_telemetry.csv")
if not os.path.exists(log_path):
    with open(log_path, "w") as f:
        f.write("step,splat_count,file_size_mb,vram_mb,temp_c,time_elapsed_s,rate_s_per_step,timestamp\n")

print("\nReady to launch Gate 2 training job.")
