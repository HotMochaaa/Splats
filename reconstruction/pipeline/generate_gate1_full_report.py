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
print("AUDITING GATE 1 BASELINE EVALUATION (BRUSH OWN EVAL RENDERS)")
print(f"Eval Renders Dir: {EVAL_DIR}")
print(f"Ground Truth Dir: {GT_DIR}")
print("="*80)

# Check all 75 eval renders
eval_files = sorted([f for f in os.listdir(EVAL_DIR) if f.endswith(".png")])
all_psnrs = []
eval_data = []

for ef in eval_files:
    fid = os.path.splitext(ef)[0]
    gt_path = os.path.join(GT_DIR, f"{fid}.jpg")
    r_path = os.path.join(EVAL_DIR, ef)
    if not os.path.exists(gt_path):
        continue
    r_img = cv2.imread(r_path)
    g_img = cv2.imread(gt_path)
    h, w = r_img.shape[:2]
    g_res = cv2.resize(g_img, (w, h), interpolation=cv2.INTER_AREA)
    mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
    psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0
    all_psnrs.append(psnr)
    eval_data.append((fid, psnr))

print(f"Total Held-Out Views: {len(all_psnrs)}")
print(f"Mean Held-Out PSNR:   {np.mean(all_psnrs):.2f} dB (Gate requirement >= 24 dB)")
print(f"Min Held-Out PSNR:    {np.min(all_psnrs):.2f} dB (Gate requirement >= 20 dB)")
print(f"Max Held-Out PSNR:    {np.max(all_psnrs):.2f} dB")
print(f"Median Held-Out PSNR: {np.median(all_psnrs):.2f} dB")

# 6 landmark frames
landmark_frames = [
    ("v1_0011", "Corridor Entrance (Fire Extinguisher & Red Doors)"),
    ("v1_0051", "Mid-Corridor (Red Doors & Depth)"),
    ("v1_0101", "Squash Court Glass Enclosure"),
    ("v2_0051", "North Turn (Corner Extinguisher)"),
    ("v2_0151", "Elevator Lobby (Window & Balcony Glass)"),
    ("v2_0351", "Balcony Gallery (Columns & Light)"),
]

print("\n--- 6 LANDMARK HELD-OUT FRAMES ---")
card_rows = []
for fid, desc in landmark_frames:
    r_path = os.path.join(EVAL_DIR, f"{fid}.png")
    g_path = os.path.join(GT_DIR, f"{fid}.jpg")
    r_img = cv2.imread(r_path)
    g_img = cv2.imread(gt_path)
    h, w = r_img.shape[:2]
    g_res = cv2.resize(g_img, (w, h), interpolation=cv2.INTER_AREA)
    mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
    psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0
    print(f"  {fid} | {desc:55s} | PSNR = {psnr:.2f} dB")

    # Build side-by-side card
    ch = 380
    cw = int(w * (ch / h))
    g_sm = cv2.resize(g_res, (cw, ch))
    r_sm = cv2.resize(r_img, (cw, ch))

    cv2.putText(g_sm, f"GT (Held-Out): {fid}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
    cv2.putText(g_sm, desc, (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (220, 255, 220), 1)

    cv2.putText(r_sm, f"Gate 1 Baseline (7k steps) | PSNR: {psnr:.2f} dB", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
    cv2.putText(r_sm, "Brush Documented Flags (960p, 640k splats)", (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (220, 255, 255), 1)

    div = np.ones((ch, 6, 3), dtype=np.uint8) * 128
    card_rows.append(np.hstack([g_sm, div, r_sm]))

# Save comprehensive 6-frame comparison
comp_img = np.vstack(card_rows)
out_comp = os.path.join(ARTIFACT_DIR, "gate1_6_held_out_comparison.png")
cv2.imwrite(out_comp, comp_img)
print(f"\nSaved updated 6-view comparison: {out_comp}")

# Now build high-resolution detail crops proving recognition of:
# 1. Fire extinguisher and gauge (v1_0011)
# 2. Text "ELECTRICAL" and "L.V. SHAFT" (v1_0011)
# 3. Door handle and trim (v1_0011 / v1_0051)
# 4. Balcony window frame and railing (v2_0151)
v1_0011_r = cv2.imread(os.path.join(EVAL_DIR, "v1_0011.png"))
v1_0011_g = cv2.imread(os.path.join(GT_DIR, "v1_0011.jpg"))
h, w = v1_0011_r.shape[:2]
v1_0011_g = cv2.resize(v1_0011_g, (w, h), interpolation=cv2.INTER_AREA)

# Extinguisher crop: roughly around x=[70%, 90%], y=[10%, 60%]
# Let's crop extinguisher and door text
crop_ext_r = v1_0011_r[int(h*0.08):int(h*0.62), int(w*0.75):int(w*0.95)]
crop_ext_g = v1_0011_g[int(h*0.08):int(h*0.62), int(w*0.75):int(w*0.95)]

crop_txt_r = v1_0011_r[int(h*0.05):int(h*0.35), int(w*0.02):int(w*0.32)]
crop_txt_g = v1_0011_g[int(h*0.05):int(h*0.35), int(w*0.02):int(w*0.32)]

# Resize crops for display
crop_ext_g = cv2.resize(crop_ext_g, (400, 360))
crop_ext_r = cv2.resize(crop_ext_r, (400, 360))
cv2.putText(crop_ext_g, "GT: Extinguisher & Gauge", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
cv2.putText(crop_ext_r, "Gate 1: Extinguisher & Gauge", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)

crop_txt_g = cv2.resize(crop_txt_g, (400, 360))
crop_txt_r = cv2.resize(crop_txt_r, (400, 360))
cv2.putText(crop_txt_g, "GT: Door Text (ELECTRICAL)", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
cv2.putText(crop_txt_r, "Gate 1: Door Text (ELECTRICAL)", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)

div_v = np.ones((360, 6, 3), dtype=np.uint8) * 128
row1 = np.hstack([crop_ext_g, div_v, crop_ext_r])
row2 = np.hstack([crop_txt_g, div_v, crop_txt_r])
detail_panel = np.vstack([row1, np.ones((6, row1.shape[1], 3), dtype=np.uint8)*128, row2])

out_detail = os.path.join(ARTIFACT_DIR, "gate1_visual_recognition_details.png")
cv2.imwrite(out_detail, detail_panel)
print(f"Saved visual recognition detail panel: {out_detail}")
