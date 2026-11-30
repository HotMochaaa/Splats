import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

raw_dir = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f\raw_1080p"
out_dir = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

poses = [
    ("v1_0011", "Entrance (v1_0011)"),
    ("lift_lobby_v2_0334", "Lift Lobby (v2_0334)"),
    ("v2_tail_0102", "Gallery Corridor (v2_tail_0102)"),
    ("off_path_1u", "Off-Path 1 Unit Left (from v2_tail_0102)")
]

models = [
    ("full", "FULL: scene_gate3_aligned_v2.ksplat", "1,200,000 splats (100.0%)"),
    ("gate3a", "VAR_A (alpha >= 0.06): scene_gate3_alpha006.ksplat", "647,957 splats (-46.0%)"),
    ("gate3b", "VAR_B (alpha >= 0.10): scene_gate3_alpha010.ksplat", "397,134 splats (-66.9%)"),
    ("gate3c", "VAR_C (alpha >= 0.10, scale <= 98%): scene_gate3_alpha010_scale98.ksplat", "389,191 splats (-67.6%)")
]

# Use default font or truetype
try:
    font = ImageFont.truetype("arial.ttf", 36)
    font_small = ImageFont.truetype("arial.ttf", 26)
    font_title = ImageFont.truetype("arialbd.ttf", 44)
except Exception:
    font = ImageFont.load_default()
    font_small = ImageFont.load_default()
    font_title = ImageFont.load_default()

def draw_header_badge(img, title, subtitle):
    draw = ImageDraw.Draw(img)
    # Draw dark translucent banner
    pad = 16
    bbox = draw.textbbox((pad, pad), title, font=font)
    bbox_sub = draw.textbbox((pad, bbox[3] + 6), subtitle, font=font_small)
    box_w = max(bbox[2], bbox_sub[2]) + pad * 2
    box_h = bbox_sub[3] + pad
    
    # Draw solid rectangle
    draw.rectangle([0, 0, box_w + pad, box_h + pad], fill=(15, 23, 42, 230))
    # Border
    draw.rectangle([0, 0, box_w + pad, box_h + pad], outline=(59, 130, 246), width=3)
    draw.text((pad, pad), title, fill=(255, 255, 255), font=font)
    draw.text((pad, bbox[3] + 6), subtitle, fill=(147, 197, 253), font=font_small)

for pose_key, pose_title in poses:
    print(f"Processing pose: {pose_title}...")
    imgs = {}
    for m_key, m_name, m_stats in models:
        fpath = os.path.join(raw_dir, f"{pose_key}_{m_key}.png")
        im = Image.open(fpath).convert("RGB")
        imgs[m_key] = (im, m_name, m_stats)
    
    # 1. Build 4-panel image: 2x2 grid (each 1920x1080 -> total 3840x2160, resized to 2560x1440 for fast loading/viewing)
    w, h = 1920, 1080
    grid_img = Image.new("RGB", (w * 2, h * 2 + 120), (10, 10, 15))
    grid_draw = ImageDraw.Draw(grid_img)
    
    # Top overall title bar
    grid_draw.rectangle([0, 0, w * 2, 120], fill=(20, 24, 33))
    grid_draw.text((40, 30), f"Camera Pose: {pose_title} | 1920x1080 Native Render Comparison", fill=(255, 255, 255), font=font_title)
    
    coords = [
        (0, 120),          # FULL (top-left)
        (w, 120),          # VAR_A (top-right)
        (0, 120 + h),      # VAR_B (bottom-left)
        (w, 120 + h)       # VAR_C (bottom-right)
    ]
    
    for idx, (m_key, m_name, m_stats) in enumerate(models):
        im, name, stats = imgs[m_key]
        im_labeled = im.copy()
        draw_header_badge(im_labeled, name, stats)
        grid_img.paste(im_labeled, coords[idx])
        # Separator borders
        x, y = coords[idx]
        grid_draw.rectangle([x, y, x + w, y + h], outline=(60, 70, 85), width=4)
        
    out_4panel = os.path.join(out_dir, f"compare_pose_{pose_key}_4panels.png")
    # Save optimized 4-panel image
    grid_img.save(out_4panel, quality=92)
    print(f"Saved: {out_4panel}")
    
    # 2. Compute Difference Map: A minus FULL
    im_full = np.array(imgs["full"][0], dtype=np.float32)
    im_a = np.array(imgs["gate3a"][0], dtype=np.float32)
    
    diff = np.abs(im_a - im_full) # [H, W, 3]
    diff_gray = np.mean(diff, axis=-1)
    
    mae = np.mean(diff_gray)
    max_diff = np.max(diff_gray)
    rmse = np.sqrt(np.mean(diff_gray**2))
    psnr = 20 * np.log10(255.0 / (rmse + 1e-8))
    pct_gt_10 = np.mean(diff_gray > 10.0) * 100
    pct_gt_30 = np.mean(diff_gray > 30.0) * 100
    
    # Amplified visual delta (3x amplification)
    amp_diff = np.clip(diff * 3.0, 0, 255).astype(np.uint8)
    
    # Heatmap visualization: colormap
    # Blue (0) -> Green -> Yellow -> Red (high diff)
    norm_diff = np.clip(diff_gray / 50.0, 0.0, 1.0) # saturated at diff=50
    heat = np.zeros((h, w, 3), dtype=np.uint8)
    heat[..., 0] = (np.clip(2.0 * norm_diff - 0.5, 0, 1) * 255).astype(np.uint8) # R
    heat[..., 1] = (np.clip(1.0 - np.abs(2.0 * norm_diff - 1.0), 0, 1) * 255).astype(np.uint8) # G
    heat[..., 2] = (np.clip(1.0 - 2.0 * norm_diff, 0, 1) * 255).astype(np.uint8) # B
    
    # Blend heatmap over dim full image
    dim_full = (im_full * 0.35).astype(np.uint8)
    overlay = np.where(norm_diff[..., None] > 0.05, heat, dim_full)
    
    # Combine side-by-side: Left = FULL, Middle = VAR_A, Right = Delta Heatmap (3x amp)
    # Canvas: 3840 x 1080 (FULL side-by-side with Amplified Diff and Heatmap)
    # Actually user asked: "Also give a difference image (A minus FULL) per pose."
    # Let's create a clear dual-panel diff image:
    # Top/Left: Amplified Diff (3x); Right: Overlay Heatmap on Geometry with stats banner.
    diff_canvas = Image.new("RGB", (w * 2, h + 120), (10, 10, 15))
    diff_draw = ImageDraw.Draw(diff_canvas)
    
    diff_draw.rectangle([0, 0, w * 2, 120], fill=(20, 24, 33))
    stats_text = f"MAE: {mae:.2f} / 255 | PSNR: {psnr:.2f} dB | Max Delta: {max_diff:.0f} | Pixels > 10: {pct_gt_10:.2f}% | Pixels > 30: {pct_gt_30:.2f}%"
    diff_draw.text((40, 20), f"Difference Analysis: VAR_A minus FULL | Pose: {pose_title}", fill=(255, 255, 255), font=font_title)
    diff_draw.text((40, 75), stats_text, fill=(56, 189, 248), font=font_small)
    
    im_amp = Image.fromarray(amp_diff)
    im_heat = Image.fromarray(overlay)
    
    # Labels on subpanels
    draw_header_badge(im_amp, "Amplified Absolute Difference (|VAR_A - FULL| * 3)", "Shows fine structural deltas, edge deviations & alpha gaps")
    draw_header_badge(im_heat, "Difference Heatmap on Geometric Base", "Blue: negligible (diff < 2) | Green: 10-25 | Red: severe (> 50)")
    
    diff_canvas.paste(im_amp, (0, 120))
    diff_canvas.paste(im_heat, (w, 120))
    diff_draw.rectangle([0, 120, w, 120 + h], outline=(60, 70, 85), width=4)
    diff_draw.rectangle([w, 120, w * 2, 120 + h], outline=(60, 70, 85), width=4)
    
    out_diff = os.path.join(out_dir, f"diff_pose_{pose_key}_A_minus_FULL.png")
    diff_canvas.save(out_diff, quality=92)
    print(f"Saved: {out_diff} | {stats_text}")

print("All comparison artifacts generated successfully!")
