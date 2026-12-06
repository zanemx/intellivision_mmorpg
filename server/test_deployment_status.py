import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from main import last_git_restart


class DeploymentStatusTest(unittest.TestCase):
    def test_only_the_published_release_marker_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "git-restart.json"
            record = {"commit": "a" * 40, "restarted_at": 1700000000}
            pending = path.with_suffix(".next")
            pending.write_text(json.dumps(record))
            with patch("main._GIT_RESTART", path):
                self.assertIsNone(last_git_restart())
                pending.replace(path)
                self.assertEqual(last_git_restart(), record)
                path.write_text('{"commit": "invalid"}')
                self.assertIsNone(last_git_restart())
