# Lidarr Webhook Task

Local scripts and test harness for Lidarr custom post-processing (`webhook_task.py`).

## Files

- `webhook_task.py` — Post-processing script invoked by Lidarr. Reads `lidarr_*` environment variables, logs event details to `LIDARR_LOG_FILE` (default `/mnt/logs/lidarr-webhook-task.log`), and posts event data to `WEBHOOK_URL`.
- `run_local_test.py` — Local CLI harness that simulates Lidarr environment variables, sets `WEBHOOK_URL` (default `http://192.168.50.5:8083`, or a local mock server with `--mock-server`), and executes `webhook_task.py` in a subprocess.
- `test_webhook_task.py` — Automated `unittest` suite for `webhook_task.py`.

## Running the Unit Tests

From `media-lib-tools/`:

```bash
python3 -m unittest discover -s lidarr -v
```

Or from inside `lidarr/`:

```bash
python3 -m unittest test_webhook_task.py -v
```

## Running the Local Harness

Run with the default `Download` preset (`WEBHOOK_URL=http://192.168.50.5:8083`):

```bash
./lidarr/run_local_test.py
```

Or use a local mock HTTP server to capture and inspect the POST payload without hitting the live server:

```bash
./lidarr/run_local_test.py --mock-server
```

Simulate other Lidarr events (`Test`, `Download`, `Upgrade`, `Rename`, `TrackRetag`):

```bash
./lidarr/run_local_test.py --event Test
./lidarr/run_local_test.py --event Upgrade
```

Override metadata or pass extra environment variables:

```bash
./lidarr/run_local_test.py --event Download \
  --artist "Wham!" \
  --album "Last Christmas" \
  --song "Last Christmas" \
  --path "/mnt/diskstation1/video1/data/media/music/Wham!/Last Christmas (1984)/01 - Last Christmas.mp3" \
  --env lidarr_trackfile_quality=MP3
```

Test against a real endpoint instead of the local mock server:

```bash
./lidarr/run_local_test.py --event Download --webhook-url http://192.168.50.5:8083/api/v1/jobs/import
```

By default, the harness writes logs to `lidarr/test_webhook.log` (override with `--log-file`).
