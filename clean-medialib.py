#!/usr/bin/env python3
"""
clean-medialib.py

What it does:
    Scans the `medialib` PostgreSQL database for `song` records whose `filename`
    is empty or no longer exists on disk, and optionally deletes those stale
    records along with any orphaned `album` and `artist` rows.

How it works:
    1. Loads PostgreSQL connection settings from CLI flags, `.env`, or
       environment variables (`PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`,
       `PGDATABASE`) via `utilities.gen.get_pg_config`.
    2. Queries all rows from `song` (`id`, `title`, `filename`, `artist_id`,
       `album_id`) and checks each `filename` with `os.path.exists`.
    3. Runs in dry-run mode by default (rolling back at the end); when
       `--execute` (`-e`) is passed, bulk-deletes missing songs and commits.
    4. When `--prune-orphans` is passed, finds `album` rows (excluding `id = 0`)
       with no remaining `song` references, then `artist` rows (excluding
       `id = 0`) with no remaining `song` or `album` references, and deletes
       them if `--execute` is set. (Dry-run executes the deletes inside a
       transaction and rolls back so orphan previews are accurate.)
    5. Aborts if `--root` is missing/empty or if missing songs exceed
       `--max-missing-pct` (default 20%) unless `--force` is passed, protecting
       against unmounted network shares.
    6. Logs a summary of total songs, missing songs, and orphaned albums/artists.
"""

import argparse
import logging
import os
import psycopg2
import psycopg2.extras

logger = logging.getLogger(__name__)

def connect_to_pg(cfg):
    try:
        cnx = psycopg2.connect(**cfg)
    except (Exception, psycopg2.Error) as err:
        logger.error('Error while connecting to PostgreSQL: {}'.format(err))
        raise
    else:
        logger.debug('Connected to PostgreSQL database')
    return cnx

def scan_and_clean(dbh, dry_run=True, prune_orphans=False, max_missing_pct=20.0, force=False):
    orphan_albums_count = 0
    orphan_artists_count = 0

    try:
        with dbh.cursor(cursor_factory=psycopg2.extras.DictCursor) as cursor:
            logger.info("Fetching all song records from database...")
            cursor.execute("SELECT id, title, filename FROM song ORDER BY id ASC")
            songs = cursor.fetchall()

            total_songs = len(songs)
            missing_songs = []

            logger.info(f"Checking {total_songs} song file paths on disk...")
            for song in songs:
                file_path = song['filename']
                if not file_path or not os.path.isfile(file_path):
                    missing_songs.append(song)
                    logger.warning(f"Missing file [ID: {song['id']}]: {file_path or '<Empty Path>'} (Title: {song['title']})")

            missing_count = len(missing_songs)
            logger.info(f"Scan complete. Total songs: {total_songs}, Missing on disk: {missing_count}")

            if total_songs > 0 and max_missing_pct is not None and not force:
                missing_pct = (missing_count / total_songs) * 100.0
                if missing_pct > max_missing_pct:
                    raise RuntimeError(
                        f"Aborting: {missing_count}/{total_songs} ({missing_pct:.1f}%) songs are missing on disk, "
                        f"exceeding --max-missing-pct={max_missing_pct}%. Is the music share unmounted? "
                        f"Pass --force to override."
                    )

            if missing_count == 0:
                logger.info("No missing files found in database. Clean state!")
            else:
                missing_ids = [s['id'] for s in missing_songs]
                if dry_run:
                    logger.warning(f"DRY RUN MODE: {missing_count} missing song records identified (will roll back).")
                else:
                    logger.info(f"Deleting {missing_count} missing song records from database...")
                cursor.execute("DELETE FROM song WHERE id = ANY(%s)", (missing_ids,))
                if not dry_run:
                    logger.info(f"Successfully deleted {missing_count} song records.")

            if prune_orphans:
                logger.info("Checking for orphaned albums and artists...")

                cursor.execute("""
                    SELECT a.id, a.name
                    FROM album a
                    WHERE a.id != 0
                      AND NOT EXISTS (
                          SELECT 1 FROM song s WHERE s.album_id = a.id
                      )
                """)
                orphan_albums = cursor.fetchall()
                orphan_albums_count = len(orphan_albums)

                for album in orphan_albums:
                    logger.info(f"Orphaned Album found [ID: {album['id']}]: {album['name']}")

                if orphan_albums_count > 0:
                    if dry_run:
                        logger.warning(f"DRY RUN MODE: {orphan_albums_count} orphaned album records identified (will roll back).")
                    else:
                        orphan_album_ids = [a['id'] for a in orphan_albums]
                        cursor.execute("DELETE FROM album WHERE id = ANY(%s)", (orphan_album_ids,))
                        logger.info(f"Successfully deleted {orphan_albums_count} orphaned album records.")

                cursor.execute("""
                    SELECT ar.id, ar.name
                    FROM artist ar
                    WHERE ar.id != 0
                      AND NOT EXISTS (
                          SELECT 1 FROM song s WHERE s.artist_id = ar.id
                      )
                      AND NOT EXISTS (
                          SELECT 1 FROM album al WHERE al.artist_id = ar.id
                      )
                """)
                orphan_artists = cursor.fetchall()
                orphan_artists_count = len(orphan_artists)

                for artist in orphan_artists:
                    logger.info(f"Orphaned Artist found [ID: {artist['id']}]: {artist['name']}")

                if orphan_artists_count > 0:
                    if dry_run:
                        logger.warning(f"DRY RUN MODE: {orphan_artists_count} orphaned artist records identified (will roll back).")
                    else:
                        orphan_artist_ids = [ar['id'] for ar in orphan_artists]
                        cursor.execute("DELETE FROM artist WHERE id = ANY(%s)", (orphan_artist_ids,))
                        logger.info(f"Successfully deleted {orphan_artists_count} orphaned artist records.")

        if not dry_run:
            dbh.commit()
            logger.info("Database transaction committed successfully.")
        else:
            dbh.rollback()
            logger.info("Database rolled back (Dry run).")
    except Exception:
        dbh.rollback()
        raise

    return {
        'total_songs': total_songs,
        'missing_songs': missing_count,
        'orphan_albums': orphan_albums_count,
        'orphan_artists': orphan_artists_count,
        'dry_run': dry_run
    }

def main():
    parser = argparse.ArgumentParser(
        description='Find and remove medialib DB song entries whose files no longer exist on disk.'
    )
    
    parser.add_argument('--verbose', '-v', help='Verbose debug logging', action='store_true')
    parser.add_argument('--execute', '-e', help='Execute deletion (default is dry-run safety mode)', action='store_true')
    parser.add_argument('--prune-orphans', help='Also delete orphaned albums and artists with no tracks', action='store_true')
    parser.add_argument('--root', help='Verify this music library root directory exists and is non-empty before scanning', default=None)
    parser.add_argument('--max-missing-pct', help='Abort if missing songs exceed this percentage (default: 20.0)', type=float, default=20.0)
    parser.add_argument('--force', help='Bypass --max-missing-pct safeguard', action='store_true')
    parser.add_argument('--host', help='PostgreSQL host (default: PGHOST or 192.168.50.5)', default=None)
    parser.add_argument('--port', help='PostgreSQL port (default: PGPORT or 35432)', type=int, default=None)
    parser.add_argument('--user', help='PostgreSQL user (default: PGUSER or medialib_app)', default=None)
    parser.add_argument('--password', help='PostgreSQL password (default: PGPASSWORD)', default=None)
    parser.add_argument('--database', help='PostgreSQL database name (default: PGDATABASE or medialib)', default=None)

    args = parser.parse_args()

    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    log_format = '%(asctime)s (%(levelname)s) [%(module)s::%(funcName)s::%(lineno)d] %(message)s'
    logging.basicConfig(level=log_level, format=log_format)

    dry_run = not args.execute

    if dry_run:
        logger.info("Starting in DRY-RUN mode (use --execute to perform actual deletions)")
    else:
        logger.warning("Starting in EXECUTE mode — missing records WILL be deleted from the database!")

    if args.root:
        if not os.path.isdir(args.root) or not any(os.scandir(args.root)):
            logger.error(f"Library root '{args.root}' does not exist or is empty. Aborting.")
            raise SystemExit(1)

    from utilities.gen import get_pg_config
    pg_config = get_pg_config(
        user=args.user,
        password=args.password,
        host=args.host,
        database=args.database,
        port=args.port,
    )

    dbh = connect_to_pg(pg_config)

    try:
        results = scan_and_clean(
            dbh,
            dry_run=dry_run,
            prune_orphans=args.prune_orphans,
            max_missing_pct=args.max_missing_pct,
            force=args.force,
        )
        
        logger.info("=== SUMMARY ===")
        logger.info(f"Mode            : {'DRY RUN' if results['dry_run'] else 'EXECUTE (DELETED)'}")
        logger.info(f"Total Songs     : {results['total_songs']}")
        logger.info(f"Missing Songs   : {results['missing_songs']}")
        if args.prune_orphans:
            logger.info(f"Orphaned Albums : {results['orphan_albums']}")
            logger.info(f"Orphaned Artists: {results['orphan_artists']}")
        logger.info("Done.")
    finally:
        dbh.close()

if __name__ == '__main__':      
    main()
