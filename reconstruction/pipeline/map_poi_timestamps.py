import os
import csv
import cv2
import numpy as np

def map_timestamps_to_frames(timestamp_list, csv_path=None, images_dir=None, out_dir=None):
    """
    timestamp_list: list of tuples (room_name, timestamp_sec)
    """
    workspace = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor'
    if csv_path is None:
        csv_path = os.path.join(workspace, 'per_frame_reconstruction_status.csv')
    if images_dir is None:
        images_dir = os.path.join(workspace, 'images')
    if out_dir is None:
        out_dir = os.path.join(workspace, 'qa', 'poi_frames')
    os.makedirs(out_dir, exist_ok=True)

    # Load CSV
    frames_data = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            frames_data.append({
                'frame_id': row['frame_id'],
                'source_video': row['source_video'],
                'raw_frame': row['raw_extracted_frame'],
                't_sec': float(row['true_timestamp_sec']),
                'model': row['registered_model']
            })

    results = []
    for room_name, target_t, video_hint in timestamp_list:
        # Filter by video if hint given
        candidates = [f for f in frames_data if f['model'] != 'none']
        if video_hint:
            candidates = [f for f in candidates if video_hint in f['source_video']]
        
        if not candidates:
            candidates = [f for f in frames_data if f['model'] != 'none']

        # Sort by absolute time difference
        candidates.sort(key=lambda x: abs(x['t_sec'] - target_t))
        best = candidates[0]
        dt = abs(best['t_sec'] - target_t)

        # Copy or save image
        src_img_path = os.path.join(images_dir, best['frame_id'])
        dst_img_name = f"poi_{room_name.lower().replace(' ', '_')}_{best['frame_id']}"
        dst_path = os.path.join(out_dir, dst_img_name)
        if os.path.exists(src_img_path):
            img = cv2.imread(src_img_path)
            if img is not None:
                # Add overlay text with room name and true timestamp
                annotated = img.copy()
                text = f"{room_name} | Frame: {best['frame_id']} | True t={best['t_sec']:.2f}s (delta={dt:.2f}s) | Model: {best['model']}"
                cv2.putText(annotated, text, (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(annotated, text, (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 255), 2, cv2.LINE_AA)
                cv2.imwrite(dst_path, annotated, [cv2.IMWRITE_JPEG_QUALITY, 92])

        results.append({
            'room': room_name,
            'target_t': target_t,
            'matched_frame': best['frame_id'],
            'raw_frame': best['raw_frame'],
            'actual_t': best['t_sec'],
            'delta_sec': dt,
            'model': best['model'],
            'saved_image': dst_path
        })

    return results

if __name__ == '__main__':
    print("POI timestamp mapper initialized and ready.")
