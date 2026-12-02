import json, time
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"])

@app.get("/seats")
def seats():
    try:
        data = json.load(open("status.json"))
        data["age"] = time.time() - data["updated"]
        return data
    except Exception:
        return {"updated": 0, "age": 9999, "seats": {}}