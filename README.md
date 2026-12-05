# Playing around with YouTube Music API

[Docs](https://ytmusicapi.readthedocs.io/en/stable/setup/index.html)
[Repo]()


## setup

unbuntu
```
python3 -m pip install --user --upgrade pip
python3 -m venv env
source env/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Windows
```
python3.exe -m pip install --upgrade pip
python3 -m venv env
.\env\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

## Connection setup

```
pip install ytmusicapi
ytmusicapi oauth

```


```
accept: */*
accept-encoding: gzip, deflate, br
accept-language: en-US,en;q=0.9,fr;q=0.8
authorization: SAPISIDHASH <REDACTED>
content-length: 709
content-type: application/json
cookie: <REDACTED>
origin: https://music.youtube.com
referer: https://music.youtube.com/library/songs
sec-ch-ua: "Google Chrome";v="89", "Chromium";v="89", ";Not A Brand";v="99"
sec-ch-ua-mobile: ?0
sec-fetch-dest: empty
sec-fetch-mode: cors
sec-fetch-site: same-origin
user-agent: Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/89.0.4389.82 Safari/537.36
x-client-data: <REDACTED>
Decoded:
message ClientVariations {
  // Active client experiment variation IDs.
  repeated int32 variation_id = [3300118, 3300131, 3313321, 3318776, 3322022, 3329606, 3329635, 3329705];
}
x-goog-authuser: 0
x-goog-pageid: undefined
x-goog-visitor-id: <REDACTED>
x-origin: https://music.youtube.com
x-youtube-ad-signals: dt=1615377142893&flash=0&frm&u_tz=-360&u_his=3&u_java&u_h=1080&u_w=1920&u_ah=1055&u_aw=1920&u_cd=24&u_nplug=3&u_nmime=4&bc=31&bih=601&biw=1250&brdim=0%2C0%2C0%2C0%2C1920%2C0%2C1270%2C1055%2C1262%2C601&vis=1&wgl=true&ca_type=image&bid=ANyPxKoZl9Bu1YMssOOValDwCkrThbDRdVSvDdjCGk70tCKV1MP2i-x1D5zm4YmctxQwQDdNP9zCvIeXacyKARLXMmwc5_5vVQ
x-youtube-client-name: 67
x-youtube-client-version: 0.1
x-youtube-device: cbr=Chrome&cbrver=89.0.4389.82&ceng=WebKit&cengver=537.36&cos=X11&cplatform=DESKTOP
x-youtube-identity-token: <REDACTED>
x-youtube-page-cl: 360656655
x-youtube-page-label: youtube.music.web.client_20210303_00_RC00
x-youtube-time-zone: America/Chicago
x-youtube-utc-offset: -360
```


## Tools & Scripts

### Import Filesystem Music (`import-filesystem.py`)

`import-filesystem.py` recursively scans a local directory for audio files and inserts or updates their metadata in the `medialib` PostgreSQL database. It also resolves Navidrome IDs for songs, albums, and artists into the database.

#### Usage

```bash
python import-filesystem.py --path /path/to/music/library [--verbose]
```

#### Command Line Options

- `-p`, `--path`: Path to the local music library directory to scan and import.
- `-v`, `--verbose`: Enable debug-level log output.

#### Features & Behavior

- **PostgreSQL Integration**: Connects to the `medialib` PostgreSQL database (`medialib_app` user).
- **Directory Recursion**: Recursively reads media files while ignoring hidden files (starting with `.`) and Synology `@eaDir` resource forks.
- **Metadata Processing**: Instantiates `Song` objects (`music.song.Song`) to parse metadata and save records to the database.
- **Error Handling**: Gracefully handles ignorable non-audio files (`FileTypeIgnore`), unsupported file formats (`UnhandledFileType`), and missing files (`SongNotFound`).

---

### Import Filesystem Photos (`import-filesystem-photos.py`)

`import-filesystem-photos.py` recursively scans a directory path for photo/video files (`.jpg`, `.mov`), calculates SHA-1 checksums, and verifies asset existence against an Immich server API (`https://photos.fargue.net/api/search/metadata`).

#### Usage

```bash
python import-filesystem-photos.py --path /path/to/photo/library [--verbose]
```

#### Command Line Options

- `-p`, `--path`: **(Required)** Path to the photo/video directory to scan.
- `-v`, `--verbose`: Enable debug logging.

#### Features & Behavior

- **Checksum Calculation**: Computes Base64-encoded SHA-1 digests for files.
- **Immich API Query**: Sends SHA-1 checksums to Immich to locate matching photo assets.
- **Filtering**: Ignores `.db` files and Synology `@eaDir` directories, while flagging unsupported file formats.

---

### Import YouTube Playlists (`import-youtube-playlists.py`)

`import-youtube-playlists.py` connects to YouTube Music using authenticated header credentials (`headers_auth.json`) and syncs user library playlists into the `medialib` PostgreSQL database.

#### Usage

```bash
python import-youtube-playlists.py [--playlist PLAYLIST_NAME] [--verbose]
```

#### Command Line Options

- `-p`, `--playlist`: Optional playlist title or substring filter.
- `-v`, `--verbose`: Enable debug logging.

#### Features & Behavior

- **YTMusic API**: Uses `ytmusicapi` initialized with `headers_auth.json`.
- **Database Import**: Saves playlist entries into PostgreSQL via the `music.playlist.Playlist` model.

---

### Navidrome Annotation Inspector (`navidrome-update-from-medialib.py`)

`navidrome-update-from-medialib.py` connects to the local Navidrome SQLite database (`navidrome.db`) in read-only mode to fetch and inspect user annotations (ratings, starred tracks, timestamps) joined with file paths.

#### Usage

```bash
python navidrome-update-from-medialib.py [--verbose]
```

#### Command Line Options

- `-v`, `--verbose`: Enable debug logging (logs full record dictionaries).

#### Features & Behavior

- **Read-Only SQLite Access**: Connects using SQLite `mode=ro` URI to prevent database lockups or modifications.
- **Annotation Inspection**: Joins `annotation`, `user`, and `media_file` tables to output track metadata, user ratings, and filesystem paths.

---

### Set Plex Rating (`set-plex-rating.py`)

`set-plex-rating.py` reads embedded FMPS (File Media Player Spec) rating metadata from audio files (MP3 `TXXX:FMPS_Rating`, FLAC, OGG) using Mutagen and writes corresponding user ratings to the Plex Media Server SQLite database (`com.plexapp.plugins.library.db`).

#### Usage

```bash
python set-plex-rating.py
```

#### Features & Behavior

- **Plex SQLite Integration**: Direct interaction with Plex database `metadata_item_settings` table.
- **Mutagen Tag Extraction**: Extracts embedded ratings from MP3 (`TXXX`), FLAC, and OGG Vorbis tags.
- **Rating Normalization**: Converts fractional ratings (0.1–1.0) to Plex rating scale (1–10).

---

### Write Tag Ratings to Navidrome (`write-tag-ratings-to-navidrome.py`)

`write-tag-ratings-to-navidrome.py` iterates over artists, albums, and tracks in the `medialib` PostgreSQL database and populates missing Navidrome IDs using the Navidrome helper utility.

#### Usage

```bash
python write-tag-ratings-to-navidrome.py [--verbose]
```

#### Command Line Options

- `-v`, `--verbose`: Enable debug logging.

#### Features & Behavior

- **PostgreSQL Server-Side Cursor**: Batches artist records (FETCH 100) to optimize memory usage.
- **Navidrome Sync**: Calls `Navidrome` utility functions to update missing artist, album, and song references in Navidrome.

---

### Clean Medialib Database (`clean-medialib.py`)

`clean-medialib.py` scans the `medialib` PostgreSQL database for track entries whose underlying media files no longer exist on disk, and optionally removes missing entries along with orphaned album/artist records.

#### Usage

```bash
# Dry-run mode (default, non-destructive preview)
python clean-medialib.py [--prune-orphans] [--verbose]

# Execute mode (deletes missing records)
python clean-medialib.py --execute [--prune-orphans] [--verbose]
```

#### Command Line Options

- `-e`, `--execute`: Execute database deletion (defaults to dry-run mode for safety).
- `--prune-orphans`: Remove orphaned album and artist records that no longer have tracks.
- `-v`, `--verbose`: Enable debug-level logging.

---

### Navidrome Artist Playlist (`navidrome-artist-playlist.py`)

*Note: This script is currently an empty placeholder file (0 bytes).*


---

## Core Modules & Packages

### `music` Package (`music/`)

- **[song.py](file:///srv/project/media-lib/media-lib-tools/music/song.py)**: `Song` object model for parsing audio tags, resolving Navidrome/YTMusic track IDs, and DB persistence.
- **[album.py](file:///srv/project/media-lib/media-lib-tools/music/album.py)**: `Album` object model for album metadata, release year, and artwork DB records.
- **[artist.py](file:///srv/project/media-lib/media-lib-tools/music/artist.py)**: `Artist` object model for artist info and DB persistence.
- **[playlist.py](file:///srv/project/media-lib/media-lib-tools/music/playlist.py)**: `Playlist` object model for YouTube Music and local library playlists.

### `utilities` Package (`utilities/`)

- **[navidrome.py](file:///srv/project/media-lib/media-lib-tools/utilities/navidrome.py)**: `Navidrome` client/database helper class for matching and updating artist, album, and track IDs.
- **[exceptions.py](file:///srv/project/media-lib/media-lib-tools/utilities/exceptions.py)**: Custom exceptions (`FileTypeIgnore`, `UnhandledFileType`, `SongNotFound`, `PictureNotFound`, `FatalError`, etc.).
- **[gen.py](file:///srv/project/media-lib/media-lib-tools/utilities/gen.py)**: General utility functions (string cleaning, hashing).
- **[logging.py](file:///srv/project/media-lib/media-lib-tools/utilities/logging.py)**: Logging configuration setup.

---

## REST API Server (`api/`)

A high-performance **FastAPI** REST API layer providing database connection pooling, CRUD operations, and sequential background job processing for media library imports and database cleanup.

### Starting the API Server

#### Option A: Docker Compose (Recommended)

Run via `make`:
```bash
make docker-up
```

Or directly via `docker compose`:
```bash
docker compose up -d
```

To tail container logs:
```bash
make docker-logs
```

To stop the container service:
```bash
make docker-down
```

#### Option B: Local Execution

Run via `make`:
```bash
make run-api
```

Or run directly with `uvicorn`:
```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

### Interactive Documentation

Once running, access interactive OpenAPI docs in your browser:
- **Swagger UI**: `http://<host-ip>:8000/docs`
- **ReDoc**: `http://<host-ip>:8000/redoc`
- **Health Check**: `http://<host-ip>:8000/health`

### Main Endpoints Summary

| Group | Method | Endpoint | Description |
| :--- | :--- | :--- | :--- |
| **Health** | `GET` | `/health` | API service status check |
| **Songs** | `GET` | `/api/v1/songs` | List/search songs (`limit`, `offset`, `search`, `filename`, `navidrome_id`, `artist_id`, `album_id`) |
| | `GET` | `/api/v1/songs/{id}` | Get song metadata by ID |
| | `PUT` | `/api/v1/songs/{id}` | Update song title, rating, comments, or `navidrome_id` |
| | `POST` | `/api/v1/songs/batch-sync` | Batch-update `navidrome_id` and `rating` by exact `filename` |
| | `DELETE`| `/api/v1/songs/{id}` | Remove song entry from database |
| **Artists** | `GET` | `/api/v1/artists` | List/search artists |
| | `GET` | `/api/v1/artists/{id}`| Get artist details |
| **Albums** | `GET` | `/api/v1/albums` | List/search albums |
| | `GET` | `/api/v1/albums/{id}` | Get album details |
| **Jobs** | `GET` | `/api/v1/jobs` | List all background jobs & statuses (`queued`, `running`, `completed`, `failed`) |
| | `POST`| `/api/v1/jobs/import` | Trigger async directory import (`{"path": "/path/to/music"}`) |
| | `POST`| `/api/v1/jobs/clean` | Trigger async DB cleanup (`{"dry_run": true, "prune_orphans": false}`) |
| | `GET` | `/api/v1/jobs/{id}` | Query job status |
| | `GET` | `/api/v1/jobs/{id}/logs`| Fetch full execution log for a specific job |

### Persistent Logging

- **Server Log**: `logs/api.log`
- **Job Logs**: `logs/job_<job_id>.log`

### Periodic Navidrome Sync (`api/navidrome_sync.py`)

When `NAVIDROME_SYNC_ENABLED=true` is set (configured in `docker-compose.yml`), the API server runs a background sync loop every `NAVIDROME_SYNC_INTERVAL` seconds (default `300` / 5 minutes). It reads Navidrome's SQLite database (`NAVIDROME_DB_PATH`) in read-only mode, syncs `navidrome_id` and ratings for `NAVIDROME_USER` (`jarnold`), and imports any missing audio files into PostgreSQL. Incremental state is persisted in `logs/navidrome_sync_state.json`.

#### Running a Full Sync Manually

To force a full sync inside the running `medialib-api` container (ignoring saved incremental timestamps):

```bash
docker exec medialib-api python -c "from pathlib import Path; from api.navidrome_sync import sync_once, DEFAULT_STATE_PATH; DEFAULT_STATE_PATH.unlink(missing_ok=True); sync_once(Path('/navidrome_data/navidrome.db'), 'jarnold')"
```

### Scheduled Database Cleanup (`MEDIALIB_CLEAN_*`)

When `MEDIALIB_CLEAN_ENABLED=true` is set in `docker-compose.yml`, the API server also runs `clean_medialib.scan_and_clean` every `MEDIALIB_CLEAN_INTERVAL` seconds (default `86400` / 24 hours), controlled by `MEDIALIB_CLEAN_DRY_RUN` (`false`) and `MEDIALIB_CLEAN_PRUNE_ORPHANS` (`true`).

#### Running Clean Medialib Manually

- **Via REST API** (recommended):
  ```bash
  # Dry-run preview
  curl -X POST http://localhost:8083/api/v1/jobs/clean \
    -H "Content-Type: application/json" \
    -d '{"dry_run": true, "prune_orphans": true}'

  # Execute deletions
  curl -X POST http://localhost:8083/api/v1/jobs/clean \
    -H "Content-Type: application/json" \
    -d '{"dry_run": false, "prune_orphans": true}'
  ```
- **Inside the running container** (or via CLI with `python clean-medialib.py --execute --prune-orphans`):
  ```bash
  docker exec medialib-api python -c "from api.navidrome_sync import clean_once; clean_once(dry_run=False, prune_orphans=True)"
  ```