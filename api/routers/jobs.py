from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pathlib import Path
import uuid
import logging
import psycopg2
import importlib.util
import threading
from datetime import datetime, timezone
from typing import Dict
from api.schemas import ImportJobRequest, CleanJobRequest, JobStatusResponse, JobListResponse
from api.db import PG_CONFIG

# Dynamically import import-filesystem.py
import_fs_path = Path(__file__).resolve().parent.parent.parent / "import-filesystem.py"
spec = importlib.util.spec_from_file_location("import_filesystem", import_fs_path)
import_filesystem = importlib.util.module_from_spec(spec)
spec.loader.exec_module(import_filesystem)

# Dynamically import clean-medialib.py
clean_path = Path(__file__).resolve().parent.parent.parent / "clean-medialib.py"
clean_spec = importlib.util.spec_from_file_location("clean_medialib", clean_path)
clean_medialib = importlib.util.module_from_spec(clean_spec)
clean_spec.loader.exec_module(clean_medialib)

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])

logger = logging.getLogger(__name__)

# Global lock to ensure single-worker sequential import execution
import_job_lock = threading.Lock()

# In-memory status tracker for async background jobs
jobs_status: Dict[str, dict] = {}

LOGS_DIR = Path(__file__).resolve().parent.parent.parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)

def run_import_job_task(job_id: str, target_path: str):
    job_log_path = LOGS_DIR / f"job_{job_id}.log"
    
    file_handler = logging.FileHandler(job_log_path)
    file_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s [%(name)s] %(message)s'))
    root_logger = logging.getLogger()
    root_logger.addHandler(file_handler)
    
    # Wait sequentially for lock if another job is currently scanning
    with import_job_lock:
        jobs_status[job_id]["status"] = "running"
        jobs_status[job_id]["detail"] = f"Scanning {target_path}"
        jobs_status[job_id]["log_file"] = str(job_log_path)
        logger.info(f"Job {job_id} started scanning: {target_path}")
        
        try:
            cnx = psycopg2.connect(**PG_CONFIG)
            if Path(target_path).is_file():
                import_filesystem.process_file(cnx, target_path)
            else:
                import_filesystem.read_dir(cnx, target_path)
            cnx.commit()
            cnx.close()
            jobs_status[job_id]["status"] = "completed"
            jobs_status[job_id]["detail"] = f"Import for {target_path} finished successfully."
            logger.info(f"Job {job_id} completed successfully for: {target_path}")
        except Exception as e:
            logger.error(f"Job {job_id} failed for {target_path}. Error: {e}")
            jobs_status[job_id]["status"] = "failed"
            jobs_status[job_id]["detail"] = str(e)
        finally:
            root_logger.removeHandler(file_handler)
            file_handler.close()

def run_clean_job_task(job_id: str, dry_run: bool, prune_orphans: bool):
    job_log_path = LOGS_DIR / f"job_{job_id}.log"
    
    file_handler = logging.FileHandler(job_log_path)
    file_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s [%(name)s] %(message)s'))
    root_logger = logging.getLogger()
    root_logger.addHandler(file_handler)
    
    with import_job_lock:
        jobs_status[job_id]["status"] = "running"
        jobs_status[job_id]["detail"] = f"Cleaning database (dry_run={dry_run}, prune_orphans={prune_orphans})"
        jobs_status[job_id]["log_file"] = str(job_log_path)
        logger.info(f"Clean job {job_id} started (dry_run={dry_run}, prune_orphans={prune_orphans})")
        
        try:
            cnx = psycopg2.connect(**PG_CONFIG)
            res = clean_medialib.scan_and_clean(cnx, dry_run=dry_run, prune_orphans=prune_orphans)
            cnx.close()
            
            jobs_status[job_id]["status"] = "completed"
            summary_msg = f"Clean job finished: {res['missing_songs']} missing songs, {res['orphan_albums']} orphan albums, {res['orphan_artists']} orphan artists identified (dry_run={dry_run})."
            jobs_status[job_id]["detail"] = summary_msg
            logger.info(f"Clean job {job_id} completed: {summary_msg}")
        except Exception as e:
            logger.error(f"Clean job {job_id} failed. Error: {e}")
            jobs_status[job_id]["status"] = "failed"
            jobs_status[job_id]["detail"] = str(e)
        finally:
            root_logger.removeHandler(file_handler)
            file_handler.close()

@router.get("", response_model=JobListResponse)
def list_all_jobs():
    """List all submitted background jobs and their current statuses."""
    items = [
        JobStatusResponse(
            job_id=jid,
            status=info.get("status", "unknown"),
            detail=info.get("detail"),
            created_at=info.get("created_at")
        )
        for jid, info in jobs_status.items()
    ]
    return JobListResponse(items=items, total=len(items))

@router.post("/import", response_model=JobStatusResponse, status_code=status.HTTP_202_ACCEPTED)
def start_import_job(req: ImportJobRequest, background_tasks: BackgroundTasks):
    """Trigger asynchronous scan and import of an audio file or library directory."""
    raw_path = Path(req.path)
    try:
        resolved_path = raw_path.resolve(strict=True)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Path '{req.path}' does not exist or is inaccessible."
        )

    if not (resolved_path.is_dir() or resolved_path.is_file()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Path '{req.path}' is neither a file nor a directory."
        )

    job_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).isoformat()
    
    # Check if a job is currently active
    is_locked = import_job_lock.locked()
    initial_status = "queued" if is_locked else "pending"
    initial_detail = f"Queued waiting for current import job to complete ({resolved_path})" if is_locked else f"Starting import for {resolved_path}"
    
    jobs_status[job_id] = {
        "status": initial_status,
        "detail": initial_detail,
        "created_at": now_iso
    }
    
    background_tasks.add_task(run_import_job_task, job_id, str(resolved_path))
    
    return JobStatusResponse(
        job_id=job_id,
        status=initial_status,
        detail=initial_detail,
        created_at=now_iso
    )

@router.post("/clean", response_model=JobStatusResponse, status_code=status.HTTP_202_ACCEPTED)
def start_clean_job(req: CleanJobRequest, background_tasks: BackgroundTasks):
    """Trigger background database cleaning job (detect/remove missing files & orphans)."""
    job_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).isoformat()
    
    is_locked = import_job_lock.locked()
    initial_status = "queued" if is_locked else "pending"
    mode_str = "DRY-RUN mode" if req.dry_run else "EXECUTE mode"
    initial_detail = f"Queued waiting for active job to finish ({mode_str})" if is_locked else f"Starting database cleanup job ({mode_str})"
    
    jobs_status[job_id] = {
        "status": initial_status,
        "detail": initial_detail,
        "created_at": now_iso
    }
    
    background_tasks.add_task(run_clean_job_task, job_id, req.dry_run, req.prune_orphans)
    
    return JobStatusResponse(
        job_id=job_id,
        status=initial_status,
        detail=initial_detail,
        created_at=now_iso
    )

@router.get("/{job_id}", response_model=JobStatusResponse)
def get_job_status(job_id: str):
    """Fetch status of a background job by ID."""
    if job_id not in jobs_status:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job ID '{job_id}' not found."
        )
    info = jobs_status[job_id]
    return JobStatusResponse(
        job_id=job_id,
        status=info["status"],
        detail=info.get("detail"),
        created_at=info.get("created_at")
    )

@router.get("/{job_id}/logs")
def get_job_logs(job_id: str):
    """Fetch full execution logs for a background job by ID."""
    if job_id not in jobs_status:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job ID '{job_id}' not found."
        )
    job_log_path = LOGS_DIR / f"job_{job_id}.log"
    if not job_log_path.exists():
        return {"job_id": job_id, "logs": "No log output recorded yet."}
        
    return {"job_id": job_id, "logs": job_log_path.read_text(encoding="utf-8")}
