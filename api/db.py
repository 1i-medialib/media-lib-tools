import os
import logging
import psycopg2.pool

logger = logging.getLogger(__name__)

PG_CONFIG = {
    'user': os.environ.get('PGUSER', 'medialib_app'),
    'password': os.environ.get('PGPASSWORD', 'apppass'),
    'host': os.environ.get('PGHOST', '192.168.50.5'),
    'database': os.environ.get('PGDATABASE', 'medialib'),
    'port': int(os.environ.get('PGPORT', '35432'))
}

pool = None

def init_pool():
    global pool
    if pool is None:
        try:
            pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=20,
                **PG_CONFIG
            )
            logger.info("Database connection pool initialized.")
        except Exception as err:
            logger.error(f"Error initializing database connection pool: {err}")
            raise

def close_pool():
    global pool
    if pool is not None:
        pool.closeall()
        pool = None
        logger.info("Database connection pool closed.")

def get_db():
    global pool
    if pool is None:
        init_pool()
    conn = pool.getconn()
    try:
        yield conn
    finally:
        if pool is not None:
            pool.putconn(conn)
