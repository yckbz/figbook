import unittest

from figbook.privacy import hide_paths, hide_paths_in_bytes, outside_paths


class HidePaths(unittest.TestCase):
    def check(self, before, after):
        self.assertEqual(hide_paths(before), after)

    def test_absolute_paths_keep_only_the_last_name(self):
        self.check('d = load("/home/ann/work/a.npz")', 'd = load("RAW_DATA/a.npz")')
        self.check("ROOT = '/public1/home/x/'", "ROOT = 'RAW_DATA/x'")
        self.check("读取 /lustre/grp/run_1/ds.npz，共 3 列", "读取 RAW_DATA/ds.npz，共 3 列")
        self.check("open('~/data/a.csv')", "open('RAW_DATA/a.csv')")
        self.check("on hpc1:/scratch/grp/tcga/clin.h5", "on hpc1:RAW_DATA/clin.h5")

    def test_temporary_folders_are_outside_data(self):
        self.check("read('/tmp/a.csv')", "read('RAW_DATA/a.csv')")
        self.check("read('/var/folders/x1/T/a.csv')", "read('RAW_DATA/a.csv')")

    def test_quoted_paths_may_contain_spaces(self):
        self.check('open("/Users/ann/My Data/a b.csv")', 'open("RAW_DATA/a b.csv")')

    def test_logins_go_with_the_path(self):
        self.check("scp ann@login.hpc.edu:/home/ann/run/a.npz .", "scp RAW_DATA/a.npz .")
        self.check("'ann@hpc:~/run/a.npz'", "'RAW_DATA/a.npz'")

    def test_files_in_other_encodings_and_binary_files(self):
        self.assertEqual(hide_paths_in_bytes("# \u6570\u636e /home/ann/run/a.npz\n".encode("gbk")),
                         "# \u6570\u636e RAW_DATA/a.npz\n".encode("gbk"))
        self.assertEqual(hide_paths_in_bytes(b"\0/home/ann/run/x"), b"\0/home/ann/run/x")

    def test_format_fields_in_the_name_survive(self):
        self.check('f"/home/ann/run/{p}_w{k}.npz"', 'f"RAW_DATA/{p}_w{k}.npz"')

    def test_windows_paths(self):
        self.check(r"open(r'C:\Users\ann\a.csv')", "open(r'RAW_DATA/a.csv')")
        self.check(r"see D:\lab\x\b.csv", "see RAW_DATA/b.csv")

    def test_everything_else_is_left_alone(self):
        for text in ("#!/usr/bin/env python3", "font = '/System/Library/Fonts/Arial.ttf'",
                     "https://doi.org/10.1038/s41586/x", "ax.set_ylabel('g/mol/K')", "a = b / c / d / e",
                     "'data/points.csv'", "../script/run.py", "'//'", "'////'", "km/s/Mpc", "x = '/'",
                     "sep='\\t'"):
            self.check(text, text)

    def test_outside_paths_come_with_line_numbers(self):
        self.assertEqual(outside_paths("import x\nd = f('/home/ann/work/a.npz')\n"),
                         [(2, "/home/ann/work/a.npz")])


if __name__ == "__main__":
    unittest.main()
