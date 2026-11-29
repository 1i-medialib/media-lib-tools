from pprint import pprint
import logging
import os
from pathlib import Path
import re

logger = logging.getLogger(__name__)


def load_env_file():
    """Load key=value pairs from the project .env file without overriding existing env vars."""
    env_path = Path(__file__).resolve().parent.parent / '.env'
    if not env_path.is_file():
        return
    with env_path.open('r', encoding='utf-8') as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            if line.startswith('export '):
                line = line[len('export '):].strip()
            key, val = line.split('=', 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            os.environ.setdefault(key, val)


def get_pg_config(user=None, password=None, host=None, database=None, port=None):
    """Build PostgreSQL connection config from arguments, .env, or environment variables."""
    load_env_file()
    cfg = {
        'user': user or os.environ.get('PGUSER', 'medialib_app'),
        'password': password or os.environ.get('PGPASSWORD'),
        'host': host or os.environ.get('PGHOST', '192.168.50.5'),
        'database': database or os.environ.get('PGDATABASE', 'medialib'),
        'port': int(port or os.environ.get('PGPORT', '35432')),
    }
    if not cfg['password']:
        raise ValueError('Missing required PostgreSQL password: set PGPASSWORD in .env or environment')
    return cfg

class Gen:
    "MediaLib Utility class"

    def __init__(self,verbose=False):
        self.verbose = verbose

    def duration_to_seconds(self,duration):
        seconds = 0
        if type(duration).__name__ == 'float':
            seconds = int(duration)
        elif type(duration).__name__ == 'int':
            seconds = duration
        elif type(duration).__name__ == 'str':
            logger.debug('converting duration {} to seconds'.format(duration))
            # duration is XX:YY where XX is minutes and YY is Seconds
            pieces = duration.split(':')
            if len(pieces) == 1:
                logger.debug('pieces[0] = {}'.format(pieces[0]))
                seconds = int(pieces[0])
            elif len(pieces) == 2:
                logger.debug('pieces[0] = {}, pieces[1] = {}'.format(pieces[0], pieces[1]))
                seconds = int(pieces[1]) + (int(pieces[0]) * 60)
            else:
                logger.error('Duration on supports 2 pieces')
                raise ValueError
        else:
            logger.error('Can\'t convert duration type {}'.format(type(duration).__name__))
            raise ValueError
        logger.debug(
            'converted duration {} to seconds: {}'.format(duration, seconds))
        return seconds

    def convert_date(self,original_date):
        logger.debug('Need to convert date: {}, type: {}'.format(
            original_date, type(original_date).__name__))
        if type(original_date).__name__ == 'list':
            original_date = ''.join(str(original_date))

        fmt = '\\d\\d\\d\\d-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\dZ'
        match = re.match(fmt, original_date)
        if match:
            logger.debug('got a validate date/time, returning date')
            return

        fmt='\\d\\d\\d\\d\\Z'
        match = re.match(fmt,original_date)
        if match:
            logger.debug('got a validate year, returning date')
            return original_date + '-01-01'

        fmt = '\\d\\d\\d\\d\\-\\d\\d\\Z'
        match = re.match(fmt, original_date)
        if match:
            logger.debug('got a validate year, returning date')
            return original_date + '-01'

        return original_date

def clean_str(val):
    if isinstance(val, str):
        return val.replace('\x00', '')
    elif isinstance(val, tuple):
        return tuple(clean_str(x) for x in val)
    elif isinstance(val, list):
        return [clean_str(x) for x in val]
    elif isinstance(val, dict):
        return {k: clean_str(v) for k, v in val.items()}
    return val