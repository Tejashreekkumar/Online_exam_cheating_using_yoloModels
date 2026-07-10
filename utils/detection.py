import os
import cv2
import time
import threading
import numpy as np
from datetime import datetime

MODEL_PATH = os.path.join('model', 'best.pt')

CHEATING_CLASSES = [
    'person', 'cell phone', 'book', 'laptop', 'notebook', 'paper',
    'phone', 'mobile', 'multiple_persons', 'cheat_sheet', 'smartwatch',
    'earphone', 'tablet'
]

ALERT_CLASSES = {'cell phone', 'phone', 'mobile', 'book', 'notebook',
                 'paper', 'cheat_sheet', 'smartwatch', 'earphone', 'tablet'}

CLASS_COLORS = {
    'person': (0, 255, 0),
    'cell phone': (0, 0, 255),
    'phone': (0, 0, 255),
    'mobile': (0, 0, 255),
    'book': (255, 165, 0),
    'notebook': (255, 165, 0),
    'paper': (255, 200, 0),
    'cheat_sheet': (255, 0, 0),
    'smartwatch': (128, 0, 128),
    'earphone': (255, 20, 147),
    'tablet': (0, 128, 255),
    'laptop': (255, 69, 0),
}

FALLBACK_CLASSES = [
    'person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus', 'train',
    'truck', 'boat', 'traffic light', 'fire hydrant', 'stop sign',
    'parking meter', 'bench', 'bird', 'cat', 'dog', 'horse', 'sheep',
    'cow', 'elephant', 'bear', 'zebra', 'giraffe', 'backpack', 'umbrella',
    'handbag', 'tie', 'suitcase', 'frisbee', 'skis', 'snowboard',
    'sports ball', 'kite', 'baseball bat', 'baseball glove', 'skateboard',
    'surfboard', 'tennis racket', 'bottle', 'wine glass', 'cup', 'fork',
    'knife', 'spoon', 'bowl', 'banana', 'apple', 'sandwich', 'orange',
    'broccoli', 'carrot', 'hot dog', 'pizza', 'donut', 'cake', 'chair',
    'couch', 'potted plant', 'bed', 'dining table', 'toilet', 'tv',
    'laptop', 'mouse', 'remote', 'keyboard', 'cell phone', 'microwave',
    'oven', 'toaster', 'sink', 'refrigerator', 'book', 'clock', 'vase',
    'scissors', 'teddy bear', 'hair drier', 'toothbrush'
]


class DetectionEngine:
    def __init__(self):
        self.model = None
        self.model_loaded = False
        self.use_fallback = False
        self.webcam_cap = None
        self.cctv_cap = None
        self.webcam_running = False
        self.cctv_running = False
        self.lock = threading.Lock()
        self.last_alert_time = 0
        self.alert_cooldown = 3
        self.detection_history = []
        self._load_model()

    def _load_model(self):
        try:
            from ultralytics import YOLO
            if os.path.exists(MODEL_PATH):
                self.model = YOLO(MODEL_PATH)
                self.model_loaded = True
                self.use_fallback = False
                print(f"[DetectionEngine] Loaded custom model: {MODEL_PATH}")
            else:
                self.model = YOLO('yolov8n.pt')
                self.model_loaded = True
                self.use_fallback = True
                print("[DetectionEngine] best.pt not found. Using YOLOv8n as fallback.")
        except ImportError:
            print("[DetectionEngine] ultralytics not installed. Using mock detection.")
            self.model_loaded = False
            self.use_fallback = True
        except Exception as e:
            print(f"[DetectionEngine] Error loading model: {e}. Using mock detection.")
            self.model_loaded = False
            self.use_fallback = True

    def detect_frame(self, frame):
        detections = []
        alert = False
        annotated = frame.copy()

        if self.model_loaded and self.model is not None:
            try:
                # Use low confidence threshold to catch more violations
                results = self.model(frame, verbose=False, conf=0.20)
                person_count = 0

                for result in results:
                    boxes = result.boxes
                    if boxes is None:
                        continue

                    for box in boxes:
                        cls_id = int(box.cls[0])
                        conf = float(box.conf[0])
                        x1, y1, x2, y2 = map(int, box.xyxy[0])

                        if hasattr(result, 'names') and result.names:
                            label = result.names.get(cls_id, f'class_{cls_id}')
                        elif cls_id < len(FALLBACK_CLASSES):
                            label = FALLBACK_CLASSES[cls_id]
                        else:
                            label = f'object_{cls_id}'

                        label_lower = label.lower().strip()

                        if label_lower == 'person':
                            person_count += 1

                        # Broad cheating keyword match
                        CHEAT_KEYWORDS = [
                            'phone', 'mobile', 'cell', 'book', 'notebook',
                            'paper', 'cheat', 'watch', 'earphone', 'tablet',
                            'laptop', 'headphone', 'note', 'sheet', 'document',
                            'text', 'copy', 'screen', 'device'
                        ]
                        is_cheating = any(kw in label_lower for kw in CHEAT_KEYWORDS)

                        # Any non-person detection from the custom model is suspicious
                        if self.use_fallback is False:
                            # Custom model (best.pt) — every detection is a cheating indicator
                            is_cheating = True

                        if is_cheating:
                            alert = True

                        # Choose bounding box color
                        color = CLASS_COLORS.get(label_lower, (0, 255, 255))
                        if is_cheating:
                            color = CLASS_COLORS.get(label_lower, (0, 0, 255))

                        # Draw thick bounding box
                        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 3)

                        # Draw filled label background
                        label_text = f"{label}  {conf * 100:.0f}%"
                        font = cv2.FONT_HERSHEY_SIMPLEX
                        font_scale = 0.58
                        thickness = 2
                        (tw, th), baseline = cv2.getTextSize(label_text, font, font_scale, thickness)
                        bg_y1 = max(y1 - th - 10, 0)
                        cv2.rectangle(annotated, (x1, bg_y1), (x1 + tw + 8, y1), color, -1)
                        cv2.putText(annotated, label_text, (x1 + 4, y1 - 4),
                                    font, font_scale, (0, 0, 0), thickness)

                        detections.append({
                            'label': label,
                            'confidence': round(conf, 3),
                            'bbox': [x1, y1, x2, y2]
                        })

                if person_count > 1:
                    alert = True
                    msg = f"! MULTIPLE PERSONS: {person_count} !"
                    cv2.putText(annotated, msg, (10, 65),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 255), 3)
                    detections.append({
                        'label': f'Multiple Persons ({person_count})',
                        'confidence': 1.0,
                        'bbox': [0, 0, frame.shape[1], frame.shape[0]]
                    })

            except Exception as e:
                print(f"[DetectionEngine] Inference error: {e}")
                annotated, detections, alert = self._mock_detect(frame)
        else:
            annotated, detections, alert = self._mock_detect(frame)

        if alert:
            self._draw_alert_overlay(annotated)

        self._draw_hud(annotated)
        return detections, annotated, alert

    def _mock_detect(self, frame):
        detections = []
        alert = False
        annotated = frame.copy()

        import random
        if random.random() < 0.15:
            h, w = frame.shape[:2]
            objects = [
                ('cell phone', (0, 0, 255)),
                ('book', (255, 165, 0)),
                ('Multiple Persons', (255, 0, 0))
            ]
            obj, color = random.choice(objects)
            x1, y1 = random.randint(50, w//2), random.randint(50, h//2)
            x2, y2 = x1 + random.randint(80, 200), y1 + random.randint(80, 150)
            x2, y2 = min(x2, w-10), min(y2, h-10)
            conf = round(random.uniform(0.65, 0.95), 3)

            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            label_text = f"{obj} {conf:.2f}"
            cv2.putText(annotated, label_text, (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            detections.append({'label': obj, 'confidence': conf, 'bbox': [x1, y1, x2, y2]})
            alert = True

        return annotated, detections, alert

    def _draw_alert_overlay(self, frame):
        overlay = frame.copy()
        h, w = frame.shape[:2]
        cv2.rectangle(overlay, (0, 0), (w, h), (0, 0, 200), -1)
        cv2.addWeighted(overlay, 0.15, frame, 0.85, 0, frame)

        text = "CHEATING DETECTED!"
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(text, font, 1.2, 3)
        tx = (w - tw) // 2
        ty = 45

        cv2.rectangle(frame, (tx - 10, ty - th - 10), (tx + tw + 10, ty + 10), (0, 0, 180), -1)
        cv2.putText(frame, text, (tx, ty), font, 1.2, (255, 50, 50), 3)

    def _draw_hud(self, frame):
        h, w = frame.shape[:2]
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(frame, f"AI PROCTORING SYSTEM | {ts}", (10, h - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 200), 1)
        cv2.putText(frame, "LIVE", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.circle(frame, (55, 18), 8, (0, 0, 255), -1)

        model_label = "YOLOv11 ACTIVE" if (self.model_loaded and not self.use_fallback) else \
                      ("YOLOv8n DEMO" if self.model_loaded else "MOCK DETECT")
        color = (0, 255, 0) if self.model_loaded else (255, 165, 0)
        cv2.putText(frame, model_label, (w - 200, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

    def generate_webcam_frames(self):
        self.webcam_running = True
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            cap = None

        while self.webcam_running:
            if cap and cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    frame = self._create_placeholder_frame("Webcam Feed Lost")
            else:
                frame = self._create_placeholder_frame("Webcam Not Available")

            _, annotated, _ = self.detect_frame(frame)

            _, buffer = cv2.imencode('.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])
            yield buffer.tobytes()
            time.sleep(0.033)

        if cap:
            cap.release()

    def generate_cctv_frames(self):
        self.cctv_running = True

        while self.cctv_running:
            cap = self.cctv_cap
            if cap and cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    frame = self._create_placeholder_frame("CCTV Stream Ended")
                    self.cctv_cap = None
            else:
                frame = self._create_placeholder_frame("No CCTV Source Loaded")

            _, annotated, _ = self.detect_frame(frame)
            _, buffer = cv2.imencode('.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])
            yield buffer.tobytes()
            time.sleep(0.033)

    def _create_placeholder_frame(self, message="No Signal"):
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:] = (20, 20, 30)
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(message, font, 0.9, 2)
        tx = (640 - tw) // 2
        ty = (480 + th) // 2
        cv2.putText(frame, message, (tx, ty), font, 0.9, (0, 200, 200), 2)
        cv2.putText(frame, "AI Proctoring System", (200, 40), font, 0.7, (100, 100, 100), 1)
        self._draw_hud(frame)
        return frame

    def load_video(self, filepath):
        if self.cctv_cap:
            self.cctv_cap.release()
        self.cctv_cap = cv2.VideoCapture(filepath)

    def load_ip_camera(self, url):
        if self.cctv_cap:
            self.cctv_cap.release()
        self.cctv_cap = cv2.VideoCapture(url)

    def stop_webcam(self):
        self.webcam_running = False

    def stop_cctv(self):
        self.cctv_running = False
        if self.cctv_cap:
            self.cctv_cap.release()
            self.cctv_cap = None

    def get_status(self):
        return {
            'model_loaded': self.model_loaded,
            'model_type': 'YOLOv11 (best.pt)' if (self.model_loaded and not self.use_fallback)
                          else ('YOLOv8n (demo)' if self.model_loaded else 'Mock Detection'),
            'webcam_running': self.webcam_running,
            'cctv_running': self.cctv_running,
            'timestamp': datetime.now().isoformat()
        }
