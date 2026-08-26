import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from api.db import init_pool, close_pool
from api.routers import songs, artists, albums, jobs

# Configure persistent file logging
LOGS_DIR = Path(__file__).resolve().parent.parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)
api_log_file = LOGS_DIR / "api.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s [%(name)s] %(message)s',
    handlers=[
        logging.FileHandler(api_log_file),
        logging.StreamHandler()
    ]
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        init_pool()
    except Exception:
        pass
    yield
    # Shutdown
    close_pool()

app = FastAPI(
    title="MediaLib REST API",
    description="REST API wrapper around MediaLib tools, audio processing, and PostgreSQL database.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS Middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(songs.router)
app.include_router(artists.router)
app.include_router(albums.router)
app.include_router(jobs.router)

@app.get("/health", tags=["Health"])
def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "MediaLib REST API"}
