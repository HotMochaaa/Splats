import os
import cv2
import numpy as np

DATASET_GT = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\undistorted\images"
GATE2_EVAL = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\splats\gate2\eval_15000"
GATE3_EVAL = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended\eval_15000"
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

poses = [
    ("v1_0011", "Entrance Corridor (Extinguisher & Red Doors)"),
    ("v2_0051", "North Turn / Lift Lobby Corner"),
    ("v2_tail_0052", "Extended Route (Bright Area Transition)")
]

rows = []
for fid, desc in poses:
    gt_path = os.path.join(DATASET_GT, f"{fid}.jpg")
    g2_path = os.path.join(GATE2_EVAL, f"{fid}.png")
    g3_path = os.path.join(GATE3_EVAL, f"{fid}.png")

    gt = cv2.imread(gt_path)
    g3 = cv2.imread(g3_path)
    g2 = cv2.imread(g2_path) if os.path.exists(g2_path) else None

    target_h, target_w = 400, 712  # 16:9 standard preview size

    def prep_img(img, title, psnr_val=None):
        if img is None:
            canvas = np.zeros((target_h, target_w, 3), dtype=np.uint8)
            cv2.putText(canvas, title, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 2)
            cv2.putText(canvas, "(Not reconstructed in Gate 2)", (50, target_h//2), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (120, 120, 120), 2)
            return canvas
        resized = cv2.resize(img, (target_w, target_h), interpolation=cv2.INTER_AREA)
        # Banner overlay
        banner = np.zeros((45, target_w, 3), dtype=np.uint8)
        lbl = title
        if psnr_val is not None:
            lbl += f" | PSNR: {psnr_val:.2f} dB"
        cv2.putText(resized, lbl, (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 255), 2, cv2.LINE_AA)
        return resized

    def calc_psnr(im1, im2):
        if im1 is None or im2 is None: return None
        h, w = im1.shape[:2]
        r2 = cv2.resize(im2, (w, h), interpolation=cv2.INTER_AREA)
        mse = np.mean((im1.astype(np.float64) - r2.astype(np.float64))**2)
        return 20.0 * np.log10(255.0 / np.sqrt(mse)) if mse > 0 else 99.0

    psnr_g2 = calc_psnr(gt, g2)
    psnr_g3 = calc_psnr(gt, g3)

    p_gt = prep_img(gt, f"Real Ground Truth: {fid}")
    p_g2 = prep_img(g2, "Gate 2 Render", psnr_g2)
    p_g3 = prep_img(g3, "Gate 3 Render (Extended)", psnr_g3)

    header = np.zeros((40, target_w * 3, 3), dtype=np.uint8)
    cv2.putText(header, f"Pose: {fid} — {desc}", (20, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (255, 255, 255), 2)

    row_imgs = np.hstack([p_gt, p_g2, p_g3])
    row = np.vstack([header, row_imgs])
    rows.append(row)

final_panel = np.vstack(rows)
out_path = os.path.join(ARTIFACT_DIR, "gate3_alignment_verification_3poses.png")
cv2.imwrite(out_path, final_panel)
print("Saved 3-pose alignment verification artifact to:", out_path)
