import asyncio
import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import psycopg2
import psycopg2.extras

from api.db import PG_CONFIG
from api.routers.jobs import clean_medialib, import_filesystem, import_job_lock

logger = logging.getLogger("api.navidrome_sync")

LOGS_DIR = Path(__file__).resolve().parent.parent / "logs"
DEFAULT_STATE_PATH = LOGS_DIR / "navidrome_sync_state.json"

PREFIX_MAP: Dict[str, str] = {
    "dsvid1": os.getenv("NAVIDROME_MUSIC_DIR_1", "/mnt/diskstation1/video1/data/media/music").rstrip("/"),
    "dsvid2": os.getenv("NAVIDROME_MUSIC_DIR_2", "/mnt/diskstation1/video2/data/media/music").rstrip("/"),
    "tnas1-v1": os.getenv("NAVIDROME_MUSIC_DIR_3", "/mnt/tnas1/volume1/public/data/media/music").rstrip("/"),
}


def map_navidrome_path(rel_path: str) -> Optional[str]:
    """Convert a Navidrome relative media_file.path to a host/container absolute path."""
    if "/" not in rel_path:
        return None
    root, rest = rel_path.split("/", 1)
    host_root = PREFIX_MAP.get(root)
    if not host_root:
        return None
    return f"{host_root}/{rest}"


def get_db_mtime_ns(db_path: Path) -> int:
    """Return latest mtime (ns) across navidrome.db and its WAL file."""
    mtime = db_path.stat().st_mtime_ns
    wal_path = Path(f"{db_path}-wal")
    if wal_path.exists():
        mtime = max(mtime, wal_path.stat().st_mtime_ns)
    return mtime


def load_state(state_path: Path) -> dict:
    if not state_path.exists():
        return {}
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Failed to read sync state %s: %s", state_path, exc)
        return {}


def save_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp_path.replace(state_path)


def fetch_changed_tracks(
    db_path: Path,
    username: str,
    last_media_updated_at: Optional[str],
    last_rated_at: Optional[str],
) -> Tuple[List[dict], Optional[str], Optional[str]]:
    """Query Navidrome SQLite (read-only URI) for changed tracks and user ratings."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        user_row = conn.execute(
            "SELECT id FROM user WHERE user_name = ?",
            (username,),
        ).fetchone()
        if not user_row:
            raise ValueError(f"Navidrome user '{username}' not found in {db_path}")
        user_id = user_row["id"]

        query = """
            SELECT mf.id AS navidrome_id,
                   mf.path AS rel_path,
                   a.rating AS rating
              FROM media_file mf
              LEFT JOIN annotation a
                ON a.item_id = mf.id
               AND a.item_type = 'media_file'
               AND a.user_id = ?
             WHERE mf.missing = 0
        """
        params: List[str] = [user_id]
        if last_media_updated_at is not None or last_rated_at is not None:
            clauses = []
            if last_media_updated_at is not None:
                clauses.append("mf.updated_at > ?")
                params.append(last_media_updated_at)
            if last_rated_at is not None:
                clauses.append("a.rated_at > ?")
                params.append(last_rated_at)
            query += " AND (" + " OR ".join(clauses) + ")"

        rows = conn.execute(query, params).fetchall()

        max_row = conn.execute(
            """
            SELECT MAX(mf.updated_at) AS max_media_updated_at,
                   (SELECT MAX(rated_at)
                      FROM annotation
                     WHERE item_type = 'media_file'
                       AND user_id = ?) AS max_rated_at
              FROM media_file mf
             WHERE mf.missing = 0
            """,
            (user_id,),
        ).fetchone()
        max_media = max_row["max_media_updated_at"] if max_row else last_media_updated_at
        max_rated = max_row["max_rated_at"] if max_row else last_rated_at

        return [dict(row) for row in rows], max_media, max_rated
    finally:
        conn.close()


def batch_update_pg(cursor, items: List[dict]) -> Tuple[int, List[str]]:
    """Batch-update navidrome_id and rating in PostgreSQL; return (updated, missing_filenames)."""
    if not items:
        return 0, []

    filenames = [item["filename"] for item in items]
    cursor.execute("SELECT id, filename FROM song WHERE filename = ANY(%s)", (filenames,))
    existing = {row[1]: row[0] for row in cursor.fetchall()}

    missing_filenames: List[str] = []
    updates = []
    for item in items:
        song_id = existing.get(item["filename"])
        if song_id is None:
            missing_filenames.append(item["filename"])
            continue
        updates.append((item["navidrome_id"], item["rating"], song_id))

    if updates:
        psycopg2.extras.execute_batch(
            cursor,
            """
            UPDATE song
               SET navidrome_id = %s,
                   rating = COALESCE(%s, rating)
             WHERE id = %s
            """,
            updates,
            page_size=500,
        )

    return len(updates), missing_filenames


def sync_once(
    db_path: Path,
    username: str,
    state_path: Path = DEFAULT_STATE_PATH,
) -> None:
    """Run one incremental sync pass from Navidrome SQLite into PostgreSQL."""
    if not db_path.exists():
        logger.warning("Navidrome DB not found at %s; skipping sync.", db_path)
        return

    state = load_state(state_path)
    current_mtime_ns = get_db_mtime_ns(db_path)
    if state.get("db_mtime_ns") == current_mtime_ns:
        logger.debug("navidrome.db unchanged; skipping sync.")
        return

    tracks, max_media, max_rated = fetch_changed_tracks(
        db_path=db_path,
        username=username,
        last_media_updated_at=state.get("last_media_updated_at"),
        last_rated_at=state.get("last_rated_at"),
    )

    if not tracks:
        save_state(
            state_path,
            {
                "db_mtime_ns": current_mtime_ns,
                "last_media_updated_at": max_media,
                "last_rated_at": max_rated,
            },
        )
        return

    sync_items: List[dict] = []
    for t in tracks:
        host_path = map_navidrome_path(t["rel_path"])
        if not host_path:
            continue
        sync_items.append(
            {
                "filename": host_path,
                "navidrome_id": t["navidrome_id"],
                "rating": int(t["rating"]) if t["rating"] is not None else None,
            }
        )

    total_updated = 0
    missing_filenames: List[str] = []
    cnx = psycopg2.connect(**PG_CONFIG)
    try:
        with cnx.cursor() as cursor:
            for i in range(0, len(sync_items), 500):
                updated, missing = batch_update_pg(cursor, sync_items[i : i + 500])
                total_updated += updated
                missing_filenames.extend(missing)
        cnx.commit()
    finally:
        cnx.close()

    logger.info(
        "Navidrome sync (%s): updated %d existing song(s), %d missing.",
        username,
        total_updated,
        len(missing_filenames),
    )
    missing_set = set(missing_filenames)
    detail_level = logging.INFO if total_updated <= 25 else logging.DEBUG
    for item in sync_items:
        if item["filename"] not in missing_set:
            logger.log(
                detail_level,
                "Synced song: %s (navidrome_id=%s, rating=%s)",
                item["filename"],
                item["navidrome_id"],
                item["rating"],
            )

    if missing_filenames:
        imported = 0
        with import_job_lock:
            cnx = psycopg2.connect(**PG_CONFIG)
            try:
                for idx, path in enumerate(missing_filenames, start=1):
                    if not Path(path).is_file():
                        logger.debug("Missing file not accessible in container: %s", path)
                        continue
                    try:
                        import_filesystem.process_file(cnx, path)
                        imported += 1
                        if len(missing_filenames) <= 25:
                            logger.info("Imported missing song: %s", path)
                        if idx % 200 == 0:
                            cnx.commit()
                    except Exception as exc:
                        logger.warning("Failed to import %s: %s", path, exc)
                cnx.commit()

                missing_set = set(missing_filenames)
                resync_items = [item for item in sync_items if item["filename"] in missing_set]
                with cnx.cursor() as cursor:
                    reupdated, _ = batch_update_pg(cursor, resync_items)
                cnx.commit()
                logger.info(
                    "Navidrome sync imported %d missing file(s) and updated %d song(s).",
                    imported,
                    reupdated,
                )
            finally:
                cnx.close()

    save_state(
        state_path,
        {
            "db_mtime_ns": current_mtime_ns,
            "last_media_updated_at": max_media,
            "last_rated_at": max_rated,
        },
    )


def clean_once(dry_run: bool = False, prune_orphans: bool = True) -> None:
    """Run one clean_medialib pass under import_job_lock."""
    with import_job_lock:
        cnx = psycopg2.connect(**PG_CONFIG)
        try:
            res = clean_medialib.scan_and_clean(
                cnx,
                dry_run=dry_run,
                prune_orphans=prune_orphans,
            )
            logger.info(
                "Scheduled clean finished (dry_run=%s, prune_orphans=%s): "
                "%d missing songs, %d orphan albums, %d orphan artists.",
                dry_run,
                prune_orphans,
                res["missing_songs"],
                res["orphan_albums"],
                res["orphan_artists"],
            )
        finally:
            cnx.close()


async def run_periodic_loop(
    name: str,
    interval_seconds: int,
    stop_event: asyncio.Event,
    fn,
    *args,
) -> None:
    """Periodically run a blocking callable in a worker thread until stop_event is set."""
    logger.info("Starting periodic %s (interval=%ds).", name, interval_seconds)
    while not stop_event.is_set():
        try:
            await asyncio.to_thread(fn, *args)
        except Exception:
            logger.exception("Error during periodic %s.", name)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            continue
    logger.info("Stopped periodic %s.", name)


async def periodic_sync_loop(
    db_path: Path,
    username: str,
    interval_seconds: int,
    stop_event: asyncio.Event,
) -> None:
    """Periodically run Navidrome sync until stop_event is set."""
    await run_periodic_loop(
        f"Navidrome sync (user={username}, db={db_path})",
        interval_seconds,
        stop_event,
        sync_once,
        db_path,
        username,
    )
