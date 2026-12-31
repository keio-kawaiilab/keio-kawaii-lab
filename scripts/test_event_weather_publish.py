"""Local branch-race regressions for update-event-weather.yml (Actions run 52985928185)."""
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/update-event-weather.yml"
OUTPUT = "data/event-weather.json"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True,
                          check=True, timeout=20).stdout.strip()


class WeatherPublishTest(unittest.TestCase):
    def publish_behind_tip(self, concurrent_file, expect_success):
        # Execute the real publish step against a local bare repo, never the site.
        marker = "      - name: Commit generated weather data\n        shell: bash\n        run: |\n"
        run = WORKFLOW.read_text(encoding="utf-8").split(marker, 1)[1].split("\n      - ", 1)[0]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            remote, writer, worker = root / "remote.git", root / "writer", root / "worker"
            git(root, "init", "--bare", "-b", "main", "remote.git")
            git(root, "clone", str(remote), "writer")
            git(writer, "config", "user.name", "Test")
            git(writer, "config", "user.email", "test@example.invalid")
            (writer / "data").mkdir()
            (writer / OUTPUT).write_text("old", encoding="utf-8")
            (writer / "data/venue-coordinates.json").write_text("coords", encoding="utf-8")
            git(writer, "add", "data")
            git(writer, "commit", "-m", "base")
            git(writer, "push", "origin", "main")
            git(root, "clone", "--depth=1", remote.as_uri(), "worker")
            (worker / OUTPUT).write_text("forecast", encoding="utf-8")
            (writer / concurrent_file).write_text("newer", encoding="utf-8")
            git(writer, "add", "data")
            git(writer, "commit", "-m", "other publisher")
            git(writer, "push", "origin", "main")
            result = subprocess.run(["bash", "-eo", "pipefail", "-c", textwrap.dedent(run)],
                                    cwd=worker, env=dict(os.environ, GITHUB_REF_NAME="main"),
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode == 0, expect_success, result.stderr)
            self.assertEqual(git(remote, "show", "main:" + concurrent_file), "newer")
            tip = git(writer, "rev-parse", "HEAD")
            if expect_success:
                self.assertEqual(git(remote, "rev-parse", "main^"), tip)
                self.assertEqual(git(remote, "show", "main:" + OUTPUT), "forecast")
            else:
                self.assertIn("regenerate from the latest branch", result.stdout)
                self.assertEqual(git(remote, "rev-parse", "main"), tip)

    def test_retries_over_unrelated_train_update(self):
        self.publish_behind_tip("data/train-status.json", True)

    def test_preserves_newer_forecast_and_rejects_stale_inputs(self):
        for path in (OUTPUT, "data/venue-coordinates.json", "data/live-events.json", "data/venues.json"):
            with self.subTest(path=path):
                self.publish_behind_tip(path, False)


if __name__ == "__main__":
    unittest.main()
