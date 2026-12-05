#!/usr/bin/env python3
"""
Unit tests for lidarr/webhook_task.py.

Run from media-lib-tools or lidarr directory:
    python3 -m unittest discover -s lidarr -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

LIDARR_DIR = Path(__file__).resolve().parent
if str(LIDARR_DIR) not in sys.path:
    sys.path.insert(0, str(LIDARR_DIR))

import webhook_task

DEFAULT_TEST_WEBHOOK_URL = "http://192.168.50.5:8083"


class TestWebhookTask(unittest.TestCase):
    def test_defaults_when_env_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "test.log"
            clean_env = {
                k: v for k, v in os.environ.items()
                if not k.lower().startswith("lidarr_")
            }
            clean_env["WEBHOOK_URL"] = DEFAULT_TEST_WEBHOOK_URL
            with patch.dict(os.environ, clean_env, clear=True), \
                 patch.object(webhook_task, "LOG_FILE", str(log_path)), \
                 patch("urllib.request.urlopen") as mock_urlopen:
                webhook_task.main()

            contents = log_path.read_text(encoding="utf-8")
            self.assertIn("Lidarr Event Triggered: Test", contents)
            self.assertIn("Artist: N/A | Album: N/A", contents)
            self.assertIn("Song Name: N/A | File Name: N/A", contents)
            self.assertNotIn("File Path:", contents)
            self.assertIn("skipping webhook POST", contents)
            mock_urlopen.assert_not_called()

    def test_download_event_logs_metadata_and_filename(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "test.log"
            env = {
                "WEBHOOK_URL": DEFAULT_TEST_WEBHOOK_URL,
                "lidarr_eventtype": "Download",
                "lidarr_artist_name": "The Midnight",
                "lidarr_album_title": "Endless Summer",
                "lidarr_trackfile_tracktitles": "Sunset",
                "lidarr_trackfile_path": "/music/The Midnight/Endless Summer/02 - Sunset.flac",
            }
            mock_resp = MagicMock()
            mock_resp.status = 202
            mock_resp.__enter__.return_value = mock_resp
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(webhook_task, "LOG_FILE", str(log_path)), \
                 patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
                webhook_task.main()

            contents = log_path.read_text(encoding="utf-8")
            self.assertIn("Lidarr Event Triggered: Download", contents)
            self.assertIn("Artist: The Midnight | Album: Endless Summer", contents)
            self.assertIn("Song Name: Sunset | File Name: 02 - Sunset.flac", contents)
            self.assertIn("File Path: /music/The Midnight/Endless Summer/02 - Sunset.flac", contents)
            req = mock_urlopen.call_args[0][0]
            self.assertEqual(req.full_url, f"{DEFAULT_TEST_WEBHOOK_URL}/api/v1/jobs/import")

    def test_lidarr_path_prefix_is_remapped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "test.log"
            env = {
                "WEBHOOK_URL": DEFAULT_TEST_WEBHOOK_URL,
                "lidarr_eventtype": "AlbumDownload",
                "lidarr_artist_path": "/data-dsvid1/media/music/Doja Cat",
            }
            mock_resp = MagicMock()
            mock_resp.status = 202
            mock_resp.__enter__.return_value = mock_resp
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(webhook_task, "LOG_FILE", str(log_path)), \
                 patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
                webhook_task.main()

            req = mock_urlopen.call_args[0][0]
            payload = json.loads(req.data.decode("utf-8"))
            self.assertEqual(payload, {"path": "/mnt/diskstation1/video1/data/media/music/Doja Cat"})
            payload = json.loads(req.data.decode("utf-8"))
            self.assertEqual(payload, {"path": "/music/The Midnight/Endless Summer/02 - Sunset.flac"})

    def test_quoted_webhook_url_is_stripped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "test.log"
            env = {
                "WEBHOOK_URL": f'"{DEFAULT_TEST_WEBHOOK_URL}"',
                "lidarr_eventtype": "AlbumDownload",
                "lidarr_artist_path": "/music/Mariah Carey",
            }
            mock_resp = MagicMock()
            mock_resp.status = 202
            mock_resp.__enter__.return_value = mock_resp
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(webhook_task, "LOG_FILE", str(log_path)), \
                 patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
                webhook_task.main()

            req = mock_urlopen.call_args[0][0]
            self.assertEqual(req.full_url, f"{DEFAULT_TEST_WEBHOOK_URL}/api/v1/jobs/import")

    def test_lidarr_path_prefix_is_remapped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "test.log"
            env = {
                "WEBHOOK_URL": DEFAULT_TEST_WEBHOOK_URL,
                "lidarr_eventtype": "AlbumDownload",
                "lidarr_artist_path": "/data-dsvid1/media/music/Doja Cat",
            }
            mock_resp = MagicMock()
            mock_resp.status = 202
            mock_resp.__enter__.return_value = mock_resp
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(webhook_task, "LOG_FILE", str(log_path)), \
                 patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
                webhook_task.main()

            req = mock_urlopen.call_args[0][0]
            payload = json.loads(req.data.decode("utf-8"))
            self.assertEqual(payload, {"path": "/mnt/diskstation1/video1/data/media/music/Doja Cat"})

    def test_subprocess_execution_with_lidarr_log_file_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "sub.log"
            env = {
                "PATH": os.environ.get("PATH", ""),
                "LIDARR_LOG_FILE": str(log_path),
                "WEBHOOK_URL": DEFAULT_TEST_WEBHOOK_URL,
                "lidarr_eventtype": "Download",
                "lidarr_artist_name": "Artist X",
                "lidarr_album_title": "Album Y",
                "lidarr_trackfile_tracktitles": "Track Z",
                "lidarr_trackfile_path": "/tmp/track_z.mp3",
            }
            res = subprocess.run(
                [sys.executable, str(LIDARR_DIR / "webhook_task.py")],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("Track Z", res.stdout)
            self.assertTrue(log_path.is_file())
            log_text = log_path.read_text(encoding="utf-8")
            self.assertIn("File Name: track_z.mp3", log_text)
            self.assertIn(f"Webhook URL: {DEFAULT_TEST_WEBHOOK_URL}", log_text)


if __name__ == "__main__":
    unittest.main()
