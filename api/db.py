import logging
import psycopg2.pool
from utilities.gen import get_pg_config

logger = logging.getLogger(__name__)

PG_CONFIG = get_pg_config()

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
