#!/usr/bin/env python3
"""
clean-medialib.py

Scans the medialib PostgreSQL database for song entries whose media files no longer exist on disk.
Optionally removes missing song entries and cleans up orphaned album and artist records.
"""

import argparse
import logging
import os
import psycopg2
import psycopg2.extras
from pathlib import Path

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

def scan_and_clean(dbh, dry_run=True, prune_orphans=False):
    cursor = dbh.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    logger.info("Fetching all song records from database...")
    cursor.execute("SELECT id, title, filename, artist_id, album_id FROM song ORDER BY id ASC")
    songs = cursor.fetchall()
    
    total_songs = len(songs)
    missing_songs = []
    
    logger.info(f"Checking {total_songs} song file paths on disk...")
    for song in songs:
        file_path = song['filename']
        if not file_path or not os.path.exists(file_path):
            missing_songs.append(song)
            logger.warning(f"Missing file [ID: {song['id']}]: {file_path or '<Empty Path>'} (Title: {song['title']})")
    
    missing_count = len(missing_songs)
    logger.info(f"Scan complete. Total songs: {total_songs}, Missing on disk: {missing_count}")

    if missing_count == 0:
        logger.info("No missing files found in database. Clean state!")
    elif dry_run:
        logger.warning(f"DRY RUN MODE: {missing_count} missing song records identified but NOT deleted.")
        logger.warning("Run with --execute (or without --dry-run) to remove them from the database.")
    else:
        missing_ids = [s['id'] for s in missing_songs]
        logger.info(f"Deleting {missing_count} missing song records from database...")
        cursor.execute("DELETE FROM song WHERE id = ANY(%s)", (missing_ids,))
        logger.info(f"Successfully deleted {missing_count} song records.")

    orphan_albums_count = 0
    orphan_artists_count = 0

    if prune_orphans:
        logger.info("Checking for orphaned albums and artists...")
        
        # Identify orphaned albums
        cursor.execute("""
            SELECT id, name FROM album 
            WHERE id != 0 AND id NOT IN (
                SELECT DISTINCT album_id FROM song WHERE album_id IS NOT NULL AND album_id != 0
            )
        """)
        orphan_albums = cursor.fetchall()
        orphan_albums_count = len(orphan_albums)
        
        for album in orphan_albums:
            logger.info(f"Orphaned Album found [ID: {album['id']}]: {album['name']}")
        
        if orphan_albums_count > 0:
            if dry_run:
                logger.warning(f"DRY RUN MODE: {orphan_albums_count} orphaned album records identified but NOT deleted.")
            else:
                orphan_album_ids = [a['id'] for a in orphan_albums]
                cursor.execute("DELETE FROM album WHERE id = ANY(%s)", (orphan_album_ids,))
                logger.info(f"Successfully deleted {orphan_albums_count} orphaned album records.")

        # Identify orphaned artists
        cursor.execute("""
            SELECT id, name FROM artist 
            WHERE id != 0 
              AND id NOT IN (SELECT DISTINCT artist_id FROM song WHERE artist_id IS NOT NULL AND artist_id != 0)
              AND id NOT IN (SELECT DISTINCT artist_id FROM album WHERE artist_id IS NOT NULL AND artist_id != 0)
        """)
        orphan_artists = cursor.fetchall()
        orphan_artists_count = len(orphan_artists)
        
        for artist in orphan_artists:
            logger.info(f"Orphaned Artist found [ID: {artist['id']}]: {artist['name']}")
            
        if orphan_artists_count > 0:
            if dry_run:
                logger.warning(f"DRY RUN MODE: {orphan_artists_count} orphaned artist records identified but NOT deleted.")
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
        
    cursor.close()
    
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
    parser.add_argument('--host', help='PostgreSQL host (default: 192.168.50.5)', default='192.168.50.5')
    parser.add_argument('--port', help='PostgreSQL port (default: 35432)', type=int, default=35432)
    parser.add_argument('--user', help='PostgreSQL user (default: medialib_app)', default='medialib_app')
    parser.add_argument('--password', help='PostgreSQL password', default='apppass')
    parser.add_argument('--database', help='PostgreSQL database name (default: medialib)', default='medialib')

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

    pg_config = {
        'user': args.user,
        'password': args.password,
        'host': args.host,
        'database': args.database,
        'port': args.port
    }

    dbh = connect_to_pg(pg_config)

    try:
        results = scan_and_clean(dbh, dry_run=dry_run, prune_orphans=args.prune_orphans)
        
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
