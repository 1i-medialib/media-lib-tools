import asyncio
import logging
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from api.db import init_pool, close_pool
from api.navidrome_sync import clean_once, periodic_sync_loop, run_periodic_loop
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

    stop_event = asyncio.Event()
    bg_tasks = []
    if os.getenv("NAVIDROME_SYNC_ENABLED", "false").lower() in ("1", "true", "yes"):
        db_path = Path(os.getenv("NAVIDROME_DB_PATH", "/navidrome_data/navidrome.db"))
        username = os.getenv("NAVIDROME_USER", "jarnold")
        interval = int(os.getenv("NAVIDROME_SYNC_INTERVAL", "300"))
        bg_tasks.append(
            asyncio.create_task(
                periodic_sync_loop(db_path=db_path, username=username, interval_seconds=interval, stop_event=stop_event)
            )
        )

    if os.getenv("MEDIALIB_CLEAN_ENABLED", "false").lower() in ("1", "true", "yes"):
        clean_interval = int(os.getenv("MEDIALIB_CLEAN_INTERVAL", "86400"))
        clean_dry_run = os.getenv("MEDIALIB_CLEAN_DRY_RUN", "false").lower() in ("1", "true", "yes")
        clean_prune_orphans = os.getenv("MEDIALIB_CLEAN_PRUNE_ORPHANS", "true").lower() in ("1", "true", "yes")
        bg_tasks.append(
            asyncio.create_task(
                run_periodic_loop(
                    f"clean-medialib (dry_run={clean_dry_run}, prune_orphans={clean_prune_orphans})",
                    clean_interval,
                    stop_event,
                    clean_once,
                    clean_dry_run,
                    clean_prune_orphans,
                )
            )
        )

    yield
    # Shutdown
    if bg_tasks:
        stop_event.set()
        done, pending = await asyncio.wait(bg_tasks, timeout=10)
        for task in pending:
            task.cancel()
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
