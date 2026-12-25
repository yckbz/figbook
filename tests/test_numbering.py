import os
import tempfile
import unittest
from pathlib import Path

from figbook.numbering import find_entries, find_figure, find_number, read_numbers
from figbook.project import find_root


class Numbering(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def numbers(self, text):
        (self.root / "figures.txt").write_text(text, encoding="utf-8")
        return read_numbers(self.root)

    def folder(self, path, readme):
        (self.root / path).mkdir(parents=True)
        (self.root / path / "README.md").write_text(readme, encoding="utf-8")

    def test_labels_and_file_tags(self):
        entries, problems = self.numbers(
            "# main text\nFig 2c = a/energy\nFig 4c,d = a/cs   # two panels\nFig. 5a-c = a/x.pdf\n"
            "SI Fig 9 = b/parity\nExtended Data Fig. 1 = c/ed\nFig S3b = c/s\n图 6 = c/t\nGraphical abstract = c/ga\n")
        self.assertEqual(problems, [])
        self.assertEqual([e.tag for e in entries], [
            "Fig2c", "Fig4cd", "Fig5abc", "SIFig9", "ExtendedDataFig1", "FigS3b", "图6", "Graphicalabstract"])
        self.assertEqual(entries[1].label, "Fig 4c,d")
        self.assertEqual(entries[2].picture, os.path.normpath("a/x"))

    def test_duplicates_are_reported_even_when_spelled_differently(self):
        entries, problems = self.numbers("Fig 2a-c = x\nFig. 2b = y\nFig 2d = z\n")
        self.assertEqual([e.tag for e in entries], ["Fig2abc", "Fig2d"])
        self.assertEqual(problems, ["figures.txt line 2: Fig. 2b is already used on line 1"])

    def test_unreadable_line_is_named(self):
        _, [problem] = self.numbers("\nFig 2a data/x\n")
        self.assertIn("line 2 is not", problem)

    def test_encodings_of_windows_editors(self):
        text = "补充图 1 = data/x\n"
        for encoding in ("utf-8-sig", "gbk"):
            (self.root / "figures.txt").write_bytes(text.encode(encoding))
            self.assertEqual([entry.title for entry in read_numbers(self.root)[0]], ["补充图 1"])
        (self.root / "figures.txt").write_bytes(text.encode("utf-16"))
        self.assertEqual(read_numbers(self.root)[0], [])
        self.assertIn("neither UTF-8 nor GBK", read_numbers(self.root)[1][0])

    def test_case_does_not_make_a_different_panel(self):
        _, [problem] = self.numbers("Fig 1a = x\nFig 1A = y\n")
        self.assertIn("already used on line 1", problem)

    def test_thesis_numbers_with_a_dot(self):
        entries, problems = self.numbers("Fig 3.1 = x\nFig 31 = y\nFig 3.1b = z\n")
        self.assertEqual(([entry.tag for entry in entries], problems), (["Fig3-1", "Fig31", "Fig3-1b"], []))

    def test_finds_the_block_even_when_the_picture_sits_in_a_subfolder(self):
        self.folder("co/fes", "- Figure: m1/pair m2/pair\n- Redraw: python p.py\n\n- Figure: other\n")
        [first, second], _ = self.numbers("Fig 1 = co/fes/m2/pair\nFig 2 = co/fes/other\n")
        self.assertEqual(find_figure(self.root, first).command, "python p.py")
        self.assertEqual(find_figure(self.root, second).pictures, ["other"])
        self.assertEqual(find_entries(self.root, self.root / "co/fes"), [first, second])

    def test_a_number_is_found_in_any_spelling(self):
        [first, second], _ = self.numbers("Fig 1a,b = x\nSI Fig 2 = y\n")
        self.assertEqual(find_number(self.root, "fig. 1B"), first)
        self.assertEqual(find_number(self.root, "SIFig2"), second)
        with self.assertRaisesRegex(LookupError, "Fig 1c is neither .*it has Fig 1a,b, SI Fig 2"):
            find_number(self.root, "Fig 1c")

    def test_unregistered_picture_says_what_is_missing(self):
        self.folder("a", "- Figure: x\n")
        [entry], _ = self.numbers("Fig 1 = a/y\n")
        with self.assertRaisesRegex(LookupError, "line 1: a/y is not registered .*- Figure: y"):
            find_figure(self.root, entry)


class Root(unittest.TestCase):
    def test_marker_then_drafts_folder_then_current_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / "p/fig-draft/x").mkdir(parents=True)
            self.assertEqual(find_root(root / "p/fig-draft/x"), root / "p")
            self.assertEqual(find_root(root / "p"), Path.cwd())
            (root / "figures.txt").touch()
            self.assertEqual(find_root(root / "p"), root)


if __name__ == "__main__":
    unittest.main()
