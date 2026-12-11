"""AIoT 디바이스(라즈베리파이 5): 도로별 차량 대수를 세어 1초마다 &Cube로 전송한다."""
import urllib.request
import numpy as np
import time
import json
import socket
import threading
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from config import STREAM_URL, TAS_HOST, TAS_PORT

SEND_INTERVAL = 1.0


class LatestCamera:
    def __init__(self, url):
        self.url = url
        self.frame = None
        self.running = True
        self.lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while self.running:
            try:
                stream = urllib.request.urlopen(self.url, timeout=5)
                buf = b""
                while self.running:
                    buf += stream.read(16384)
                    a = buf.find(bytes([255, 216]))
                    b = buf.find(bytes([255, 217]), a + 2) if a != -1 else -1
                    if a != -1 and b != -1:
                        while True:
                            na = buf.find(bytes([255, 216]), b + 2)
                            nb = buf.find(bytes([255, 217]), na + 2) if na != -1 else -1
                            if na != -1 and nb != -1:
                                a, b = na, nb
                            else:
                                break
                        jpg = buf[a:b + 2]
                        buf = buf[b + 2:]
                        img = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
                        if img is not None:
                            with self.lock:
                                self.frame = img
            except Exception:
                time.sleep(0.5)

    def read(self):
        with self.lock:
            return None if self.frame is None else self.frame.copy()

    def stop(self):
        self.running = False


upload_client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
upload_client.connect((TAS_HOST, TAS_PORT))
print("TAS 소켓 연결 성공!")


def send_cin(cnt, msg_dict):
    cin = {"ctname": cnt, "con": msg_dict}
    data = (json.dumps(cin) + "<EOF>").encode("utf-8")
    upload_client.sendall(data)
    print(f"[SEND -> {cnt}] {msg_dict}")


base_options = python.BaseOptions(model_asset_path="efficientdet_lite2.tflite")
options = vision.ObjectDetectorOptions(
    base_options=base_options,
    score_threshold=0.25,
    category_allowlist=["car", "truck", "bus"]
)
detector = vision.ObjectDetector.create_from_options(options)

cam = LatestCamera(STREAM_URL)
last_infer = 0.0
last_send = 0.0
last_detections = []

try:
    while True:
        frame = cam.read()
        if frame is None:
            time.sleep(0.05)
            continue

        frame = cv2.resize(frame, (640, 480))
        h, w, _ = frame.shape
        ax1, ax2 = int(w * 0.40), int(w * 0.60)
        hy = int(h * 0.35)
        cv2.line(frame, (ax1, 0), (ax1, h), (255, 200, 0), 2)
        cv2.line(frame, (ax2, 0), (ax2, h), (255, 200, 0), 2)
        cv2.line(frame, (0, hy), (w, hy), (200, 200, 200), 1)

        now = time.time()
        if now - last_infer >= 0.35:
            last_infer = now
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            last_detections = detector.detect(mp_image).detections

        a1, a2, b1, b2 = 0, 0, 0, 0
        for det in last_detections:
            b = det.bounding_box
            cx = b.origin_x + b.width // 2
            cy = b.origin_y + b.height // 2
            score = det.categories[0].score
            name = det.categories[0].category_name

            if ax1 <= cx <= ax2:
                color = (255, 180, 0)
                if cy < hy:
                    road, a1 = "A1", a1 + 1
                else:
                    road, a2 = "A2", a2 + 1
            else:
                color = (0, 220, 0)
                if cx < ax1:
                    road, b1 = "B1", b1 + 1
                else:
                    road, b2 = "B2", b2 + 1

            cv2.rectangle(frame, (b.origin_x, b.origin_y), (b.origin_x + b.width, b.origin_y + b.height), color, 2)
            cv2.putText(frame, f"{road}:{name} {score:.2f}", (b.origin_x, max(20, b.origin_y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

        count_A = a1 + a2
        count_B = b1 + b2

        if now - last_send >= SEND_INTERVAL:
            last_send = now
            payload = {
                "A": count_A, "B": count_B,
                "A1": a1, "A2": a2, "B1": b1, "B2": b2,
                "time": time.strftime("%H:%M:%S")
            }
            send_cin("traffic", payload)

        cv2.putText(frame, f"A:{count_A}({a1},{a2}) | B:{count_B}({b1},{b2})", (15, 35),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 255), 2)
        cv2.imshow("Traffic AIoT Device", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
finally:
    cam.stop()
    upload_client.close()
    cv2.destroyAllWindows()
