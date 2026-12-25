import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from figbook import FigError
from figbook.export import export
from figbook.history import History
from figbook.save import fetch, save

from .drawing import draw, make_figure, make_versioned_figure, png, readme, script, upgrade
from .reading import read_workbook


class Export(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.target = self.root / "fig-export/2026-01-02"

    def numbers(self, text):
        (self.root / "figures.txt").write_text(text, encoding="utf-8")

    def files(self):
        return sorted(p.relative_to(self.target).as_posix() for p in self.target.rglob("*") if p.is_file())

    def text(self, name):
        return (self.target / name).read_text(encoding="utf-8")

    def test_complete_package(self):
        make_figure(self.root / "data/a")
        make_figure(self.root / "data/b", points="x,y\n5,6\n", Model="iter6 | 4 seeds")
        self.numbers("Fig 1a = data/a/curve\nFig 1b,c = data/b/curve\nSI Fig 2 = data/a/curve\n")
        exported = export(self.root, self.target)
        self.assertEqual((exported.pictures, exported.notices), (3, []))
        self.assertEqual(self.files(), [
            "README.md",
            "code/Fig1a_SIFig2/README.md", "code/Fig1a_SIFig2/plot.py", "code/Fig1a_SIFig2/points.csv",
            "code/Fig1bc/README.md", "code/Fig1bc/plot.py", "code/Fig1bc/points.csv",
            "figures/Fig1a.png", "figures/Fig1bc.png", "figures/SIFig2.png",
            "source_data/Fig1.xlsx", "source_data/SIFig2.xlsx"])
        book = read_workbook(self.target / "source_data/Fig1.xlsx")
        self.assertEqual(list(book), ["Contents", "a points", "bc points"])
        self.assertEqual(book["bc points"], [{"A": "x", "B": "y"}, {"A": 5, "B": 6}])
        self.assertIn("| Fig 1b,c | code/Fig1bc | `", self.text("README.md"))
        self.assertIn("iter6 \\| 4 seeds", self.text("README.md"))

    def test_figures_that_passed_before_are_exported_after_an_upgrade(self):
        for name in ("a", "b"):
            save(self.root, make_versioned_figure(self.root / name), self.root / name)
        self.numbers("Fig 1a = a/curve\nFig 1b = b/curve\n")
        with upgrade():
            exported = export(self.root, self.target)
        [notice] = exported.notices
        self.assertIn("a/curve, b/curve", notice)
        self.assertEqual((self.target / "figures/Fig1a.png").read_bytes(), (self.root / "a/curve.png").read_bytes())
        (self.root / "b/points.csv").write_text("x,y\n1,2\n")
        with upgrade(), self.assertRaisesRegex(FigError, "(?s)nothing exported.*b: curve differs") as caught:
            export(self.root, self.root / "again")
        self.assertNotIn("a: curve", str(caught.exception))

    def test_package_redraws_somewhere_else(self):
        make_figure(self.root / "data/a")
        self.numbers("Fig 1 = data/a/curve\n")
        export(self.root, self.target)
        with tempfile.TemporaryDirectory() as temp:
            moved = Path(temp) / "moved"
            self.target.rename(moved)
            subprocess.run([sys.executable, "plot.py"], cwd=moved / "code/Fig1", check=True)
            self.assertEqual((moved / "code/Fig1/curve.png").read_bytes(), (moved / "figures/Fig1.png").read_bytes())

    def test_script_that_draws_into_a_subfolder_runs_from_the_package(self):
        folder = self.root / "a"
        (folder / "out").mkdir(parents=True)
        (folder / "README.md").write_text(readme(Figure="out/curve"), encoding="utf-8")
        (folder / "plot.py").write_text(script().replace("'curve.png'", "'out/curve.png'"), encoding="utf-8")
        (folder / "points.csv").write_text("x,y\n1,2\n", encoding="utf-8")
        draw(folder)
        self.numbers("Fig 1 = a/out/curve\n")
        export(self.root, self.target)
        # Neither git nor every archive keeps empty folders
        self.assertEqual([p.name for p in (self.target / "code/Fig1/out").iterdir()], [".gitkeep"])
        subprocess.run([sys.executable, "plot.py"], cwd=self.target / "code/Fig1", check=True)

    @unittest.skipIf(os.name == "nt", "Windows has no executable files")
    def test_executable_script_stays_executable(self):
        folder = make_figure(self.root / "a", Redraw="./plot.py")
        (folder / "plot.py").write_text("#!/usr/bin/env python3\n" + script(), encoding="utf-8")
        (folder / "plot.py").chmod(0o755)
        self.numbers("Fig 1 = a/curve\n")
        export(self.root, self.target)
        self.assertIn("- Redraw: ./plot.py\n", self.text("code/Fig1/README.md"))
        subprocess.run("./plot.py", shell=True, cwd=self.target / "code/Fig1", check=True)
        old = fetch(self.root, folder, History(self.root).versions(folder)[0])
        subprocess.run("./plot.py", shell=True, cwd=old, check=True)

    def test_internal_paths_do_not_leave(self):
        folder = self.root / "a"
        make_figure(folder, Extraction="pull.py, run on the server", Environment="/home/ann/envs/plot/bin/python 3.11")
        (folder / "pull.py").write_text("raw = '/home/ann/secret/raw.npz'\n", encoding="utf-8")
        (folder / "points.csv").write_text("# from /home/ann/secret/raw.npz\nx,y\n1,2\n3,4\n", encoding="utf-8")
        (folder / "plot.py").write_text(script().replace("open('points.csv')", "list(open('points.csv'))[1:]"))
        self.numbers("Fig 1 = a/curve\n")
        export(self.root, self.target)
        for name in self.files():
            self.assertNotIn(b"/home/ann", (self.target / name).read_bytes(), name)
        contents = read_workbook(self.target / "source_data/Fig1.xlsx")["Contents"]
        self.assertEqual(contents[1], {"A": "points", "C": "points.csv", "D": "from RAW_DATA/raw.npz"})
        readme = self.text("code/Fig1/README.md")
        self.assertIn(f"- Redraw: {Path(sys.executable).name} plot.py\n", readme)
        self.assertIn("- Raw data: RAW_DATA/raw.npz\n", readme)
        self.assertNotIn("hpc1", readme + self.text("README.md"))

    def test_server_names_that_stay_are_pointed_out(self):
        folder = make_figure(self.root / "a", Extraction="pull.py, run on hpc1")
        (folder / "pull.py").write_text("# needs 2 h on hpc1\nhost = 'hpc1'\n# scp ann@node7:run/x.npz .\n")
        (folder / "points.csv").write_text("# made on hpc1\nx,y\n1,2\n3,4\n", encoding="utf-8")
        (folder / "plot.py").write_text(script().replace("open('points.csv')", "list(open('points.csv'))[1:]"))
        self.numbers("Fig 1 = a/curve\n")
        self.assertEqual(export(self.root, self.target).notices, [
            '"ann" may be the name of a server or account: code/Fig1/pull.py line 3',
            '"hpc1" may be the name of a server or account: code/Fig1/README.md line 3, code/Fig1/points.csv line 1, '
            'code/Fig1/pull.py line 1, and 1 more',
            '"node7" may be the name of a server or account: code/Fig1/pull.py line 3'])

    def test_ordinary_words_are_not_pointed_out_as_servers(self):
        folder = make_figure(self.root / "a", Extraction="pull.py, run on the server",
                             **{"Raw data": "server:/data/ann/clin.h5"})
        (folder / "pull.py").write_text("# python3 /data/ann/pull.py\n", encoding="utf-8")
        self.numbers("Fig 1 = a/curve\n")
        self.assertEqual(export(self.root, self.target).notices, [])
        self.assertIn("- Raw data: RAW_DATA/clin.h5\n", self.text("code/Fig1/README.md"))
        self.assertEqual(self.text("code/Fig1/pull.py"), "# python3 RAW_DATA/pull.py\n")

    def test_every_problem_is_listed_and_nothing_is_written(self):
        make_figure(self.root / "a")
        make_figure(self.root / "b")
        for name in ("a", "b"):
            (self.root / name / "plot.py").write_text(script(scale=5))
        self.numbers("Fig 1a = a/curve\nFig 1b = b/curve\n")
        with self.assertRaises(FigError) as caught:
            export(self.root, self.target)
        self.assertIn("a: curve differs", str(caught.exception))
        self.assertIn("b: curve differs", str(caught.exception))
        self.numbers("Fig 1a = a/curve\nFig 1A = b/curve\nFig 2 = c/x\n")
        with self.assertRaisesRegex(FigError, "(?s)line 2: Fig 1A is already used on line 1.*c/x is not registered"):
            export(self.root, self.target)
        self.assertFalse(self.target.parent.exists())
        self.assertFalse((self.root / ".fighistory").exists())

    def test_hand_made_figures_and_other_data_formats(self):
        folder = self.root / "scheme"
        make_figure(folder, Redraw="无（PPT 拼图）", **{"Plot data": "photo.png"})
        (folder / "photo.png").write_bytes(png([[1]]))
        (folder / "curve.pdf").write_bytes(b"%PDF")
        self.numbers("Fig 1 = scheme/curve\n")
        exported = export(self.root, self.target)
        self.assertEqual(self.files(), ["README.md", "code/Fig1/README.md", "code/Fig1/photo.png", "figures/Fig1.pdf"])
        self.assertIn("photo.png is not a table", exported.notices[0])
        self.assertIn("2 files contain Chinese text", exported.notices[1])
        self.assertTrue(exported.notices[1].endswith(": README.md, code/Fig1/README.md"))

    def test_numbers_that_become_text_are_pointed_out(self):
        make_figure(self.root / "a", **{"Plot data": "points.csv p.csv"})
        (self.root / "a/p.csv").write_text("gene,p\nA,0.5\nB,<0.001\nC,0.2\n")
        self.numbers("Fig 1a = a/curve\n")
        self.assertEqual(export(self.root, self.target).notices, [
            'source_data/Fig1.xlsx, sheet "a p": column "p" is stored as text because of "<0.001"'])

    def test_comment_about_the_header_row_stays_a_note(self):
        tables = {"t.dat": "# columns: time temperature\nt T\n1 2\n",
                  "n.csv": "# columns: sample,energy\nsample,E\nc1,2\n",
                  "i.csv": "# columns:id,value\nc1,2\nc2,3\n"}
        folder = make_figure(self.root / "a", **{"Plot data": ", ".join(["points.csv", *tables])})
        for name, content in tables.items():
            (folder / name).write_text(content, encoding="utf-8")
        self.numbers("Fig 1 = a/curve\n")
        self.assertEqual(export(self.root, self.target).notices, [])
        book = read_workbook(self.target / "source_data/Fig1.xlsx")
        self.assertEqual(book["t"], [{"A": "t", "B": "T"}, {"A": 1, "B": 2}])
        self.assertEqual(book["n"], [{"A": "sample", "B": "E"}, {"A": "c1", "B": 2}])
        self.assertEqual(book["i"], [{"A": "id", "B": "value"}, {"A": "c1", "B": 2}, {"A": "c2", "B": 3}])
        notes = {row["C"]: row.get("D") for row in book["Contents"][1:]}
        self.assertEqual([notes[name] for name in tables],
                         ["columns: time temperature", "columns: sample,energy", None])

    def test_rows_that_may_be_data_or_names_stop_the_export(self):
        folder = make_figure(self.root / "a", **{"Plot data": "points.csv s.dat e.csv"})
        (folder / "s.dat").write_text("# surface E\nsurface 2\nbulk 3\n")
        (folder / "e.csv").write_text("# columns: x,y\nx,y\n")
        self.numbers("Fig 1 = a/curve\n")
        with self.assertRaises(FigError) as caught:
            export(self.root, self.target)
        self.assertIn('s.dat has a first row, "surface 2", that can be data or column names', str(caught.exception))
        self.assertIn("e.csv has no data", str(caught.exception))
        self.assertFalse(self.target.exists())

    def test_table_too_long_for_excel_becomes_csv(self):
        make_figure(self.root / "a")
        self.numbers("Fig 1a = a/curve\n")
        with mock.patch("figbook.xlsx.MAX_ROWS", 2):
            export(self.root, self.target)
        self.assertEqual(self.text("source_data/Fig1_a_points.csv"), "x,y\n1,2\n3,4\n")
        book = read_workbook(self.target / "source_data/Fig1.xlsx")
        self.assertEqual(book["Contents"][1]["A"], "Fig1_a_points.csv")

    def test_exported_state_is_kept_in_the_history(self):
        make_figure(self.root / "a")
        self.numbers("Fig 1 = a/curve\n")
        export(self.root, self.target)
        self.assertEqual([v.note for v in History(self.root).versions(self.root / "a")], ["exported in 2026-01-02"])
        tags = subprocess.run(["git", f"--git-dir={self.root}/.fighistory", "tag"], capture_output=True, text=True).stdout
        self.assertEqual(tags, "export-2026-01-02\n")

    def test_missing_table_of_numbers_and_existing_target(self):
        with self.assertRaisesRegex(FigError, "has no figures yet"):
            export(self.root, self.target)
        with self.assertRaisesRegex(FigError, "already exists"):
            export(self.root, self.root)


if __name__ == "__main__":
    unittest.main()
