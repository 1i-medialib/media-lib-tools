from pydantic import BaseModel, Field
from typing import Optional, List, Union
from datetime import date

class SongRead(BaseModel):
    id: Optional[int] = None
    title: Optional[str] = None
    filename: Optional[str] = None
    rating: Optional[float] = 0.0
    score: Optional[int] = 0
    release_year: Optional[Union[str, int]] = None
    release_date: Optional[Union[str, date]] = None
    track_number: Optional[Union[str, int]] = None
    comment: Optional[str] = None
    duration: Optional[float] = None
    artist_id: Optional[int] = None
    album_id: Optional[int] = None
    media_type_id: Optional[int] = None
    navidrome_id: Optional[str] = None
    yt_id: Optional[str] = None

class SongUpdate(BaseModel):
    title: Optional[str] = None
    rating: Optional[float] = None
    comment: Optional[str] = None
    release_year: Optional[Union[str, int]] = None
    track_number: Optional[Union[str, int]] = None
    navidrome_id: Optional[str] = None

class SongSyncItem(BaseModel):
    filename: str
    navidrome_id: str
    rating: Optional[float] = None

class SongBatchSyncRequest(BaseModel):
    items: List[SongSyncItem]

class SongBatchSyncResponse(BaseModel):
    updated: int
    missing_filenames: List[str]

class SongListResponse(BaseModel):
    items: List[SongRead]
    total: int
    limit: int
    offset: int

class ArtistRead(BaseModel):
    id: Optional[int] = None
    name: Optional[str] = None
    rating: Optional[float] = None
    otf_rating: Optional[float] = None
    navidrome_id: Optional[str] = None
    yt_id: Optional[str] = None

class ArtistListResponse(BaseModel):
    items: List[ArtistRead]
    total: int
    limit: int
    offset: int

class AlbumRead(BaseModel):
    id: Optional[int] = None
    name: Optional[str] = None
    artist_id: Optional[int] = None
    release_date: Optional[Union[str, date]] = None
    release_year: Optional[Union[str, int]] = None
    number_of_disks: Optional[int] = 0
    track_count: Optional[int] = 0
    rating: Optional[float] = 0.0
    navidrome_id: Optional[str] = None
    yt_id: Optional[str] = None

class AlbumListResponse(BaseModel):
    items: List[AlbumRead]
    total: int
    limit: int
    offset: int

class ImportJobRequest(BaseModel):
    path: str = Field(..., description="Absolute file or directory path to scan and import audio files.")

class CleanJobRequest(BaseModel):
    dry_run: bool = Field(True, description="Dry-run safety mode (default True). Set to False to execute actual deletions.")
    prune_orphans: bool = Field(False, description="Also prune orphaned album and artist records with no tracks.")

class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    detail: Optional[str] = None
    created_at: Optional[str] = None

class JobListResponse(BaseModel):
    items: List[JobStatusResponse]
    total: int
