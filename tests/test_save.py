import shutil
import tempfile
import unittest
from pathlib import Path

from figbook import FigError
from figbook.history import History
from figbook.save import fetch, save

from .drawing import draw, make_figure, script


class Save(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.draft, self.folder = self.root / "fig-draft/curve", self.root / "figures/curve"

    def notes(self):
        return [version.note for version in History(self.root).versions(self.folder)]

    def test_draft_is_kept_with_only_its_own_files(self):
        make_figure(self.draft)
        (self.draft / "scratch.txt").write_text("trial")
        (self.root / "figures.txt").write_text("Fig 1a = figures/curve/curve\n")
        saved = save(self.root, self.draft, self.folder, "first version")
        self.assertEqual((saved.version, saved.labels), (1, ["Fig 1a"]))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         ["README.md", "curve.png", "plot.py", "points.csv"])

    def test_failed_check_leaves_the_figure_folder_alone(self):
        make_figure(self.folder)
        save(self.root, self.folder, self.folder)
        shutil.copytree(self.folder, self.draft)
        (self.draft / "plot.py").write_text(script(scale=3))
        before = (self.folder / "plot.py").read_text()
        with self.assertRaisesRegex(FigError, "(?s)not saved.*fig-draft/curve: curve differs"):
            save(self.root, self.draft, self.folder)
        self.assertEqual((self.folder / "plot.py").read_text(), before)
        self.assertEqual(len(self.notes()), 1)
        self.assertTrue((self.root / "fig-draft/redrawn/fig-draft_curve/curve.png").is_file())

    def test_unsaved_work_in_the_folder_is_backed_up_before_it_is_replaced(self):
        make_figure(self.folder, points="x,y\n7,7\n")
        make_figure(self.draft)
        saved = save(self.root, self.draft, self.folder, "new data")
        self.assertEqual(saved.version, 2)
        self.assertEqual(self.notes(), ["before it was replaced", "new data"])
        old = fetch(self.root, self.folder, History(self.root).versions(self.folder)[0])
        self.assertEqual((old / "points.csv").read_text(), "x,y\n7,7\n")

    def test_outdated_formats_do_not_stay_behind(self):
        make_figure(self.folder)
        (self.folder / "curve.pdf").write_text("old")
        make_figure(self.draft)
        save(self.root, self.draft, self.folder)
        self.assertFalse((self.folder / "curve.pdf").exists())
        old = fetch(self.root, self.folder, History(self.root).versions(self.folder)[0])
        self.assertEqual((old / "curve.pdf").read_text(), "old")

    def test_old_version_returns_through_a_draft(self):
        make_figure(self.folder)
        save(self.root, self.folder, self.folder, "first")
        (self.folder / "points.csv").write_text("x,y\n9,9\n")
        draw(self.folder)
        self.assertEqual(save(self.root, self.folder, self.folder, "second").changed, ["curve.png", "points.csv"])
        draft = fetch(self.root, self.folder, History(self.root).versions(self.folder)[0])
        self.assertEqual(draft, self.root / "fig-draft/curve-v1")
        self.assertEqual((self.folder / "points.csv").read_text(), "x,y\n9,9\n")
        self.assertEqual(save(self.root, draft, self.folder, "back to the first").version, 3)
        self.assertEqual((self.folder / "points.csv").read_text(), "x,y\n1,2\n3,4\n")
        with self.assertRaisesRegex(FigError, "already exists"):
            fetch(self.root, self.folder, History(self.root).versions(self.folder)[0])

    def test_saving_again_without_changes(self):
        make_figure(self.folder)
        save(self.root, self.folder, self.folder)
        saved = save(self.root, self.folder, self.folder)
        self.assertEqual((saved.version, saved.changed), (1, []))

    def test_mistakes_are_explained(self):
        make_figure(self.draft)
        with self.assertRaisesRegex(FigError, "--to"):
            save(self.root, self.draft, self.draft)
        with self.assertRaisesRegex(FigError, "not a folder inside the project"):
            save(self.root, self.draft, self.root.parent / "elsewhere")
        with self.assertRaisesRegex(FigError, "not a folder inside the project"):
            save(self.root, self.draft, self.root)
        (self.draft / "README.md").write_text("# Curve\n")
        with self.assertRaisesRegex(FigError, "(?s)has no figure block.*- Raw data:"):
            save(self.root, self.draft, self.folder)


if __name__ == "__main__":
    unittest.main()
