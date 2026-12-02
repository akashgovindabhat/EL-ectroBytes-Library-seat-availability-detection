import cv2, json, sys
import numpy as np

# Usage: python mark_seats.py SOURCE OUT_FILE "IDS"
#   SOURCE   a video file, or 0 for the laptop webcam
#   OUT_FILE e.g. seats_webcam.json
#   IDS      seats to mark in order, e.g. "L3:1-3" or "L3:1-6,L3-9"
source = int(sys.argv[1]) if sys.argv[1].isdigit() else sys.argv[1]
out_file = sys.argv[2]
WIDTH = 640

def parse_ids(arg):
    out = []
    for part in arg.split(","):
        if ":" in part:                       # "L3:1-6" means L3-1 ... L3-6
            prefix, rng = part.split(":")
            a, b = rng.split("-")
            out += [f"{prefix}-{i}" for i in range(int(a), int(b) + 1)]
        else:
            out.append(part)
    return out

ids = parse_ids(sys.argv[3])

cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if isinstance(source, int) else cv2.VideoCapture(source)
frame = None
for _ in range(10):                           # webcams need a few frames to warm up
    ok, f = cap.read()
    if ok:
        frame = f
cap.release()
if frame is None:
    raise SystemExit("Could not read from the source")

h, w = frame.shape[:2]
frame = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)))

seats, current, idx = {}, [], 0

def click(event, x, y, flags, param):
    if event == cv2.EVENT_LBUTTONDOWN:
        current.append([x, y])

cv2.namedWindow("Mark seats")
cv2.setMouseCallback("Mark seats", click)

while True:
    view = frame.copy()
    for name, pts in seats.items():
        cv2.polylines(view, [np.array(pts)], True, (0, 255, 0), 2)
        cv2.putText(view, name, tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    for p in current:
        cv2.circle(view, tuple(p), 4, (0, 0, 255), -1)

    msg = f"Marking {ids[idx]}" if idx < len(ids) else "All seats done - press s"
    cv2.putText(view, msg, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    cv2.putText(view, "n=lock  k=skip seat  z=undo click  s=save  q=quit", (10, view.shape[0] - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    cv2.imshow("Mark seats", view)

    key = cv2.waitKey(20) & 0xFF
    if key == ord("n") and len(current) >= 3 and idx < len(ids):
        seats[ids[idx]] = current.copy()
        current.clear()
        idx += 1
    elif key == ord("k") and idx < len(ids):   # this camera can't see that seat
        current.clear()
        idx += 1
    elif key == ord("z") and current:
        current.pop()
    elif key == ord("s"):
        H, W = frame.shape[:2]
        norm = {k: [[x / W, y / H] for x, y in pts] for k, pts in seats.items()}
        json.dump(norm, open(out_file, "w"))
        break
    elif key == ord("q"):
        break

cv2.destroyAllWindows()