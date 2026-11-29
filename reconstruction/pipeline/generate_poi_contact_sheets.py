import os
import glob
import cv2
import numpy as np

def make_contact_sheet(frames_dir, video_name, out_path, cols=4):
    files = sorted(glob.glob(os.path.join(frames_dir, "*.webp")))
    if not files:
        files = sorted(glob.glob(os.path.join(frames_dir, "*.jpg")) + glob.glob(os.path.join(frames_dir, "*.png")))

    total_frames = len(files)
    fps = 10.0 # Extracted at 10 fps

    # 1 frame every 5 seconds -> every 50 frames
    step = 50
    selected_indices = list(range(0, total_frames, step))
    print(f"[{video_name}] Total: {total_frames} frames ({total_frames/fps:.1f}s). Selected {len(selected_indices)} frames (1 every 5s).")

    card_w = 400
    card_h = 225 # 16:9 aspect ratio

    cards = []
    for idx in selected_indices:
        fpath = files[idx]
        img = cv2.imread(fpath)
        if img is None:
            continue

        sec = idx / fps
        mins = int(sec // 60)
        secs = sec % 60
        ts_str = f"{mins:02d}:{secs:04.1f}"

        resized = cv2.resize(img, (card_w, card_h))

        # Bottom label bar
        bar_h = 36
        bar = np.zeros((bar_h, card_w, 3), dtype=np.uint8)
        bar[:, :] = [18, 22, 28]

        fname = os.path.splitext(os.path.basename(fpath))[0]
        text_left = f"{video_name} | {ts_str}"
        text_right = f"#{fname}"

        cv2.putText(bar, text_left, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.60, (0, 255, 255), 2)
        cv2.putText(bar, text_right, (card_w - 110, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (200, 200, 200), 1)

        card = np.vstack([resized, bar])
        cards.append(card)

    num_cards = len(cards)
    rows = int(np.ceil(num_cards / cols))

    # Pad with blank cards if needed
    full_card_h = card_h + 36
    blank_card = np.zeros((full_card_h, card_w, 3), dtype=np.uint8)

    grid_rows = []
    for r in range(rows):
        row_cards = []
        for c in range(cols):
            card_idx = r * cols + c
            if card_idx < num_cards:
                row_cards.append(cards[card_idx])
            else:
                row_cards.append(blank_card)
        grid_rows.append(np.hstack(row_cards))

    contact_sheet = np.vstack(grid_rows)

    # Top title header
    header_h = 50
    header = np.zeros((header_h, contact_sheet.shape[1], 3), dtype=np.uint8)
    header[:, :] = [10, 14, 20]
    title_str = f"{video_name} Walkthrough Contact Sheet (1 Frame Every 5 Seconds with True Timestamps)"
    cv2.putText(header, title_str, (20, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 255, 200), 2)

    final_img = np.vstack([header, contact_sheet])
    cv2.imwrite(out_path, final_img)
    print(f"Saved contact sheet: {out_path} ({final_img.shape[1]}x{final_img.shape[0]}, {num_cards} views)")

def main():
    art_dir = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"
    v1_dir = r"c:\Users\abhij\OneDrive\Desktop\Ref\frames\v1"
    v2_dir = r"c:\Users\abhij\OneDrive\Desktop\Ref\frames\v2"

    out_v1 = os.path.join(art_dir, "video1_poi_contact_sheet.png")
    out_v2 = os.path.join(art_dir, "video2_poi_contact_sheet.png")

    make_contact_sheet(v1_dir, "Video 1 (IMG_4099)", out_v1, cols=4)
    make_contact_sheet(v2_dir, "Video 2 (IMG_4100)", out_v2, cols=5)

if __name__ == "__main__":
    main()
