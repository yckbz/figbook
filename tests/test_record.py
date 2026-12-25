import sys
import tempfile
import unittest
from pathlib import Path

from figbook import FigError
from figbook.record import read_figures


class ReadFigures(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def write(self, text, *files):
        (self.folder / "README.md").write_text(text, encoding="utf-8")
        for name in files:
            (self.folder / name).write_text("", encoding="utf-8")
        return read_figures(self.folder)

    def test_reads_fields_and_continuation_lines(self):
        [figure] = self.write(
            "# Survival\nany introduction\n\n"
            "- Figure: survival\n- Raw data: hpc1:/data/clin.h5\n- Plot data: points.csv\n"
            "- Method: short follow-up removed\n  band = 95% CI\n- Redraw: python plot.py\n",
            "plot.py", "points.csv")
        self.assertEqual(figure.pictures, ["survival"])
        self.assertEqual(figure["method"], "short follow-up removed\nband = 95% CI")
        self.assertEqual(figure.scripts, ["plot.py"])
        self.assertEqual(figure.data, ["points.csv"])

    def test_any_indentation_continues_a_field(self):
        for indent in ("  ", "\t", " ", "　　"):
            [figure] = self.write(f"- Figure: a\n- Method: mean\n{indent}n = 3\n{indent}band = SEM\n- Redraw: x\n")
            self.assertEqual(figure["method"], "mean\nn = 3\nband = SEM")

    def test_chinese_labels_mean_the_same(self):
        english = self.write("- Figure: a\n- Raw data: r\n- Plot data: d.csv\n- Method: m\n- Redraw: python p.py\n")
        chinese = self.write("- 图：a\n- 原始数据：r\n- 绘图数据：d.csv\n- 口径：m\n- 重画：python p.py\n")
        self.assertEqual(english, chinese)

    def test_one_block_per_script(self):
        figures = self.write("- 图：a b\n- 重画：python one.py\n\n## Another\n\n- 图：c\n- 重画：python two.py\n")
        self.assertEqual([f.pictures for f in figures], [["a", "b"], ["c"]])

    def test_text_outside_blocks_is_ignored(self):
        [figure] = self.write("- Figure: a\n- Method: mean\n\n  indented prose\n- a list item\n  not a field\n")
        self.assertEqual(figure["method"], "mean")

    def test_tolerates_common_ways_of_writing(self):
        [figure] = self.write(
            "- **图**：`a b.png`、c.pdf\n- **Plot data:** x.csv（150 行）, y.dat (one row per point)\n"
            "- redraw: `python plot.py`\n")
        self.assertEqual(figure.pictures, ["a b", "c"])
        self.assertEqual(figure.data, ["x.csv", "y.dat"])
        self.assertEqual(figure.command, "python plot.py")

    def test_names_with_brackets(self):
        [figure] = self.write("- Figure: `map (1)`\n- Plot data: `points (1).csv` (see `other.csv`), run[1].dat\n",
                              "points (1).csv", "run[1].dat", "run1.dat")
        self.assertEqual(figure.pictures, ["map (1)"])
        self.assertEqual(figure.data, ["points (1).csv", "run[1].dat"])

    def test_wildcards_in_a_folder_with_brackets(self):
        folder = self.folder / "fig [1]"
        folder.mkdir()
        (folder / "README.md").write_text("- Figure: a\n- Plot data: *.csv\n", encoding="utf-8")
        (folder / "x.csv").write_text("")
        self.assertEqual(read_figures(folder)[0].data, ["x.csv"])

    def test_wildcards_expand_but_missing_names_stay_visible(self):
        [figure] = self.write("- Figure: a\n- Plot data: frame_*.png lost.csv\n", "frame_1.png", "frame_2.png")
        self.assertEqual(figure.data, ["frame_1.png", "frame_2.png", "lost.csv"])

    def test_hand_made_figure_has_no_command(self):
        for data, redraw in (("无", "无（Illustrator）"), ("none", "None (drawn by hand)")):
            [figure] = self.write(f"- Figure: scheme\n- Plot data: {data}\n- Redraw: {redraw}\n")
            self.assertIsNone(figure.command)
            self.assertEqual(figure.data, [])

    def test_command_arguments_and_data_are_not_scripts(self):
        [figure] = self.write(
            '- Figure: a\n- Plot data: p.dat\n- Redraw: ~/env/bin/python plot.py p.dat out "it6 (γ 1e7)"\n',
            "plot.py", "p.dat")
        self.assertEqual(figure.scripts, ["plot.py"])

    def test_names_that_start_with_a_dot_and_slash(self):
        [figure] = self.write("- Figure: ./a\n- Plot data: ./p.dat\n- Redraw: ./plot.py ./p.dat\n", "plot.py", "p.dat", "a.png")
        self.assertEqual((figure.pictures, figure.data, figure.scripts), (["a"], ["p.dat"], ["plot.py"]))
        self.assertEqual(figure.files, ["README.md", "plot.py", "p.dat", "a.png"])

    def test_files_outside_the_folder_never_belong_to_the_figure(self):
        [figure] = self.write(
            f"- Figure: a\n- Plot data: {sys.executable} ../b.csv\n- Extraction: {sys.executable}\n"
            f"- Redraw: {sys.executable} plot.py ../other.py\n", "plot.py")
        self.assertEqual(figure.scripts, ["plot.py"])
        self.assertEqual(figure.files, ["README.md", "plot.py"])

    def test_files_lists_only_what_belongs_to_the_figure(self):
        [figure] = self.write(
            "- Figure: a\n- Extraction: export.py, run on the server; job.slurm\n- Plot data: p.dat\n"
            "- Redraw: python plot.py\n",
            "plot.py", "p.dat", "export.py", "a.png", "a.pdf", "notes.txt")
        self.assertEqual(figure.files, ["README.md", "plot.py", "export.py", "p.dat", "a.pdf", "a.png"])

    def test_encodings_of_windows_editors(self):
        text = "- 图：curve\n- 口径：三次平均\n\n- 图：map\n"
        for encoding in ("utf-8-sig", "gbk"):
            (self.folder / "README.md").write_bytes(text.encode(encoding))
            first, second = read_figures(self.folder)
            self.assertEqual((first["figure"], first["method"], second["figure"]), ("curve", "三次平均", "map"))
        (self.folder / "README.md").write_bytes(text.encode("utf-16"))
        with self.assertRaisesRegex(FigError, "README.md is neither UTF-8 nor GBK"):
            read_figures(self.folder)

    def test_folder_without_a_block(self):
        self.assertEqual(self.write("# Only a title\n"), [])
        self.assertEqual(read_figures(self.folder / "nowhere"), [])


if __name__ == "__main__":
    unittest.main()
