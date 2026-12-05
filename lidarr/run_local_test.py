#!/usr/bin/env python3
"""
Local test harness for lidarr/webhook_task.py.

Simulates Lidarr custom-script execution by populating `lidarr_*` environment
variables, spinning up a local mock HTTP server to capture webhook POSTs, and
running webhook_task.py in a subprocess.
"""

import argparse
import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

LIDARR_DIR = Path(__file__).resolve().parent
WEBHOOK_TASK = LIDARR_DIR / "webhook_task.py"
DEFAULT_LOG_FILE = LIDARR_DIR / "test_webhook.log"
DEFAULT_WEBHOOK_URL = "http://192.168.50.5:8083"

PRESET_EVENTS = {
    "Test": {
        "lidarr_eventtype": "Test",
    },
    "Download": {
        "lidarr_eventtype": "Download",
        "lidarr_artist_id": "42",
        "lidarr_artist_name": "The Midnight",
        "lidarr_artist_path": "/mnt/diskstation1/video1/data/media/music/The Midnight",
        "lidarr_album_id": "108",
        "lidarr_album_title": "Endless Summer",
        "lidarr_album_releasedate": "2016-08-06",
        "lidarr_trackfile_id": "9001",
        "lidarr_trackfile_path": "/mnt/diskstation1/video1/data/media/music/The Midnight/The Midnight - Endless Summer - 01 - Endless Summer.mp3",
        "lidarr_trackfile_tracktitles": "Endless Summer",
        "lidarr_trackfile_quality": "MP3",
        "lidarr_isupgrade": "False",
    },
    "Upgrade": {
        "lidarr_eventtype": "Download",
        "lidarr_artist_id": "42",
        "lidarr_artist_name": "The Midnight",
        "lidarr_artist_path": "/mnt/diskstation1/video1/data/media/music/The Midnight",
        "lidarr_album_id": "108",
        "lidarr_album_title": "Endless Summer",
        "lidarr_trackfile_path": "/mnt/diskstation1/video1/data/media/music/The Midnight/The Midnight - Endless Summer - 02 - Sunset.mp3",
        "lidarr_trackfile_tracktitles": "Sunset",
        "lidarr_trackfile_quality": "MP3",
        "lidarr_isupgrade": "True",
    },
    "Rename": {
        "lidarr_eventtype": "Rename",
        "lidarr_artist_id": "42",
        "lidarr_artist_name": "The Midnight",
        "lidarr_artist_path": "/mnt/diskstation1/video1/data/media/music/The Midnight",
    },
    "TrackRetag": {
        "lidarr_eventtype": "TrackRetag",
        "lidarr_artist_id": "42",
        "lidarr_artist_name": "The Midnight",
        "lidarr_album_id": "108",
        "lidarr_album_title": "Endless Summer",
        "lidarr_trackfile_path": "/mnt/diskstation1/video1/data/media/music/The Midnight/The Midnight - Endless Summer - 01 - Endless Summer.mp3",
        "lidarr_trackfile_tracktitles": "Endless Summer",
    },
}


class _WebhookCaptureHandler(http.server.BaseHTTPRequestHandler):
    captured_requests = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            body = json.loads(raw_body) if raw_body else None
        except json.JSONDecodeError:
            body = raw_body

        self.captured_requests.append({
            "path": self.path,
            "headers": dict(self.headers),
            "body": body,
        })
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status":"ok"}')

    def log_message(self, format, *args):
        pass


def start_mock_server():
    _WebhookCaptureHandler.captured_requests = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _WebhookCaptureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def main():
    parser = argparse.ArgumentParser(
        description="Run lidarr/webhook_task.py locally with simulated Lidarr env vars."
    )
    parser.add_argument(
        "--event", "-e",
        choices=list(PRESET_EVENTS.keys()),
        default="Download",
        help="Preset Lidarr event to simulate (default: Download)",
    )
    parser.add_argument("--artist", help="Override lidarr_artist_name")
    parser.add_argument("--album", help="Override lidarr_album_title")
    parser.add_argument("--song", help="Override lidarr_trackfile_tracktitles")
    parser.add_argument("--path", help="Override lidarr_trackfile_path")
    parser.add_argument(
        "--webhook-url",
        default=DEFAULT_WEBHOOK_URL,
        help=f"Target URL for WEBHOOK_URL (default: {DEFAULT_WEBHOOK_URL})",
    )
    parser.add_argument(
        "--mock-server",
        action="store_true",
        help="Start a local mock HTTP server and point WEBHOOK_URL to it",
    )
    parser.add_argument(
        "--log-file",
        default=str(DEFAULT_LOG_FILE),
        help=f"Override LIDARR_LOG_FILE (default: {DEFAULT_LOG_FILE})",
    )
    parser.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="KEY=VAL",
        help="Additional environment variable(s) to pass to webhook_task.py",
    )
    args = parser.parse_args()

    mock_server = None
    if args.mock_server:
        mock_server = start_mock_server()
        host, port = mock_server.server_address
        webhook_url = f"http://{host}:{port}/webhook"
    else:
        webhook_url = args.webhook_url

    env = os.environ.copy()
    # Clear any pre-existing lidarr_ vars so runs are deterministic
    for k in list(env.keys()):
        if k.lower().startswith("lidarr_"):
            del env[k]

    env.update(PRESET_EVENTS[args.event])
    if args.artist:
        env["lidarr_artist_name"] = args.artist
    if args.album:
        env["lidarr_album_title"] = args.album
    if args.song:
        env["lidarr_trackfile_tracktitles"] = args.song
    if args.path:
        env["lidarr_trackfile_path"] = args.path

    for item in args.env:
        if "=" not in item:
            parser.error(f"Invalid --env value '{item}', expected KEY=VAL")
        k, v = item.split("=", 1)
        env[k] = v

    env["WEBHOOK_URL"] = webhook_url
    env["LIDARR_LOG_FILE"] = args.log_file

    print(f"=== Running {WEBHOOK_TASK.name} (event={args.event}) ===")
    print(f"WEBHOOK_URL     : {webhook_url}")
    print(f"LIDARR_LOG_FILE : {args.log_file}")
    print("-" * 60)

    try:
        result = subprocess.run(
            [sys.executable, str(WEBHOOK_TASK)],
            env=env,
            capture_output=True,
            text=True,
        )
        if result.stdout:
            print(result.stdout, end="")
        if result.stderr:
            print("--- STDERR ---", file=sys.stderr)
            print(result.stderr, end="", file=sys.stderr)
        print("-" * 60)
        print(f"Exit code: {result.returncode}")

        if mock_server is not None:
            reqs = _WebhookCaptureHandler.captured_requests
            print(f"Mock webhook requests received: {len(reqs)}")
            for idx, req in enumerate(reqs, 1):
                print(f"\n[Request #{idx}] POST {req['path']}")
                print(json.dumps(req["body"], indent=2))
    finally:
        if mock_server is not None:
            mock_server.shutdown()
            mock_server.server_close()

    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
