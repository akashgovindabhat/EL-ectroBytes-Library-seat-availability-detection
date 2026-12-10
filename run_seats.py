import cv2, json, time, os, threading, traceback
import numpy as np
from ultralytics import YOLO

WIDTH = 640
DWELL_SECONDS = 5        # 5 for testing, 20-30 for real use
INTERVAL = 1.0           # seconds between detection sweeps over all cameras
CONF = 0.4
MIN_HEIGHT_FRAC = 0.12   # ignore tiny detections (noise) shorter than this fraction of the frame height
SEAT_SCALE = (0.5, 3.0)  # a person only counts for a seat if their box height is 0.5x to 3x that seat's polygon height
                         # (stops distant people behind a seat, and people in front of a far seat, from triggering it)
MIN_OVERLAP = 0.25       # a seat counts as taken when a person's box covers this fraction of its polygon
CAMERA_TIMEOUT = 10      # a camera counts as down if no new frame for this many seconds
SHOW_WINDOWS = True      # live preview windows; False for deployment (stop with Ctrl+C)
PREVIEW_FPS = 25         # smoothness of the preview (detection still runs once per INTERVAL)
DEBUG = True             # blue box = person counted, red box = person ignored, plus a counter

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
        self.frame = None          # newest raw frame
        self.last_frame = 0.0
        self.overlay = None        # newest detection result, drawn on the live preview
        self.lock = threading.Lock()
        threading.Thread(target=self.reader, daemon=True).start()

    def reader(self):
        is_webcam = isinstance(self.source, int)
        is_file = isinstance(self.source, str) and os.path.isfile(self.source)
        while True:
            cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW) if is_webcam else cv2.VideoCapture(self.source)
            while cap.isOpened():
                ok, f = cap.read()
                if not ok:
                    break
                with self.lock:
                    self.frame = f
                    self.last_frame = time.time()
                if is_file:
                    time.sleep(0.033)          # play video files at normal speed
            cap.release()
            time.sleep(2)                       # reconnect (video files loop)


cameras = [Camera(c) for c in json.load(open("cams.json"))]
all_ids = sorted({sid for cam in cameras for sid in cam.seats})
timer = {(cam.name, sid): 0.0 for cam in cameras for sid in cam.seats}
stop = threading.Event()


def detection_loop():
    """Runs in the background: analyses every camera once per INTERVAL and writes status.json."""
    last = time.time()
    while not stop.is_set():
        start = time.time()
        dt, last = start - last, start
        try:
            votes = {sid: [] for sid in all_ids}     # what each camera says about each seat

            for cam in cameras:
                with cam.lock:
                    frame = None if cam.frame is None else cam.frame.copy()
                    fresh = (start - cam.last_frame) < CAMERA_TIMEOUT
                if frame is None or not fresh:       # camera is down: it casts no votes
                    for sid in cam.seats:
                        timer[(cam.name, sid)] = 0.0
                    with cam.lock:
                        cam.overlay = None
                    continue

                h, w = frame.shape[:2]
                frame = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)))
                H, W = frame.shape[:2]
                polys = {k: (np.array(v) * [W, H]).astype(np.int32) for k, v in cam.seats.items()}
                seat_h = {sid: max(int(poly[:, 1].max() - poly[:, 1].min()), 1) for sid, poly in polys.items()}
                masks = {}
                for sid, poly in polys.items():
                    m = np.zeros((H, W), np.uint8)
                    cv2.fillPoly(m, [poly], 1)
                    masks[sid] = (m, int(m.sum()))

                results = model(frame, classes=[0], conf=CONF, verbose=False)
                inside, people = set(), []
                found = kept = 0
                for box in results[0].boxes.xyxy:
                    x1, y1, x2, y2 = [int(v) for v in box.tolist()]
                    found += 1
                    if (y2 - y1) < MIN_HEIGHT_FRAC * H:      # too small / far away: ignored
                        people.append((x1, y1, x2, y2, False))
                        continue
                    kept += 1
                    people.append((x1, y1, x2, y2, True))
                    bx1, by1, bx2, by2 = max(x1, 0), max(y1, 0), min(x2, W), min(y2, H)
                    if bx2 <= bx1 or by2 <= by1:
                        continue
                    for sid, (m, area) in masks.items():
                        ratio = (y2 - y1) / seat_h[sid]
                        if not (SEAT_SCALE[0] <= ratio <= SEAT_SCALE[1]):
                            continue                  # wrong size for this seat: not the person sitting in it
                        if area and m[by1:by2, bx1:bx2].sum() / area >= MIN_OVERLAP:
                            inside.add(sid)

                states = {}
                for sid in polys:
                    key = (cam.name, sid)
                    if sid in inside:
                        timer[key] = min(timer[key] + dt, DWELL_SECONDS * 2)
                    else:
                        timer[key] = max(timer[key] - dt, 0)
                    if timer[key] >= DWELL_SECONDS:
                        states[sid] = "occupied"
                    elif timer[key] > 0:
                        states[sid] = "pending"
                    else:
                        states[sid] = "free"
                    votes[sid].append(states[sid])

                with cam.lock:
                    cam.overlay = {"polys": polys, "states": states, "people": people,
                                   "found": found, "kept": kept}

            # merge: occupied beats pending beats free; no working camera means unknown
            seats_out = {sid: (max(v, key=RANK.get) if v else "unknown") for sid, v in votes.items()}
            write_status({"updated": time.time(), "seats": seats_out})
        except Exception:
            traceback.print_exc()                    # keep running even if one sweep fails

        stop.wait(max(0, INTERVAL - (time.time() - start)))


def draw(cam):
    """Newest raw frame (smooth) with the latest detection result drawn on top."""
    with cam.lock:
        frame = None if cam.frame is None else cam.frame.copy()
        ov = cam.overlay
    if frame is None:
        return None
    h, w = frame.shape[:2]
    frame = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)))
    if ov is None:
        cv2.putText(frame, "waiting for detector / camera offline", (10, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        return frame
    for x1, y1, x2, y2, counted in ov["people"]:
        if counted:
            cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 150, 0), 1)       # blue = counted
        elif DEBUG:
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 1)         # red = ignored
    for sid, poly in ov["polys"].items():
        st = ov["states"][sid]
        cv2.polylines(frame, [poly], True, COLORS[st], 2)
        cv2.putText(frame, f"{sid}: {st}", tuple(int(v) for v in poly[0]),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLORS[st], 2)
    if DEBUG:
        cv2.putText(frame, f"people found {ov['found']}, counted {ov['kept']}", (10, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    return frame


threading.Thread(target=detection_loop, daemon=True).start()

try:
    while True:
        if SHOW_WINDOWS:
            shown = False
            for cam in cameras:
                img = draw(cam)
                if img is not None:
                    cv2.imshow(cam.name, img)
                    shown = True
            if shown:
                if cv2.waitKey(int(1000 / PREVIEW_FPS)) & 0xFF == ord("q"):
                    break
            else:
                time.sleep(0.1)
        else:
            time.sleep(0.5)
except KeyboardInterrupt:
    pass

stop.set()
cv2.destroyAllWindows()