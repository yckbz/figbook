import tempfile
import unittest
from pathlib import Path

from figbook.record import read_figures
from figbook.redraw import check, stage

from .drawing import make_figure, make_versioned_figure, script, upgrade


class Check(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder, self.compare = self.root / "curve", self.root / "compare"

    def problems(self, **changes):
        make_figure(self.folder, **changes)
        return self.check()

    def check(self):
        [figure] = read_figures(self.folder)
        return check(figure, self.compare).problems

    def test_reproducible_figure_has_no_problems(self):
        self.assertEqual(self.problems(), [])
        self.assertFalse(self.compare.exists())

    def test_script_edited_after_drawing(self):
        make_figure(self.folder)
        (self.folder / "plot.py").write_text(script(scale=2))
        [problem] = self.check()
        self.assertIn("curve differs from what its script draws now", problem)
        self.assertTrue((self.compare / "curve.png").is_file())
        self.assertIn(str(self.compare / "curve.png"), problem)

    def test_other_software_is_named_as_a_possible_reason(self):
        make_versioned_figure(self.folder)
        self.assertEqual(self.check(), [])
        with upgrade():
            [problem] = self.check()
        self.assertIn("curve differs from what its script draws now", problem)
        self.assertIn("(Plotlib 3.9, now Plotlib 3.11)", problem)
        self.assertIn("may not be the only reason", problem)

    def test_format_that_the_script_does_not_draw(self):
        make_figure(self.folder)
        (self.folder / "curve.pdf").write_text("drawn some other day")
        [problem] = self.check()
        self.assertIn("curve.pdf is not drawn by the redraw command", problem)

    def test_redrawn_pictures_can_be_collected(self):
        make_figure(self.folder)
        (self.folder / "plot.py").write_text(script(extra="open('curve.svg', 'w').write('new')\n"))
        [figure] = read_figures(self.folder)
        self.assertEqual(check(figure, self.compare, drawn=self.root / "drawn").problems, [])
        self.assertEqual(sorted(p.name for p in (self.root / "drawn").iterdir()), ["curve.png", "curve.svg"])

    def test_script_that_reads_outside_data_is_named_with_its_line(self):
        make_figure(self.folder)
        outside = self.root / "deep/er/points.csv"
        outside.parent.mkdir(parents=True)
        outside.write_text("x,y\n1,2\n3,4\n")
        text = script().replace("'points.csv'", repr(str(outside)))
        (self.folder / "plot.py").write_text(text)
        line = next(i for i, t in enumerate(text.splitlines(), 1) if "deep/er" in t)
        [problem] = self.check()
        self.assertIn("redraw failed", problem)
        self.assertIn(f"plot.py line {line} uses {outside}", problem)

    def test_module_missing_from_the_readme_is_suggested(self):
        make_figure(self.folder)
        (self.folder / "style.py").write_text("")
        (self.folder / "plot.py").write_text("import style\n" + script())
        [problem] = self.check()
        self.assertIn('style.py is in this folder but not listed under "Plot data / 绘图数据"', problem)

    def test_data_missing_from_the_readme_is_suggested(self):
        make_figure(self.folder, **{"Plot data": "other.csv"})
        (self.folder / "other.csv").write_text("x,y\n1,2\n")
        [problem] = self.check()
        self.assertIn("points.csv is in this folder but not listed", problem)

    def test_variable_that_only_existed_in_the_session(self):
        make_figure(self.folder)
        (self.folder / "plot.py").write_text(script(extra="print(adata)\n"))
        [problem] = self.check()
        self.assertIn("NameError: name 'adata' is not defined", problem)

    def test_unknown_program(self):
        make_figure(self.folder, Redraw="no-such-python plot.py")
        [problem] = self.check()
        self.assertIn("write the full path of the program", problem)

    def test_empty_fields_and_missing_files_are_listed_together(self):
        problems = self.problems(Method=None, **{"Plot data": "points.csv lost.csv ../b/c.csv", "Figure": "curve map"})
        self.assertEqual(len(problems), 4)
        self.assertIn('"Method / 口径"', problems[0])
        self.assertIn("lost.csv is listed as plot data but does not exist", problems[1])
        self.assertIn("outside the figure folder", problems[2])
        self.assertIn("map.png does not exist", problems[3])

    def test_table_without_column_names(self):
        make_figure(self.folder, **{"Plot data": "points.csv extra.dat"})
        (self.folder / "extra.dat").write_text("1 2 3\n")
        [problem] = self.check()
        self.assertIn("extra.dat has no column names", problem)

    def test_linked_data_is_reported_because_its_content_would_be_lost(self):
        make_figure(self.folder)
        (self.folder / "points.csv").rename(self.root / "big.csv")
        (self.folder / "points.csv").symlink_to(self.root / "big.csv")
        [problem] = self.check()
        self.assertIn("points.csv is a link", problem)

    def test_hand_made_figure_only_needs_a_picture(self):
        make_figure(self.folder, Redraw="none (assembled in Illustrator)", **{"Plot data": "none"})
        (self.folder / "curve.png").rename(self.folder / "curve.pdf")
        self.assertEqual(self.check(), [])

    def test_stage_hides_paths_in_text_and_keeps_binary_files(self):
        make_figure(self.folder)
        (self.folder / "notes.txt").write_text("from /home/ann/run/raw.npz\n", encoding="utf-8")
        (self.folder / "raw.bin").write_bytes(b"\0/home/ann/run/x")
        [figure] = read_figures(self.folder)
        stage(figure, self.root / "copy", ["notes.txt", "raw.bin"])
        self.assertEqual((self.root / "copy/notes.txt").read_text(encoding="utf-8"), "from RAW_DATA/raw.npz\n")
        self.assertEqual((self.root / "copy/raw.bin").read_bytes(), b"\0/home/ann/run/x")

    def test_stage_refuses_names_that_leave_the_folder(self):
        make_figure(self.folder)
        [figure] = read_figures(self.folder)
        for name in ("../curve/plot.py", str(self.folder / "plot.py")):
            with self.assertRaises(ValueError):
                stage(figure, self.root / "copy", [name])


if __name__ == "__main__":
    unittest.main()
