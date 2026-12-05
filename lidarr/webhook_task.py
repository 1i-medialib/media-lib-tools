#!/usr/bin/env python3

"""
This script is called by Lidarr and sends an HTTP POST to a webhook URL.
"""


import os
import sys
import json
import urllib.request
import urllib.error
from datetime import datetime

LOG_FILE = os.environ.get("LIDARR_LOG_FILE", "/mnt/logs/lidarr-webhook-task.log")

def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted_msg = f"[{timestamp}] {msg}"
    print(formatted_msg)
    try:
        with open(LOG_FILE, "a") as f:
            f.write(formatted_msg + "\n")
    except Exception as e:
        print(f"Failed to write to log file: {e}", file=sys.stderr)

def main():
    log("Starting...")
    log(f"[Python Task] Environment variables:\n{json.dumps(dict(sorted(os.environ.items())), indent=2)}")
    # Lidarr passes event data as environment variables starting with 'lidarr_'
    event_type = os.environ.get("lidarr_eventtype", "Test")
    artist_name = os.environ.get("lidarr_artist_name", "N/A")
    album_title = os.environ.get("lidarr_album_title", "N/A")
    song_name = os.environ.get("lidarr_trackfile_tracktitles", "N/A")
    song_file_path = os.environ.get("lidarr_trackfile_path", "N/A")
    song_file_name = os.path.basename(song_file_path) if song_file_path != "N/A" else "N/A"
    
    # Collect all Lidarr environment variables
    lidarr_env = {k: v for k, v in os.environ.items() if k.lower().startswith("lidarr_")}
    
    log(f"[Python Task] Lidarr Event Triggered: {event_type}")
    log(f"[Python Task] Artist: {artist_name} | Album: {album_title}")
    log(f"[Python Task] Song Name: {song_name} | File Name: {song_file_name}")
    if song_file_path != "N/A":
        log(f"[Python Task] File Path: {song_file_path}")

    # --- Webhook HTTP POST ---
    import_path = (
        song_file_path
        if song_file_path != "N/A"
        else os.environ.get("lidarr_artist_path")
    )
    if not import_path:
        log(f"[Python Task] No file or directory path for event '{event_type}'; skipping webhook POST.")
        log("Done.")
        return

    lidarr_prefix = os.environ.get("LIDARR_PATH_PREFIX", "/data-dsvid1/media/music").rstrip("/")
    medialib_prefix = os.environ.get("MEDIALIB_PATH_PREFIX", "/mnt/diskstation1/video1/data/media/music").rstrip("/")
    if lidarr_prefix and import_path.startswith(lidarr_prefix):
        import_path = medialib_prefix + import_path[len(lidarr_prefix):]

    webhook_url = os.environ.get("WEBHOOK_URL", "http://192.168.50.5:8083").strip().strip('"').strip("'").rstrip("/")
    hook_full_path = f"{webhook_url}/api/v1/jobs/import"
    log(f"[Python Task] Webhook URL: {hook_full_path}")

    payload = {
        "path": import_path
    }
    log(f"[Python Task] Webhook payload:\n{json.dumps(payload, indent=2)}")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Lidarr-Python-Webhook/1.0"
    }
    req = urllib.request.Request(
        hook_full_path,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            log(f"[Python Task] Webhook POST to {hook_full_path} succeeded (HTTP {response.status}).")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        log(f"[Python Task] Webhook error: {e} - {err_body}")
    except Exception as e:
        log(f"[Python Task] Webhook error: {e}")
    log("Done.")
if __name__ == "__main__":
    main()

