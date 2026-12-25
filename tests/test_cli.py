import datetime
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .drawing import draw, make_figure, script

FIG = Path(__file__).resolve().parent.parent / "fig.py"


class CommandLine(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def fig(self, *arguments, code=0, cwd=None):
        done = subprocess.run([sys.executable, str(FIG), *arguments], cwd=cwd or self.root, capture_output=True,
                              text=True, encoding="utf-8")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stdout if code == 0 else done.stderr

    def test_from_draft_to_package_and_back_to_an_old_version(self):
        draft = make_figure(self.root / "fig-draft/曲线 1")
        out = self.fig("save", "fig-draft/曲线 1", "--to", "figures/曲线 1", "-m", "first")
        self.assertIn("Saved figures/曲线 1 as version 1\n", out)
        self.assertIn("no figure number yet", out)
        (self.root / "figures.txt").write_text("Fig 2b = figures/曲线 1/curve\n", encoding="utf-8")

        (draft / "plot.py").write_text(script(scale=2))
        draw(draft)
        out = self.fig("save", ".", "--to", "../../figures/曲线 1", "-m", "brighter", cwd=draft)
        self.assertIn("as version 2 (changed: curve.png, plot.py)\n  Fig 2b\n", out)

        lines = self.fig("old", "fig 2b").splitlines()
        self.assertTrue(lines[0].endswith("brighter") and lines[1].endswith("first"), lines)
        out = self.fig("old", "Fig 2b", "1")
        self.assertIn("fig.py save 'fig-draft/曲线 1-v1' --to 'figures/曲线 1'", out)
        self.assertIn("as version 3", self.fig("save", "fig-draft/曲线 1-v1", "--to", "figures/曲线 1"))

        today = datetime.date.today().isoformat()
        self.assertIn(f"Exported 1 pictures to fig-export/{today}\n", self.fig("export"))
        self.assertIn(f"fig-export/{today}-2\n", self.fig("export", cwd=self.root / "figures"))

    def test_several_existing_folders_at_once(self):
        make_figure(self.root / "a")
        make_figure(self.root / "b")
        make_figure(self.root / "c")
        for name in "ab":
            (self.root / name / "plot.py").write_text(script(scale=3))
        error = self.fig("save", "a", "b", "c", code=1)
        self.assertIn("a: curve differs", error)
        self.assertTrue((self.root / "fig-draft/redrawn/a/curve.png").is_file())
        self.assertTrue((self.root / "fig-draft/redrawn/b/curve.png").is_file())
        self.assertIn("c is the same as version 1", self.fig("save", "c"))

    def test_problems_in_the_table_of_numbers_do_not_block_saving(self):
        make_figure(self.root / "a")
        (self.root / "figures.txt").write_text("what is this\n")
        self.assertIn("Note: figures.txt line 1 is not", self.fig("save", "a"))

    def test_mistakes_get_an_explanation(self):
        make_figure(self.root / "a")
        self.assertIn("there is no folder", self.fig("save", "nowhere", code=1))
        self.assertIn("a has no saved versions", self.fig("old", "a", code=1))
        self.assertIn("neither a figure folder nor a number", self.fig("old", "Fig 9", code=1))
        self.assertIn("figures.txt has no figures yet", self.fig("export", code=1))
        self.assertIn("Run this from the top folder", self.fig("save", ".", code=1, cwd=self.root / "a"))
        self.fig("save", "a")
        self.assertIn("a has versions 1 to 1", self.fig("old", "a", "7", code=1))


if __name__ == "__main__":
    unittest.main()
