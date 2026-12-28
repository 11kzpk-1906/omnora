from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="OMNORA API",
    description="Local-first project intelligence platform",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {
        "status": "healthy",
        "application": "OMNORA",
        "mode": "local",
    }


@app.get("/api/dashboard")
def dashboard() -> dict[str, str | int]:
    return {
        "projects": 0,
        "diagnostics": 0,
        "issues": 0,
        "system_status": "ready",
    }