import os
import cv2
import numpy as np

def main():
    base_dir = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
    gt_dir = os.path.join(base_dir, "undistorted", "images")
    eval_15k_dir = os.path.join(base_dir, "checkpoints", "eval_15000")
    eval_3k_dir = os.path.join(base_dir, "test_3k_undistorted", "checkpoints", "eval_3000")

    frames = [
        ("v1_0011", "Corridor Entrance"),
        ("v1_0051", "Mid-Corridor"),
        ("v1_0101", "Squash Court Enclosure"),
        ("v2_0051", "North Extinguisher Turn"),
        ("v2_0151", "Elevator Lobby"),
        ("v2_0351", "Balcony Gallery"),
    ]

    card_h = 320
    card_w = 480
    rows = []

    for fid, loc in frames:
        gt_path = os.path.join(gt_dir, f"{fid}.jpg")
        r15k_path = os.path.join(eval_15k_dir, f"{fid}.png")
        r3k_path = os.path.join(eval_3k_dir, f"{fid}.png")

        gt = cv2.imread(gt_path)
        r15k = cv2.imread(r15k_path) if os.path.exists(r15k_path) else None
        r3k = cv2.imread(r3k_path)

        gt_sm = cv2.resize(gt, (card_w, card_h))
        r3k_sm = cv2.resize(r3k, (card_w, card_h))

        if r15k is not None:
            r15k_sm = cv2.resize(r15k, (card_w, card_h))
        else:
            r15k_sm = np.zeros((card_h, card_w, 3), dtype=np.uint8)

        # Annotations
        cv2.putText(gt_sm, f"Real Frame: {fid}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        cv2.putText(gt_sm, f"HELD-OUT (10%) | {loc}", (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 255, 200), 1)

        cv2.putText(r15k_sm, "Step 15,000 (Blurred Baseline)", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        cv2.putText(r15k_sm, "119k splats | Distorted input", (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 180, 255), 1)

        cv2.putText(r3k_sm, "Step 3,000 (PINHOLE Undistorted)", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        cv2.putText(r3k_sm, "991k splats | Aggressive growth", (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (220, 255, 220), 1)

        div = np.ones((card_h, 4, 3), dtype=np.uint8) * 160
        row = np.hstack([gt_sm, div, r15k_sm, div, r3k_sm])
        rows.append(row)

    final_comp = np.vstack(rows)
    out_path = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f\step3k_vs_step15k_comparison.png"
    cv2.imwrite(out_path, final_comp)
    print(f"Comparison saved to {out_path} ({final_comp.shape[1]}x{final_comp.shape[0]})")

if __name__ == "__main__":
    main()
