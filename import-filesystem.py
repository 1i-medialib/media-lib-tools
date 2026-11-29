#!/usr/bin/env python3
"""
Program reads from the file system and inserts/updates data in the medialib database.
It will also fine the navidrome id of songs, albums and artists and put it in the
medialib db
"""
import os
import psycopg2
import psycopg2.extras
import argparse
import logging
from music.song import Song
from utilities.exceptions import FileTypeIgnore, UnhandledFileType, SongNotFound
from utilities.gen import get_pg_config
from utilities.navidrome import Navidrome

COMMIT_BATCH_SIZE = 200

file_count = 1
dir_count = 1
directory_recursion_level = 0

logger = logging.getLogger(__name__)

def connect_to_pg(cfg):
    try:
        cnx = psycopg2.connect(**cfg)
    except (Exception, psycopg2.Error) as err:
        logger.error('Error while connecting to Postgresql: {}'.format(err))
        raise
    else:
        logger.debug('Connected to postgresql datdabase')
    return cnx


def process_file(dbh, file_path, navidrome=None, artist_cache=None, album_cache=None):
    if not os.path.basename(file_path).startswith('.'):
        logger.debug('Processing File: {}'.format(file_path))
        try:
            s = Song(
                ytmusic=None,
                dbh=dbh,
                file_name=file_path,
                navidrome=navidrome,
                artist_cache=artist_cache,
                album_cache=album_cache,
                auto_commit=False,
            )
            s.save()
        except FileTypeIgnore as e:
            logger.debug('Not processing image file: {}'.format(e))
        except UnhandledFileType as e:
            logger.error('Can\'t handle file: {}'.format(e))
        except SongNotFound as e:
            logger.error('Could not find Song file: {}, - {}. continuing'.format(file_path,e))
        except Exception as e:
            logger.error('Error with Song file: {}, - {}'.format(file_path,e))
            dbh.rollback()
            raise

def read_dir(dbh, dir_path, navidrome=None, artist_cache=None, album_cache=None):
    global file_count
    global dir_count
    global directory_recursion_level

    directory_recursion_level += 1
    if directory_recursion_level <= 2:
        logger.info('Reading directory {}'.format(dir_path))
    else:
        logger.debug('Reading directory {}'.format(dir_path))
    if dir_path.endswith('@eaDir'):
        directory_recursion_level -= 1
        return
    with os.scandir(dir_path) as it:
        for entry in it:
            if entry.is_file():
                file_count += 1
                process_file(dbh, entry.path, navidrome, artist_cache, album_cache)
                if file_count % COMMIT_BATCH_SIZE == 0:
                    dbh.commit()
            elif entry.is_dir():
                # directory
                dir_count += 1
                read_dir(dbh, entry.path, navidrome, artist_cache, album_cache)
            else:
                logger.error('Don\'t know how to handle entry: {}'.format(entry.name))
    directory_recursion_level -= 1


def main():
    parser = argparse.ArgumentParser(
        description='import songs from filesystem library.')

    parser.add_argument('--verbose', '-v',
                        help='verbose logging', action='store_true')
    parser.add_argument('--path', '-p', help='music library path', required=True)

    args = parser.parse_args()

    # set up logging
    if args.verbose:
        log_level = logging.DEBUG
    else:
        log_level = logging.INFO
    log_format = '%(asctime)s (%(levelname)s) [%(module)s::%(funcName)s::%(lineno)d] %(message)s'
    logging.basicConfig(level=log_level,format=log_format)
    logger.info('Here we go')
    logger.debug('Running in verbose mode')

    pg_config = get_pg_config()

    pgc = connect_to_pg(pg_config)
    navidrome = Navidrome()
    artist_cache = {}
    album_cache = {}

    read_dir(pgc, args.path, navidrome, artist_cache, album_cache)
    pgc.commit()

    logger.warning('Read {} Directories and {} Files'.format(dir_count, file_count))
    logger.warning('Finished...')

if __name__ == '__main__':
    main()
