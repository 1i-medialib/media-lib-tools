from fastapi import APIRouter, Depends, HTTPException, Query, status
import psycopg2.extras
from typing import Optional
from api.db import get_db
from api.schemas import ArtistRead, ArtistListResponse
from music.artist import Artist
from utilities.gen import clean_str

router = APIRouter(prefix="/api/v1/artists", tags=["Artists"])

@router.get("", response_model=ArtistListResponse)
def list_artists(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: Optional[str] = Query(None, description="Search term for artist name"),
    db=Depends(get_db)
):
    """List artists with pagination and search filtering."""
    cursor = db.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    where_sql = ""
    params = []
    
    if search:
        where_sql = " WHERE name ILIKE %s"
        params.append(f"%{search}%")
        
    count_stmt = f"SELECT COUNT(*) FROM artist{where_sql}"
    cursor.execute(count_stmt, clean_str(params))
    total = cursor.fetchone()[0]
    
    query_stmt = f"""
        SELECT id, name, rating, otf_rating, navidrome_id, youtube_id as yt_id
        FROM artist
        {where_sql}
        ORDER BY name ASC
        LIMIT %s OFFSET %s
    """
    cursor.execute(query_stmt, clean_str(params + [limit, offset]))
    rows = cursor.fetchall()
    cursor.close()
    
    items = [ArtistRead(**dict(row)) for row in rows]
    return ArtistListResponse(items=items, total=total, limit=limit, offset=offset)

@router.get("/{artist_id}", response_model=ArtistRead)
def get_artist(artist_id: int, db=Depends(get_db)):
    """Fetch artist by ID."""
    artist = Artist(ytmusic=None, dbh=db)
    artist.id = artist_id
    artist.query_artist_by_id()
    
    if not artist.name:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Artist with ID {artist_id} not found.")
        
    return ArtistRead(
        id=artist.id,
        name=artist.name,
        rating=artist.rating,
        otf_rating=artist.otf_rating,
        navidrome_id=artist.navidrome_id,
        yt_id=artist.yt_id
    )
