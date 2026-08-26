from fastapi import APIRouter, Depends, HTTPException, Query, status
import psycopg2.extras
from typing import Optional
from api.db import get_db
from api.schemas import AlbumRead, AlbumListResponse
from music.album import Album
from utilities.gen import clean_str

router = APIRouter(prefix="/api/v1/albums", tags=["Albums"])

@router.get("", response_model=AlbumListResponse)
def list_albums(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: Optional[str] = Query(None, description="Search term for album name"),
    artist_id: Optional[int] = Query(None),
    db=Depends(get_db)
):
    """List albums with pagination and filtering."""
    cursor = db.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    where_clauses = []
    params = []
    
    if search:
        where_clauses.append("name ILIKE %s")
        params.append(f"%{search}%")
        
    if artist_id is not None:
        where_clauses.append("artist_id = %s")
        params.append(artist_id)
        
    where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    
    count_stmt = f"SELECT COUNT(*) FROM album{where_sql}"
    cursor.execute(count_stmt, clean_str(params))
    total = cursor.fetchone()[0]
    
    query_stmt = f"""
        SELECT id, name, artist_id, release_date, release_year, number_of_disks,
               track_count, rating, navidrome_id, youtube_id as yt_id
        FROM album
        {where_sql}
        ORDER BY name ASC
        LIMIT %s OFFSET %s
    """
    cursor.execute(query_stmt, clean_str(params + [limit, offset]))
    rows = cursor.fetchall()
    cursor.close()
    
    items = [AlbumRead(**dict(row)) for row in rows]
    return AlbumListResponse(items=items, total=total, limit=limit, offset=offset)

@router.get("/{album_id}", response_model=AlbumRead)
def get_album(album_id: int, db=Depends(get_db)):
    """Fetch album by ID."""
    album = Album(ytmusic=None, dbh=db)
    album.id = album_id
    album.query_album_by_id()
    
    if not album.name:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Album with ID {album_id} not found.")
        
    return AlbumRead(
        id=album.id,
        name=album.name,
        artist_id=album.artist_id,
        release_date=album.release_date,
        release_year=album.release_year,
        number_of_disks=album.number_of_disks,
        track_count=album.track_count,
        rating=album.rating,
        navidrome_id=album.navidrome_id,
        yt_id=album.yt_id
    )
