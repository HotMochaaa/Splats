import os
import sys
import math
import cv2
import numpy as np

DATASET_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\undistorted"
GT_DIR = os.path.join(DATASET_DIR, "images")
GATE3_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

six_views = [
    ("v1_0011", "Base: Corridor Entrance (Extinguisher & Doors)"),
    ("v1_0051", "Base: Mid-Corridor (Red Doors)"),
    ("v2_0051", "Base: North Turn / Lobby"),
    ("v2_tail_0052", "Tail: Bright Area Transition"),
    ("v2_tail_0102", "Tail: Deep in Bright Corridor"),
    ("v2_tail_0152", "Tail: Corridor Route End Region"),
]

def run_evaluation(step_num=15000):
    eval_dir = os.path.join(GATE3_DIR, f"eval_{step_num:05d}")
    if not os.path.exists(eval_dir):
        eval_dir = os.path.join(GATE3_DIR, f"eval_{step_num}")
    if not os.path.exists(eval_dir):
        print(f"Error: Eval dir for step {step_num} not found at {eval_dir}")
        return False

    print("="*80)
    print(f"EVALUATING GATE 3 HELD-OUT RENDERS (STEP {step_num})")
    print(f"Source Dir: {eval_dir}")
    print("="*80)

    eval_files = sorted([f for f in os.listdir(eval_dir) if f.endswith(".png")])
    all_psnrs = []
    base_psnrs = []
    tail_psnrs = []
    details = {}

    for ef in eval_files:
        fid = os.path.splitext(ef)[0]
        gt_path = os.path.join(GT_DIR, f"{fid}.jpg")
        r_path = os.path.join(eval_dir, ef)
        if not os.path.exists(gt_path):
            continue
            
        r_img = cv2.imread(r_path)
        g_img = cv2.imread(gt_path)
        if r_img is None or g_img is None:
            continue
            
        h, w = r_img.shape[:2]
        g_res = cv2.resize(g_img, (w, h), interpolation=cv2.INTER_AREA)
        mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
        psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0
        
        all_psnrs.append(psnr)
        is_tail = "tail" in fid
        if is_tail:
            tail_psnrs.append(psnr)
        else:
            base_psnrs.append(psnr)
            
        details[fid] = {
            "psnr": psnr,
            "mse": mse,
            "is_tail": is_tail
        }

    mean_all = float(np.mean(all_psnrs))
    min_all = float(np.min(all_psnrs))
    mean_base = float(np.mean(base_psnrs))
    min_base = float(np.min(base_psnrs))
    mean_tail = float(np.mean(tail_psnrs)) if tail_psnrs else 0.0
    min_tail = float(np.min(tail_psnrs)) if tail_psnrs else 0.0

    print(f"Total Held-Out Views:  {len(all_psnrs)}")
    print(f"  Base Views:          {len(base_psnrs)} (Mean: {mean_base:.2f} dB, Min: {min_base:.2f} dB)")
    print(f"  Tail Views:          {len(tail_psnrs)} (Mean: {mean_tail:.2f} dB, Min: {min_tail:.2f} dB)")
    print(f"Gate 3 Overall Mean PSNR: {mean_all:.2f} dB (Gate 2 baseline: 29.90 dB)")
    print(f"Gate 3 Overall Min PSNR:  {min_all:.2f} dB (Gate 2 baseline: 23.20 dB)")

    # Build side-by-side comparison artifact of 6 held-out frames (3 base, 3 tail)
    card_rows = []
    print("\nGenerating 6 Held-Out Side-by-Side Comparison Panels...")
    
    for fid, label in six_views:
        r_path = os.path.join(eval_dir, f"{fid}.png")
        gt_path = os.path.join(GT_DIR, f"{fid}.jpg")
        
        r_img = cv2.imread(r_path)
        g_img = cv2.imread(gt_path)
        
        if r_img is None or g_img is None:
            print(f"Warning: {fid} missing render or GT")
            continue
            
        h, w = r_img.shape[:2]
        g_res = cv2.resize(g_img, (w, h), interpolation=cv2.INTER_AREA)
        
        mse = float(np.mean((g_res.astype(np.float64) - r_img.astype(np.float64)) ** 2))
        psnr = 20.0 * math.log10(255.0 / math.sqrt(mse)) if mse > 0 else 99.0
        
        # Add titles onto images
        cv2.putText(g_res, f"GT: {fid} (Original)", (25, 45), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 0), 2, cv2.LINE_AA)
        cv2.putText(r_img, f"Gate 3 Render (PSNR: {psnr:.2f} dB)", (25, 45), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 255), 2, cv2.LINE_AA)
        
        # Stack side by side
        pair = np.hstack([g_res, r_img])
        
        # Add header banner with description
        header = np.full((55, pair.shape[1], 3), (35, 35, 35), dtype=np.uint8)
        cv2.putText(header, f"{label} | Frame ID: {fid} | PSNR: {psnr:.2f} dB", (25, 37), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (255, 255, 255), 2, cv2.LINE_AA)
        
        combined_card = np.vstack([header, pair])
        card_rows.append(combined_card)

    if card_rows:
        # Resize to manageable height if large
        final_stack = np.vstack(card_rows)
        out_path = os.path.join(GATE3_DIR, "gate3_heldout_eval_6views.png")
        cv2.imwrite(out_path, final_stack)
        print(f"Saved side-by-side artifact to: {out_path}")
        
        art_path = os.path.join(ARTIFACT_DIR, "gate3_heldout_eval_6views.png")
        cv2.imwrite(art_path, final_stack)
        print(f"Saved artifact to: {art_path}")

    # Save JSON summary
    report = {
        "step": step_num,
        "total_views": len(all_psnrs),
        "mean_psnr": mean_all,
        "min_psnr": min_all,
        "gate2_baseline": {
            "mean_psnr": 29.9,
            "min_psnr": 23.2
        },
        "base_metrics": {
            "count": len(base_psnrs),
            "mean_psnr": mean_base,
            "min_psnr": min_base
        },
        "tail_metrics": {
            "count": len(tail_psnrs),
            "mean_psnr": mean_tail,
            "min_psnr": min_tail
        },
        "six_landmark_frames": [
            {"fid": fid, "label": label, "psnr": details.get(fid, {}).get("psnr", None)}
            for fid, label in six_views
        ]
    }
    with open(os.path.join(GATE3_DIR, "gate3_eval_report.json"), "w") as f:
        import json
        json.dump(report, f, indent=2)

    return True

if __name__ == "__main__":
    step = int(sys.argv[1]) if len(sys.argv) > 1 else 15000
    run_evaluation(step)
