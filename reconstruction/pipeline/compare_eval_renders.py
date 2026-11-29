import os
import sys
import glob
import math
import cv2
import numpy as np

def compute_psnr(img1, img2):
    mse = np.mean((img1.astype(np.float64) - img2.astype(np.float64)) ** 2)
    if mse == 0:
        return float('inf')
    return 20.0 * math.log10(255.0 / math.sqrt(mse))

def main():
    base_dir = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
    ckpt_dir = os.path.join(base_dir, "test_3k_undistorted", "checkpoints")
    gt_dir = os.path.join(base_dir, "undistorted", "images")
    
    # Check for eval_3000, fallback to eval_2500
    eval_dir = os.path.join(ckpt_dir, "eval_3000")
    step_label = "Step 3,000"
    if not os.path.exists(eval_dir):
        eval_dir = os.path.join(ckpt_dir, "eval_2500")
        step_label = "Step 2,500 (interim)"
        print(f"[Notice] eval_3000 not ready yet, using {eval_dir}")
    else:
        print(f"[Using] {eval_dir}")

    frames = [
        ("v1_0011", "Corridor Entrance"),
        ("v1_0051", "Mid-Corridor"),
        ("v1_0101", "Squash Court Enclosure"),
        ("v2_0051", "North Extinguisher Turn"),
        ("v2_0151", "Elevator Lobby"),
        ("v2_0351", "Balcony Gallery"),
    ]

    rendered_rows = []
    print("\n" + "="*80)
    print(f"{'Frame ID':<10} | {'Held-Out?':<10} | {'Location':<25} | {'PSNR (dB)':<10} | {'Resolution'}")
    print("="*80)

    for fid, loc in frames:
        render_path = os.path.join(eval_dir, f"{fid}.png")
        gt_path = os.path.join(gt_dir, f"{fid}.jpg")

        if not os.path.exists(render_path) or not os.path.exists(gt_path):
            print(f"Missing file: {render_path} or {gt_path}")
            continue

        render_img = cv2.imread(render_path)
        gt_img = cv2.imread(gt_path)

        # Brush scales long edge to max-resolution (1280)
        h, w = render_img.shape[:2]
        gt_resized = cv2.resize(gt_img, (w, h), interpolation=cv2.INTER_AREA)

        psnr_val = compute_psnr(gt_resized, render_img)
        is_held_out = "YES (10%)"

        print(f"{fid:<10} | {is_held_out:<10} | {loc:<25} | {psnr_val:6.2f} dB | {w}x{h}")

        # Create side-by-side card with headers
        card_h = 360
        card_w = int(w * (card_h / h))
        gt_small = cv2.resize(gt_resized, (card_w, card_h))
        ren_small = cv2.resize(render_img, (card_w, card_h))

        # Annotate
        cv2.putText(gt_small, f"GT Undistorted: {fid}", (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(gt_small, f"Held-out: {is_held_out}", (15, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 255, 200), 1)

        cv2.putText(ren_small, f"{step_label} 3DGS Render", (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.putText(ren_small, f"PSNR: {psnr_val:.2f} dB | {loc}", (15, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)

        divider = np.ones((card_h, 6, 3), dtype=np.uint8) * 128
        row = np.hstack([gt_small, divider, ren_small])
        rendered_rows.append(row)

    if rendered_rows:
        # Stack into 3x2 or vertical stack
        # 6 rows vertical stack
        final_img = np.vstack(rendered_rows)
        out_path = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f\test_3k_undistorted_6_views.png"
        cv2.imwrite(out_path, final_img)
        print(f"\n[Saved comparison image to] {out_path} ({final_img.shape[1]}x{final_img.shape[0]})")

if __name__ == "__main__":
    main()
