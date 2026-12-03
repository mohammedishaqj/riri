import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from riri import PLATFORMS, cmd_launch


class TestRiri(unittest.TestCase):
    def test_launch_offline_generates_all_platforms(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            readme = p / "README.md"
            readme.write_text("# Demo\nA fast CLI tool.", encoding="utf-8")
            out_dir = p / "out"

            args = SimpleNamespace(
                title="Demo",
                source=str(readme),
                profile=str(p / "missing_profile.json"),
                out=str(out_dir),
                model="llama3.2",
                offline=True,
            )
            self.assertEqual(cmd_launch(args), 0)
            for plat in PLATFORMS:
                self.assertTrue((out_dir / f"{plat}.md").exists())


if __name__ == "__main__":
    unittest.main()
