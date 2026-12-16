from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import json, pathlib

app = FastAPI(title="Concordia Zero-Float Resource API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
MANIFEST = pathlib.Path(__file__).resolve().parent.parent / "SESSION_MANIFEST.json"

@app.get("/api/v1/health")
def health():
    data = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    return {"status": "EXACT_ZERO_FLOAT", "file_count": len(data.get("files", {})), "root_sha512": data.get("root_sha512", "")}
