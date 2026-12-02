import cv2, json, time, os, threading
import numpy as np
from ultralytics import YOLO

WIDTH = 640
DWELL_SECONDS = 5        # 5 for testing, 20-30 for real use
INTERVAL = 1.0           # seconds between sweeps over all cameras
CONF = 0.4
MIN_HEIGHT_FRAC = 0.3    # ignore people shorter than 30% of frame height (too far away)
CAMERA_TIMEOUT = 10      # a camera counts as down if no new frame for this many seconds
SHOW_WINDOWS = True      # False for deployment (stop with Ctrl+C)

model = YOLO("yolov8s.pt")
COLORS = {"free": (0, 200, 0), "pending": (0, 200, 255), "occupied": (0, 0, 255)}
RANK = {"free": 1, "pending": 2, "occupied": 3}

def write_status(data):
    """Write status.json safely. On Windows the swap fails if the API is reading the
    file at that exact moment, so retry briefly and skip this cycle if it still fails."""
    with open("status.tmp", "w") as f:
        json.dump(data, f)
    for _ in range(20):
        try:
            os.replace("status.tmp", "status.json")
            return
        except PermissionError:
            time.sleep(0.05)

class Camera:
    def __init__(self, cfg):
        self.name = cfg["name"]
        self.source = cfg["source"]
        self.seats = json.load(open(cfg["seats"]))   # fractions between 0 and 1
        self.frame = None
        self.last_frame = 0.0
        self.lock = threading.Lock()
        threading.Thread(target=self.reader, daemon=True).start()

    def reader(self):
        is_webcam = isinstance(self.source, int)
        while True:
            cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW) if is_webcam else cv2.VideoCapture(self.source)
            while cap.isOpened():
                ok, f = cap.read()
                if not ok:
                    break
                with self.lock:
                    self.frame = f
                    self.last_frame = time.time()
                if not is_webcam:
                    time.sleep(0.033)          # play video files at normal speed
            cap.release()
            time.sleep(2)                       # reconnect (video files loop)

cameras = [Camera(c) for c in json.load(open("cams.json"))]
all_ids = sorted({sid for cam in cameras for sid in cam.seats})
timer = {(cam.name, sid): 0.0 for cam in cameras for sid in cam.seats}
last = time.time()

while True:
    start = time.time()
    dt, last = start - last, start
    votes = {sid: [] for sid in all_ids}        # what each camera says about each seat

    for cam in cameras:
        with cam.lock:
            frame = None if cam.frame is None else cam.frame.copy()
            fresh = (start - cam.last_frame) < CAMERA_TIMEOUT
        if frame is None or not fresh:          # camera is down: it casts no votes
            for sid in cam.seats:
                timer[(cam.name, sid)] = 0.0
            continue

        h, w = frame.shape[:2]
        frame = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)))
        H, W = frame.shape[:2]
        polys = {k: (np.array(v) * [W, H]).astype(np.int32) for k, v in cam.seats.items()}

        results = model(frame, classes=[0], conf=CONF, verbose=False)
        inside = set()
        for box in results[0].boxes.xyxy:
            x1, y1, x2, y2 = box.tolist()
            if (y2 - y1) < MIN_HEIGHT_FRAC * H:
                continue
            point = (float((x1 + x2) / 2), float(y2 - (y2 - y1) * 0.1))
            cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (255, 150, 0), 1)
            for sid, poly in polys.items():
                if cv2.pointPolygonTest(poly, point, False) >= 0:
                    inside.add(sid)

        for sid, poly in polys.items():
            key = (cam.name, sid)
            if sid in inside:
                timer[key] = min(timer[key] + dt, DWELL_SECONDS * 2)
            else:
                timer[key] = max(timer[key] - dt, 0)

            if timer[key] >= DWELL_SECONDS:
                st = "occupied"
            elif timer[key] > 0:
                st = "pending"
            else:
                st = "free"
            votes[sid].append(st)

            cv2.polylines(frame, [poly], True, COLORS[st], 2)
            cv2.putText(frame, f"{sid}: {st}", tuple(int(v) for v in poly[0]),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLORS[st], 2)

        if SHOW_WINDOWS:
            cv2.imshow(cam.name, frame)

    # merge: occupied beats pending beats free; no working camera means unknown
    seats_out = {sid: (max(v, key=RANK.get) if v else "unknown") for sid, v in votes.items()}
    write_status({"updated": time.time(), "seats": seats_out})

    if SHOW_WINDOWS and cv2.waitKey(1) & 0xFF == ord("q"):
        break
    time.sleep(max(0, INTERVAL - (time.time() - start)))

cv2.destroyAllWindows()