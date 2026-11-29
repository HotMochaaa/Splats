import os
import sys
import math
import cv2
import numpy as np

DATASET_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\undistorted_raw"
GT_DIR = os.path.join(DATASET_DIR, "images")
EVAL_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\gate1_baseline\checkpoints\eval_7000"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("="*80)
print("EVALUATING GATE 1 MINIMAL BASELINE (7,000 STEPS AT 960P)")
print(f"Eval Renders Dir: {EVAL_DIR}")
print(f"Ground Truth Dir: {GT_DIR}")
print("="*80)

# Held-out frames (every 10th frame was held out via --eval-split-every 10)
# Frames ending in 1: v1_0001, v1_0011, v1_0021, etc. are held out!
held_out_specs = [
    ("v1_0011", "Corridor Entrance (Doors & Extinguisher)"),
    ("v1_0051", "Mid-Corridor (Red Doors)"),
    ("v1_0101", "Squash Court Glass Enclosure"),
    ("v2_0051", "North Turn (Extinguisher Corner)"),
    ("v2_0151", "Elevator Lobby Window"),
    ("v2_0351", "Balcony Gallery Column View"),
]

def compute_psnr_and_row(fid, label, is_held_out=True):
    r_path = os.path.join(EVAL_DIR, f"{fid}.png")
    g_path = os.path.join(GT_DIR, f"{fid}.jpg")

    if not os.path.exists(r_path):
        print(f"Warning: {r_path} not found!")
        return None, 0.0

    r_img = cv2.imread(r_path)
    g_img = cv2.imread(g_path)

    h_r, w_r = r_img.shape[:2]
    # Resize GT to match render resolution (960p)
    g_res = cv2.resize(g_img, (w_r, h_r), interpolation=cv2.INTER_AREA)

    mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
    psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0

    print(f"  Frame {fid:10s} ({label:35s}): PSNR = {psnr:.2f} dB | Held-out: {is_held_out}")

    # Build side-by-side card
    card_h = 360
    card_w = int(w_r * (card_h / h_r))
    g_sm = cv2.resize(g_res, (card_w, card_h))
    r_sm = cv2.resize(r_img, (card_w, card_h))

    # Text headers
    tag_gt = f"GT: {fid} ({'HELD-OUT' if is_held_out else 'TRAINING'})"
    cv2.putText(g_sm, tag_gt, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
    cv2.putText(g_sm, label, (12, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (200, 255, 200), 1)

    tag_r = f"Gate 1 Baseline (Step 7000) | PSNR: {psnr:.2f} dB"
    cv2.putText(r_sm, tag_r, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
    cv2.putText(r_sm, "Brush Documented Flags (960p)", (12, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (200, 255, 255), 1)

    divider = np.ones((card_h, 6, 3), dtype=np.uint8) * 128
    row = np.hstack([g_sm, divider, r_sm])
    return row, psnr

print("\n--- 6 HELD-OUT FRAMES EVALUATION ---")
held_out_rows = []
held_out_psnrs = []
for fid, lbl in held_out_specs:
    row, psnr = compute_psnr_and_row(fid, lbl, is_held_out=True)
    if row is not None:
        held_out_rows.append(row)
        held_out_psnrs.append(psnr)

if held_out_rows:
    comp_held_out = np.vstack(held_out_rows)
    out_ho = os.path.join(ARTIFACT_DIR, "gate1_6_held_out_comparison.png")
    cv2.imwrite(out_ho, comp_held_out)
    print(f"\nSaved 6 held-out comparison artifact: gate1_6_held_out_comparison.png")

mean_ho_psnr = np.mean(held_out_psnrs)
min_ho_psnr = np.min(held_out_psnrs)
print(f"\nHELD-OUT PSNR SUMMARY: Mean = {mean_ho_psnr:.2f} dB | Min = {min_ho_psnr:.2f} dB | Target: Mean >= 24 dB, Min >= 20 dB")

# Also check other held-out frames available in eval_7000
all_eval_files = sorted([f for f in os.listdir(EVAL_DIR) if f.endswith('.png')])
print(f"Total held-out views rendered in eval_7000: {len(all_eval_files)}")
all_eval_psnrs = []
for ef in all_eval_files:
    fid = ef.replace('.png', '')
    g_path = os.path.join(GT_DIR, f"{fid}.jpg")
    if os.path.exists(g_path):
        r_img = cv2.imread(os.path.join(EVAL_DIR, ef))
        g_img = cv2.imread(g_path)
        g_res = cv2.resize(g_img, (r_img.shape[1], r_img.shape[0]), interpolation=cv2.INTER_AREA)
        mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
        p = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0
        all_eval_psnrs.append(p)

all_eval_psnrs = np.array(all_eval_psnrs)
print(f"Global Held-Out Set ({len(all_eval_psnrs)} frames): Mean PSNR = {np.mean(all_eval_psnrs):.2f} dB | Median = {np.median(all_eval_psnrs):.2f} dB | Min = {np.min(all_eval_psnrs):.2f} dB")
