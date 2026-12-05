from fastapi import APIRouter, Depends, HTTPException, Query, status
import psycopg2.extras
from typing import Optional
from api.db import get_db
from api.schemas import (
    SongRead,
    SongUpdate,
    SongListResponse,
    SongBatchSyncRequest,
    SongBatchSyncResponse,
)
from music.song import Song
from utilities.gen import clean_str

router = APIRouter(prefix="/api/v1/songs", tags=["Songs"])

@router.get("", response_model=SongListResponse)
def list_songs(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: Optional[str] = Query(None, description="Search term for song title or filename"),
    filename: Optional[str] = Query(None, description="Exact match for song filename"),
    navidrome_id: Optional[str] = Query(None, description="Exact match for Navidrome ID"),
    artist_id: Optional[int] = Query(None),
    album_id: Optional[int] = Query(None),
    db=Depends(get_db)
):
    """List songs with pagination, search, and optional exact/foreign-key filters."""
    cursor = db.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    where_clauses = []
    params = []
    
    if search:
        where_clauses.append("(s.title ILIKE %s OR s.filename ILIKE %s)")
        search_pattern = f"%{search}%"
        params.extend([search_pattern, search_pattern])

    if filename is not None:
        where_clauses.append("s.filename = %s")
        params.append(filename)

    if navidrome_id is not None:
        where_clauses.append("s.navidrome_id = %s")
        params.append(navidrome_id)
        
    if artist_id is not None:
        where_clauses.append("s.artist_id = %s")
        params.append(artist_id)
        
    if album_id is not None:
        where_clauses.append("s.album_id = %s")
        params.append(album_id)
        
    where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    
    count_stmt = f"SELECT COUNT(*) FROM song s{where_sql}"
    cursor.execute(count_stmt, clean_str(params))
    total = cursor.fetchone()[0]
    
    query_stmt = f"""
        SELECT id, title, filename, rating, score, year as release_year, release_date,
               track_number, comment, duration, artist_id, album_id, media_type_id,
               navidrome_id, youtube_id as yt_id
        FROM song s
        {where_sql}
        ORDER BY id DESC
        LIMIT %s OFFSET %s
    """
    cursor.execute(query_stmt, clean_str(params + [limit, offset]))
    rows = cursor.fetchall()
    cursor.close()
    
    items = [SongRead(**dict(row)) for row in rows]
    return SongListResponse(items=items, total=total, limit=limit, offset=offset)

@router.get("/{song_id}", response_model=SongRead)
def get_song(song_id: int, db=Depends(get_db)):
    """Fetch a single song by ID."""
    song = Song(ytmusic=None, dbh=db)
    song.id = song_id
    song.query_song_by_id()
    
    if not song.title and not song.filename:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Song with ID {song_id} not found.")
        
    return SongRead(
        id=song.id,
        title=song.title,
        filename=song.filename,
        rating=song.rating,
        score=song.score,
        release_year=song.release_year,
        release_date=song.release_date,
        track_number=song.track_number,
        comment=song.comment,
        duration=song.duration,
        artist_id=song.artist_id,
        album_id=song.album_id,
        media_type_id=song.media_type_id,
        navidrome_id=song.navidrome_id,
        yt_id=song.yt_id
    )

@router.put("/{song_id}", response_model=SongRead)
def update_song(song_id: int, data: SongUpdate, db=Depends(get_db)):
    """Update song attributes (e.g. rating, title, comment, year, track number)."""
    song = Song(ytmusic=None, dbh=db)
    song.id = song_id
    song.query_song_by_id()
    
    if not song.title and not song.filename:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Song with ID {song_id} not found.")
        
    if data.title is not None:
        song.title = data.title
    if data.rating is not None:
        song.rating = data.rating
    if data.comment is not None:
        song.comment = data.comment
    if data.release_year is not None:
        song.release_year = data.release_year
    if data.track_number is not None:
        song.track_number = data.track_number
    if data.navidrome_id is not None:
        song.navidrome_id = data.navidrome_id
        
    song.update_db()
    db.commit()
    
    return get_song(song_id, db=db)

@router.post("/batch-sync", response_model=SongBatchSyncResponse)
def batch_sync_songs(req: SongBatchSyncRequest, db=Depends(get_db)):
    """Batch-update navidrome_id and rating by exact filename, returning any missing filenames."""
    if not req.items:
        return SongBatchSyncResponse(updated=0, missing_filenames=[])

    cursor = db.cursor()
    filenames = [item.filename for item in req.items]
    cursor.execute("SELECT id, filename FROM song WHERE filename = ANY(%s)", (filenames,))
    existing = {row[1]: row[0] for row in cursor.fetchall()}

    missing_filenames = []
    updates = []
    for item in req.items:
        song_id = existing.get(item.filename)
        if song_id is None:
            missing_filenames.append(item.filename)
            continue
        updates.append((item.navidrome_id, item.rating, song_id))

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
        db.commit()

    cursor.close()
    return SongBatchSyncResponse(updated=len(updates), missing_filenames=missing_filenames)

@router.delete("/{song_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_song(song_id: int, db=Depends(get_db)):
    """Delete a song by ID."""
    cursor = db.cursor()
    cursor.execute("SELECT id FROM song WHERE id = %s", (song_id,))
    if cursor.rowcount == 0:
        cursor.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Song with ID {song_id} not found.")
        
    cursor.execute("DELETE FROM song WHERE id = %s", (song_id,))
    db.commit()
    cursor.close()
    return None
