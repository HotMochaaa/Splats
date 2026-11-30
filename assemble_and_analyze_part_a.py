import os
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

print("="*80)
print("ASSEMBLING PART A COMPARISONS & ANALYZING VISUAL INTEGRITY / HOLES / SH")
print("="*80)

poses = ['entrance', 'lift_lobby', 'gallery']
pose_titles = {'entrance': 'Entrance Corridor', 'lift_lobby': 'Elevator / Lift Lobby', 'gallery': 'Bright Gallery Corridor'}

# 1. Assemble Variants Grid (Full vs A vs B vs C)
variants = [
    ('full', 'Gate 3 Full (1.20M splats, 68 FPS)'),
    ('var_a', 'Variant A: alpha>=0.06 (648k splats, 84 FPS)'),
    ('var_b', 'Variant B: alpha>=0.10 (397k splats, 89 FPS)'),
    ('var_c', 'Variant C: alpha>=0.10 + 98% scale (389k splats, 90 FPS)')
]

cell_w, cell_h = 480, 300

# 3 rows (poses), 4 columns (variants)
grid_w = cell_w * 4 + 50
grid_h = cell_h * 3 + 80
img_var_grid = Image.new('RGB', (grid_w, grid_h), color=(15, 23, 42))
draw_var = ImageDraw.Draw(img_var_grid)

# Header banner
draw_var.text((20, 15), "PART A1: GATE 3 CLEANUP VARIANTS VS FULL MODEL BENCHMARK (ENTRANCE, LIFT LOBBY, GALLERY)", fill=(248, 250, 252))

# Hole detection analysis
hole_analysis = {}

for r_idx, pose in enumerate(poses):
    y_off = 50 + r_idx * (cell_h + 10)
    
    # Load full image for baseline comparison
    full_path = os.path.join(ARTIFACT_DIR, f"partA_full_{pose}.png")
    im_full = Image.open(full_path)
    arr_full = np.array(im_full.convert('RGB'))[100:800, 100:1300]
    
    for c_idx, (var_id, var_name) in enumerate(variants):
        x_off = 10 + c_idx * (cell_w + 10)
        im_path = os.path.join(ARTIFACT_DIR, f"partA_{var_id}_{pose}.png")
        im = Image.open(im_path)
        im_resized = im.resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        
        # Draw label on tile
        draw_tile = ImageDraw.Draw(im_resized)
        draw_tile.rectangle([5, 5, cell_w - 5, 32], fill=(10, 15, 29, 230))
        label_text = f"{pose_titles[pose]} | {var_id.upper()}"
        draw_tile.text((12, 10), label_text, fill=(248, 250, 252))
        
        img_var_grid.paste(im_resized, (x_off, y_off))
        
        # Check for holes / alpha drops:
        # Measure black / background pixel increase versus full
        arr_cur = np.array(im.convert('RGB'))[100:800, 100:1300]
        # Dark void pixels (R < 15, G < 15, B < 15)
        void_cur = np.mean(np.all(arr_cur < 18, axis=-1)) * 100.0
        void_full = np.mean(np.all(arr_full < 18, axis=-1)) * 100.0
        
        # Mean absolute error vs full
        mae = np.mean(np.abs(arr_cur.astype(float) - arr_full.astype(float)))
        
        key = f"{var_id}_{pose}"
        hole_analysis[key] = {
            "void_pct": round(void_cur, 2),
            "void_delta": round(void_cur - void_full, 2),
            "mae": round(mae, 2)
        }

var_grid_path = os.path.join(ARTIFACT_DIR, "partA_variants_comparison_grid.png")
img_var_grid.save(var_grid_path, quality=95)
print(f"Saved variants comparison: {var_grid_path}")

# 2. Assemble Spherical Harmonics Grid (KSPLAT vs PLY SH1 vs PLY SH2)
sh_models = [
    ('ksplat', '1. KSPLAT (SH Deg 1 compressed 8-bit)'),
    ('ply_sh1', '2. RAW PLY (SH Degree 1 float)'),
    ('ply_sh2', '3. RAW PLY (SH Degree 2 float)')
]

sh_cell_w, sh_cell_h = 600, 380
grid_sh_w = sh_cell_w * 3 + 40
grid_sh_h = sh_cell_h * 3 + 80
img_sh_grid = Image.new('RGB', (grid_sh_w, grid_sh_h), color=(15, 23, 42))
draw_sh = ImageDraw.Draw(img_sh_grid)

draw_sh.text((20, 15), "PART A2: SPHERICAL HARMONICS COMPARISON: KSPLAT VS PLY SH DEGREE 1 & DEGREE 2", fill=(248, 250, 252))

sh_diff_stats = {}

for r_idx, pose in enumerate(poses):
    y_off = 50 + r_idx * (sh_cell_h + 10)
    
    im_ks = Image.open(os.path.join(ARTIFACT_DIR, f"partA_sh_ksplat_{pose}.png"))
    im_sh1 = Image.open(os.path.join(ARTIFACT_DIR, f"partA_sh_ply_sh1_{pose}.png"))
    im_sh2 = Image.open(os.path.join(ARTIFACT_DIR, f"partA_sh_ply_sh2_{pose}.png"))
    
    arr_ks = np.array(im_ks.convert('RGB'))[100:800, 100:1300].astype(float)
    arr_sh1 = np.array(im_sh1.convert('RGB'))[100:800, 100:1300].astype(float)
    arr_sh2 = np.array(im_sh2.convert('RGB'))[100:800, 100:1300].astype(float)
    
    # Compute differences:
    # KSPLAT vs PLY SH1 (shows quantization / compression loss)
    diff_ks_sh1 = np.mean(np.abs(arr_ks - arr_sh1))
    # PLY SH1 vs PLY SH2 (shows higher-order SH view-dependent reflection gain)
    diff_sh1_sh2 = np.mean(np.abs(arr_sh1 - arr_sh2))
    # KSPLAT vs PLY SH2 (total difference)
    diff_ks_sh2 = np.mean(np.abs(arr_ks - arr_sh2))
    
    psnr_ks_sh2 = 10 * np.log10(255**2 / max(1e-5, np.mean((arr_ks - arr_sh2)**2)))
    
    sh_diff_stats[pose] = {
        "mae_ksplat_vs_ply_sh1": round(diff_ks_sh1, 2),
        "mae_ply_sh1_vs_ply_sh2": round(diff_sh1_sh2, 2),
        "mae_ksplat_vs_ply_sh2": round(diff_ks_sh2, 2),
        "psnr_ksplat_vs_ply_sh2": round(psnr_ks_sh2, 2)
    }
    
    for c_idx, (sh_id, sh_name) in enumerate(sh_models):
        x_off = 10 + c_idx * (sh_cell_w + 10)
        im_src = im_ks if sh_id=='ksplat' else (im_sh1 if sh_id=='ply_sh1' else im_sh2)
        im_res = im_src.resize((sh_cell_w, sh_cell_h), Image.Resampling.LANCZOS)
        
        draw_t = ImageDraw.Draw(im_res)
        draw_t.rectangle([5, 5, sh_cell_w - 5, 36], fill=(10, 15, 29, 230))
        draw_t.text((15, 12), f"{pose_titles[pose]} | {sh_name}", fill=(248, 250, 252))
        
        img_sh_grid.paste(im_res, (x_off, y_off))

sh_grid_path = os.path.join(ARTIFACT_DIR, "partA_sh_comparison_grid.png")
img_sh_grid.save(sh_grid_path, quality=95)
print(f"Saved SH comparison: {sh_grid_path}")

print("\n" + "="*80)
print("HOLE ANALYSIS (Void pixel % and MAE vs Full Model):")
for k, v in hole_analysis.items():
    print(f"  {k:25s}: Void={v['void_pct']}% (Delta={v['void_delta']:+.2f}%) | MAE vs Full={v['mae']}")

print("\n" + "="*80)
print("SPHERICAL HARMONICS COMPARISON STATS:")
for k, v in sh_diff_stats.items():
    print(f"  {k:15s}: KSPLAT vs SH1 MAE={v['mae_ksplat_vs_ply_sh1']} | SH1 vs SH2 MAE={v['mae_ply_sh1_vs_ply_sh2']} | KSPLAT vs SH2 MAE={v['mae_ksplat_vs_ply_sh2']} | PSNR={v['psnr_ksplat_vs_ply_sh2']} dB")
print("="*80)
