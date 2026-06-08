import asyncio, base64, json, threading, time
import cv2
import numpy as np
from collections import defaultdict, deque
from ultralytics import YOLO
import websockets

# ── Config ────────────────────────────────────────────────────────────────────
VIDEO_PATH   = r"C:\Users\shrin\traffic-dashboard\traffic.mp4"
WS_PORT      = 8765
FRAME_SKIP   = 1
JPEG_QUALITY = 70
CONF_THRESH  = 0.25
IOU_THRESH   = 0.45
RESIZE_W     = 1280

TARGET_CLASSES = {
    0: 'pedestrian',
    1: 'bike',
    2: 'car',
    3: 'bike',
    5: 'bus',
    7: 'truck',
}

COLORS_BGR = {
    'car':        (255, 229, 0),
    'pedestrian': (3, 255, 118),
    'bike':       (255, 109, 0),
    'bus':        (249, 0, 213),
    'truck':      (255, 234, 0),
}

SMOOTH_WINDOW = 5
count_history = {cls: deque(maxlen=SMOOTH_WINDOW)
                 for cls in ['car', 'pedestrian', 'bike', 'bus', 'truck']}

# ── Load Model ────────────────────────────────────────────────────────────────
print("Loading YOLOv8n model...")
model = YOLO(r'C:\Users\shrin\traffic-dashboard\yolov8n.pt')
model.to('cuda')
print("✅ YOLOv8n loaded on GPU")

latest_payload = {}
clients = set()

# ── IoU helper ────────────────────────────────────────────────────────────────
def box_iou(a, b):
    """Calculate IoU between two boxes [x1,y1,x2,y2]."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b

    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)

    inter_w = max(0, inter_x2 - inter_x1)
    inter_h = max(0, inter_y2 - inter_y1)
    inter   = inter_w * inter_h

    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    union  = area_a + area_b - inter

    return inter / union if union > 0 else 0.0

def box_overlap_ratio(small_box, big_box):
    """How much of small_box is inside big_box (0.0 to 1.0)."""
    ax1, ay1, ax2, ay2 = small_box
    bx1, by1, bx2, by2 = big_box

    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)

    inter_w = max(0, inter_x2 - inter_x1)
    inter_h = max(0, inter_y2 - inter_y1)
    inter   = inter_w * inter_h

    area_small = (ax2 - ax1) * (ay2 - ay1)
    return inter / area_small if area_small > 0 else 0.0

# ── Smart detection filter ────────────────────────────────────────────────────
def filter_detections(raw_detections):
    """
    raw_detections: list of dicts with keys: label, conf, box (x1,y1,x2,y2)

    Rules:
    1. If a pedestrian box overlaps >40% with a bike box → it's a rider, 
       remove the pedestrian, keep the bike.
    2. If a pedestrian box overlaps >50% with a car/bus/truck box →
       person inside vehicle, remove pedestrian.
    3. Deduplicate same-class boxes with IoU > 0.6.
    """
    bikes  = [d for d in raw_detections if d['label'] == 'bike']
    peds   = [d for d in raw_detections if d['label'] == 'pedestrian']
    others = [d for d in raw_detections if d['label'] not in ('bike', 'pedestrian')]

    # Rule 1: pedestrian on a bike → remove that pedestrian
    peds_to_remove = set()
    for i, ped in enumerate(peds):
        for bike in bikes:
            overlap = box_overlap_ratio(ped['box'], bike['box'])
            iou     = box_iou(ped['box'], bike['box'])
            if overlap > 0.40 or iou > 0.30:
                peds_to_remove.add(i)
                break

    # Rule 2: pedestrian overlapping a vehicle → remove
    vehicles = [d for d in others if d['label'] in ('car', 'bus', 'truck')]
    for i, ped in enumerate(peds):
        if i in peds_to_remove:
            continue
        for veh in vehicles:
            overlap = box_overlap_ratio(ped['box'], veh['box'])
            if overlap > 0.50:
                peds_to_remove.add(i)
                break

    clean_peds = [p for i, p in enumerate(peds) if i not in peds_to_remove]

    # Rule 3: deduplicate same-class (in case of double detection)
    def dedup(detections):
        keep = []
        used = set()
        for i, d in enumerate(detections):
            if i in used:
                continue
            keep.append(d)
            for j, d2 in enumerate(detections):
                if j <= i or j in used:
                    continue
                if box_iou(d['box'], d2['box']) > 0.60:
                    used.add(j)
        return keep

    final = dedup(bikes) + dedup(clean_peds) + dedup(others)
    return final

# ── Draw enhanced bounding boxes ──────────────────────────────────────────────
def draw_box(frame, x1, y1, x2, y2, label, conf, color):
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

    corner_len = 12
    thickness  = 3
    cv2.line(frame, (x1, y1), (x1 + corner_len, y1), color, thickness)
    cv2.line(frame, (x1, y1), (x1, y1 + corner_len), color, thickness)
    cv2.line(frame, (x2, y1), (x2 - corner_len, y1), color, thickness)
    cv2.line(frame, (x2, y1), (x2, y1 + corner_len), color, thickness)
    cv2.line(frame, (x1, y2), (x1 + corner_len, y2), color, thickness)
    cv2.line(frame, (x1, y2), (x1, y2 - corner_len), color, thickness)
    cv2.line(frame, (x2, y2), (x2 - corner_len, y2), color, thickness)
    cv2.line(frame, (x2, y2), (x2, y2 - corner_len), color, thickness)

    txt = f"{label} {conf:.2f}"
    (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    cv2.rectangle(frame, (x1, y1 - th - 8), (x1 + tw + 6, y1), color, -1)
    cv2.putText(frame, txt, (x1 + 3, y1 - 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)

# ── HUD overlay ───────────────────────────────────────────────────────────────
def draw_hud(frame, counts, fps):
    h, w = frame.shape[:2]

    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, 36), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)

    cv2.putText(frame, "TRAFFIQ | YOLOv8n LIVE",
                (10, 24), cv2.FONT_HERSHEY_SIMPLEX,
                0.6, (0, 229, 255), 1, cv2.LINE_AA)

    cv2.putText(frame, f"FPS: {fps:.1f}",
                (w - 100, 24), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, (118, 255, 3), 1, cv2.LINE_AA)

    overlay2 = frame.copy()
    cv2.rectangle(overlay2, (0, h - 30), (w, h), (0, 0, 0), -1)
    cv2.addWeighted(overlay2, 0.6, frame, 0.4, 0, frame)

    x_pos = 10
    for cls in ['car', 'pedestrian', 'bike', 'bus', 'truck']:
        color = COLORS_BGR.get(cls, (200, 200, 200))
        txt   = f"{cls.upper()}: {counts.get(cls, 0)}"
        cv2.putText(frame, txt, (x_pos, h - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                    color, 1, cv2.LINE_AA)
        x_pos += 200

    return frame

# ── WebSocket handler ─────────────────────────────────────────────────────────
async def handler(ws):
    global clients
    clients.add(ws)
    print(f"✅ Browser connected ({len(clients)} total)")
    try:
        await ws.wait_closed()
    finally:
        clients.discard(ws)

async def broadcast():
    global clients, latest_payload
    while True:
        if clients and latest_payload:
            msg  = json.dumps(latest_payload)
            dead = set()
            for ws in clients.copy():
                try:
                    await ws.send(msg)
                except Exception:
                    dead.add(ws)
            clients -= dead
        await asyncio.sleep(0.030)

# ── Inference thread ──────────────────────────────────────────────────────────
def inference_loop():
    global latest_payload

    cap = cv2.VideoCapture(VIDEO_PATH)
    if not cap.isOpened():
        print(f"❌ Cannot open video: {VIDEO_PATH}")
        return

    print("✅ Video opened successfully!")

    frame_idx   = 0
    fps_timer   = time.time()
    fps_frames  = 0
    current_fps = 0.0

    while True:
        ret, frame = cap.read()
        if not ret:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue

        frame_idx  += 1
        fps_frames += 1

        elapsed = time.time() - fps_timer
        if elapsed >= 1.0:
            current_fps = fps_frames / elapsed
            fps_frames  = 0
            fps_timer   = time.time()

        if frame_idx % FRAME_SKIP != 0:
            continue

        h, w  = frame.shape[:2]
        new_h = int(h * RESIZE_W / w)
        small = cv2.resize(frame, (RESIZE_W, new_h))

        results = model(
            small,
            verbose=False,
            device='cuda',
            conf=CONF_THRESH,
            iou=IOU_THRESH,
        )

        # Collect all raw detections
        raw_detections = []
        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                conf   = float(box.conf[0])
                if cls_id not in TARGET_CLASSES:
                    continue
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                raw_detections.append({
                    'label': TARGET_CLASSES[cls_id],
                    'conf':  conf,
                    'box':   (x1, y1, x2, y2),
                })

        # Apply smart filter
        filtered = filter_detections(raw_detections)

        # Draw boxes and count
        raw_counts = defaultdict(int)
        for det in filtered:
            label = det['label']
            raw_counts[label] += 1
            color = COLORS_BGR.get(label, (200, 200, 200))
            x1, y1, x2, y2 = det['box']
            draw_box(small, x1, y1, x2, y2, label, det['conf'], color)

        # Smooth counts
        smooth_counts = {}
        for cls in ['car', 'pedestrian', 'bike', 'bus', 'truck']:
            raw_counts.setdefault(cls, 0)
            count_history[cls].append(raw_counts[cls])
            smooth_counts[cls] = round(
                sum(count_history[cls]) / len(count_history[cls])
            )

        small = draw_hud(small, smooth_counts, current_fps)

        _, buf = cv2.imencode(
            '.jpg', small,
            [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
        )
        frame_b64 = base64.b64encode(buf).decode('utf-8')

        latest_payload = {
            'frame':  frame_b64,
            'counts': smooth_counts,
            'fps':    round(current_fps, 1),
            'ts':     time.time(),
        }

        if frame_idx % 60 == 0:
            total = sum(smooth_counts.values())
            print(f"[{current_fps:.1f} FPS] Frame {frame_idx} | "
                  f"{smooth_counts} | Total={total}")

# ── Start ─────────────────────────────────────────────────────────────────────
threading.Thread(target=inference_loop, daemon=True).start()
print("✅ Inference thread started")

async def main():
    print(f"🚀 WebSocket server at ws://localhost:{WS_PORT}")
    print("Open http://localhost:3000 in your browser!")
    async with websockets.serve(handler, "0.0.0.0", WS_PORT):
        await broadcast()

asyncio.run(main())