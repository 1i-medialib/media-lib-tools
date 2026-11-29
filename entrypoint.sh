#!/bin/sh
set -e

HOST="${PGHOST:-192.168.50.5}"
PORT="${PGPORT:-35432}"

echo "Waiting for PostgreSQL database at ${HOST}:${PORT} to accept connections..."

while ! python -c "
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(2)
try:
    s.connect(('${HOST}', int('${PORT}')))
    s.close()
    sys.exit(0)
except Exception:
    sys.exit(1)
"; do
    echo "PostgreSQL is not ready yet. Retrying in 2 seconds..."
    sleep 2
done

echo "PostgreSQL is up and accepting connections! Starting MediaLib API server..."
exec "$@"
