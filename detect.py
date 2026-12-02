from ultralytics import YOLO

model = YOLO("yolov8s.pt")  # downloads automatically on first run
results = model(source="testvideo.mp4", show = True, save = True, conf = 0.3, classes=[0, 24, 63, 67, 73, 56] )
#0 = person, 24 = backpack, 63 = laptop, 67 = cell phone, 73 = book, 56 = chair

for box in results[0].boxes:
    label = model.names[int(box.cls)]
    conf = float(box.conf)
    print(label, round(conf, 2), box.xyxy[0].tolist())


results[0].save("output.jpg")