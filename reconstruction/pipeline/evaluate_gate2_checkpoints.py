import os
import sys
import math
import cv2
import numpy as np

DATASET_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\undistorted_raw"
GT_DIR = os.path.join(DATASET_DIR, "images")
GATE2_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\splats\gate2"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

landmark_frames = [
    ("v1_0011", "Corridor Entrance (Extinguisher & Doors)"),
    ("v1_0051", "Mid-Corridor (Red Doors)"),
    ("v1_0101", "Squash Court Glass Enclosure"),
    ("v2_0051", "North Turn (Extinguisher Corner)"),
    ("v2_0151", "Elevator Lobby Window"),
    ("v2_0351", "Balcony Gallery Columns"),
]

def evaluate_eval_dir(step_num):
    eval_dir = os.path.join(GATE2_DIR, f"eval_{step_num:05d}")
    if not os.path.exists(eval_dir):
        eval_dir = os.path.join(GATE2_DIR, f"eval_{step_num}")
    if not os.path.exists(eval_dir):
        print(f"Eval dir for step {step_num} not found yet at {eval_dir}")
        return None

    print(f"\nEvaluating Step {step_num} Held-Out Renders from: {eval_dir}")
    eval_files = sorted([f for f in os.listdir(eval_dir) if f.endswith(".png")])
    all_psnrs = []

    for ef in eval_files:
        fid = os.path.splitext(ef)[0]
        gt_path = os.path.join(GT_DIR, f"{fid}.jpg")
        r_path = os.path.join(eval_dir, ef)
        if not os.path.exists(gt_path):
            continue
        r_img = cv2.imread(r_path)
        g_img = cv2.imread(gt_path)
        h, w = r_img.shape[:2]
        g_res = cv2.resize(g_img, (w, h), interpolation=cv2.INTER_AREA)
        mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
        psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0
        all_psnrs.append(psnr)

    print(f"Total Held-Out Views: {len(all_psnrs)}")
    print(f"Mean Held-Out PSNR:   {np.mean(all_psnrs):.2f} dB")
    print(f"Min Held-Out PSNR:    {np.min(all_psnrs):.2f} dB")
    print(f"Max Held-Out PSNR:    {np.max(all_psnrs):.2f} dB")

    # Generate 6-view comparison
    card_rows = []
    print("\n--- 6 LANDMARK HELD-OUT FRAMES ---")
    for fid, desc in landmark_frames:
        r_path = os.path.join(eval_dir, f"{fid}.png")
        gt_path = os.path.join(GT_DIR, f"{fid}.jpg")
        r_img = cv2.imread(r_path)
        g_img = cv2.imread(gt_path)
        h, w = r_img.shape[:2]
        g_res = cv2.resize(g_img, (w, h), interpolation=cv2.INTER_AREA)
        mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
        psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0
        print(f"  {fid} | {desc:45s} | PSNR = {psnr:.2f} dB")

        ch = 380
        cw = int(w * (ch / h))
        g_sm = cv2.resize(g_res, (cw, ch))
        r_sm = cv2.resize(r_img, (cw, ch))

        cv2.putText(g_sm, f"GT (Held-Out): {fid}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        cv2.putText(g_sm, desc, (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (220, 255, 220), 1)

        cv2.putText(r_sm, f"Gate 2 Step {step_num} | PSNR: {psnr:.2f} dB", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
        cv2.putText(r_sm, f"Brush 1280p ({w}x{h})", (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (220, 255, 255), 1)

        div = np.ones((ch, 6, 3), dtype=np.uint8) * 128
        card_rows.append(np.hstack([g_sm, div, r_sm]))

    comp_img = np.vstack(card_rows)
    out_comp = os.path.join(ARTIFACT_DIR, f"gate2_step_{step_num}_6_held_out_comparison.png")
    cv2.imwrite(out_comp, comp_img)
    print(f"\nSaved 6-view comparison: {out_comp}")
    return np.mean(all_psnrs)

if __name__ == "__main__":
    step = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    evaluate_eval_dir(step)
