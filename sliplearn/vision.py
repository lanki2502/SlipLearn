"""Laptop-camera vision for SlipLearn.

Uses YOLO11 when the local model weights and ultralytics are available.
Falls back to lightweight contour candidates when they are not.
"""
import threading
import time
from pathlib import Path

try:
    import cv2
except Exception:
    cv2 = None

try:
    from ultralytics import YOLO
except Exception:
    YOLO = None


class VisionSystem:
    def __init__(self, camera_index=0):
        self.camera_index = camera_index
        self.cap = None
        self.latest_frame = None
        self.latest_detections = []
        self.lock = threading.Lock()
        self.running = False
        self.thread = None
        self.camera_error = None
        self.frame_width = 640
        self.frame_height = 360
        self.min_contour_area = 900
        self.frame_count = 0
        self.inference_every = 3
        self.model = None
        self.model_name = "Contour fallback"
        self.model_error = None
        self._load_model()

    def _load_model(self):
        if cv2 is None:
            self.model_error = "OpenCV is unavailable in this cloud runtime. Run the local launcher for camera vision."
            return
        if YOLO is None:
            self.model_error = "Ultralytics is not installed; using contour candidates."
            return
        root = Path(__file__).resolve().parent.parent
        candidates = [root / "yolo11n.pt", root / "yolov11n.pt"]
        for path in candidates:
            if path.exists():
                try:
                    self.model = YOLO(str(path))
                    self.model_name = path.name
                    self.model_error = None
                    return
                except Exception as error:
                    self.model_error = f"Could not load {path.name}: {error}"
        # Ultralytics downloads the official lightweight weights on first use.
        # If the hosted/local environment has no network, keep the contour fallback.
        try:
            self.model = YOLO("yolo11n.pt")
            self.model_name = "YOLO11n (pretrained)"
            self.model_error = None
        except Exception as error:
            self.model = None
            self.model_error = f"YOLO11 weights unavailable: {error}. Using contour candidates."

    def start(self):
        if cv2 is None:
            self.camera_error = "OpenCV is unavailable in this runtime. Use the local Windows launcher for camera access."
            return False
        if self.running:
            return True
        # On Windows, DirectShow is usually more reliable for built-in webcams.
        self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.cap.release()
            self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            self.cap.release()
            self.cap = None
            self.camera_error = "Could not open camera on this host."
            return False
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.frame_width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.frame_height)
        self.cap.set(cv2.CAP_PROP_FPS, 30)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.camera_error = None
        self.running = True
        self.thread = threading.Thread(target=self._camera_loop, daemon=True)
        self.thread.start()
        return True

    def _detect_yolo(self, frame):
        results = self.model.predict(
            source=frame, imgsz=416, conf=0.35, iou=0.45,
            max_det=8, verbose=False, device="cpu"
        )
        detections = []
        result = results[0]
        names = result.names
        if result.boxes is None:
            return detections
        for box in result.boxes:
            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
            confidence = float(box.conf[0])
            class_id = int(box.cls[0])
            label = str(names[class_id])
            detections.append({
                "label": label,
                "confidence": round(confidence, 3),
                "bbox": [x1, y1, x2 - x1, y2 - y1],
                "center_px": [(x1 + x2) // 2, (y1 + y2) // 2],
                "area_px": max(0, (x2 - x1) * (y2 - y1)),
            })
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 220, 80), 2)
            cv2.putText(
                frame, f"{label} {confidence:.0%}",
                (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, (0, 220, 80), 2
            )
        return detections

    def detect_frame(self, frame):
        """Return semantic YOLO detections when available, otherwise shape candidates."""
        if cv2 is None:
            self.model_error = "OpenCV is unavailable; camera detection is disabled in this runtime."
            return []
        if self.model is not None:
            try:
                return self._detect_yolo(frame)
            except Exception as error:
                self.model_error = f"YOLO inference error: {error}"
        return self._detect_contours(frame)

    def _detect_contours(self, frame):
        small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 60, 160)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detections = []
        sx, sy = self.frame_width / 320, self.frame_height / 180
        for contour in sorted(contours, key=cv2.contourArea, reverse=True):
            if cv2.contourArea(contour) < 250:
                continue
            x, y, w, h = cv2.boundingRect(contour)
            x, y, w, h = int(x*sx), int(y*sy), int(w*sx), int(h*sy)
            if w < 18 or h < 18:
                continue
            detections.append({
                "label": "object candidate", "confidence": None,
                "bbox": [x, y, w, h],
                "center_px": [x + w//2, y + h//2],
                "area_px": w*h,
            })
            cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 220, 80), 2)
            cv2.putText(frame, "candidate", (x, max(20, y-8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 80), 2)
            if len(detections) >= 5:
                break
        return detections

    def _camera_loop(self):
        last_detections = []
        last_inference = 0.0
        while self.running:
            try:
                if self.cap is None:
                    break
                ok, frame = self.cap.read()
                if not ok:
                    self.camera_error = "Camera frame unavailable."
                    time.sleep(0.03)
                    continue
                frame = cv2.resize(frame, (self.frame_width, self.frame_height),
                                   interpolation=cv2.INTER_AREA)
                self.frame_count += 1
                now = time.monotonic()
                if self.frame_count == 1 or self.frame_count % self.inference_every == 0:
                    if self.model is not None:
                        try:
                            last_detections = self._detect_yolo(frame)
                            self.model_error = None
                        except Exception as error:
                            self.model_error = f"YOLO inference error: {error}"
                            last_detections = self._detect_contours(frame)
                    else:
                        last_detections = self._detect_contours(frame)
                    last_inference = now
                else:
                    # Keep boxes visible between inference frames without rerunning the model.
                    for item in last_detections:
                        x, y, w, h = item["bbox"]
                        cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 220, 80), 2)
                        label = item["label"]
                        conf = item.get("confidence")
                        text = f"{label} {conf:.0%}" if conf is not None else label
                        cv2.putText(frame, text, (x, max(20, y-8)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 80), 2)
                with self.lock:
                    self.latest_frame = frame
                    self.latest_detections = list(last_detections)
                self.camera_error = None
            except Exception as error:
                self.camera_error = str(error)
                time.sleep(0.05)

    def read(self):
        with self.lock:
            if self.latest_frame is None:
                return None, []
            return self.latest_frame.copy(), list(self.latest_detections)

    def stop(self):
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=2)
            self.thread = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        with self.lock:
            self.latest_frame = None
            self.latest_detections = []
