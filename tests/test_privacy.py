import time
import unittest

from figbook.privacy import hide_paths, hide_paths_in_bytes, outside_paths


class HidePaths(unittest.TestCase):
    def check(self, before, after):
        self.assertEqual(hide_paths(before), after)
        self.assertEqual(hide_paths(after), after)          # hiding twice changes nothing more

    def unchanged(self, *texts):
        for text in texts:
            with self.subTest(text):
                self.assertEqual(hide_paths(text), text)

    def test_absolute_paths_keep_only_the_last_name(self):
        self.check('d = load("/home/ann/work/a.npz")', 'd = load("RAW_DATA/a.npz")')
        self.check("ROOT = '/public1/grp/x/'", "ROOT = 'RAW_DATA/x'")
        self.check("读取 /lustre/grp/run_1/ds.npz，共 3 列", "读取 RAW_DATA/ds.npz，共 3 列")
        self.check("open('~/data/a.csv')", "open('RAW_DATA/a.csv')")
        self.check("PATH=/home/ann/bin:/home/ann/lib:$PATH", "PATH=RAW_DATA/bin:RAW_DATA/lib:$PATH")
        self.check("export LD_PATH=$LD_PATH:/home/ann/lib", "export LD_PATH=$LD_PATH:RAW_DATA/lib")
        self.check("#!/home/ann/env/bin/python", "#!RAW_DATA/python")

    def test_temporary_folders_are_outside_data(self):
        self.check("read('/tmp/a.csv')", "read('RAW_DATA/a.csv')")
        self.check("read('/var/folders/x1/T/a.csv')", "read('RAW_DATA/a.csv')")

    def test_quoted_paths_may_contain_spaces(self):
        self.check('open("/Users/ann/My Data/a b.csv")', 'open("RAW_DATA/a b.csv")')
        self.check("""f'/home/ann/{d["run"]}/a.npz'""", """f'RAW_DATA/{d["run"]}/a.npz'""")

    def test_server_names_go_with_the_path(self):
        self.check("on hpc1:/scratch/grp/tcga/clin.h5", "on RAW_DATA/clin.h5")
        self.check("服务器 hpc1：/home/ann/run/x.npz", "服务器 RAW_DATA/x.npz")
        self.check("原始数据：/home/ann/run/x.npz", "原始数据：RAW_DATA/x.npz")
        self.check("- Raw data: login.hpc.edu.cn:/lab7/ann/x.npz", "- Raw data: RAW_DATA/x.npz")
        self.check("open('10.1.2.3:/lab7/ann/x.npz')", "open('RAW_DATA/x.npz')")
        self.check("服务器my_hpc:/lab7/ann/x.npz", "服务器RAW_DATA/x.npz")
        self.unchanged("http://localhost:8080/a/b", "来源:x/y/z")

    def test_home_folders_do_not_leave_the_user_name(self):
        self.check("cd /home/ann", "cd RAW_DATA")
        self.check("ROOT = '/public1/home/ann/'", "ROOT = 'RAW_DATA'")
        self.check("在 /Users/ann目录下", "在 RAW_DATA目录下")
        self.check(r"cd C:\Users\ann", "cd RAW_DATA")

    def test_logins_go_with_the_path(self):
        self.check("scp ann@login.hpc.edu:/home/ann/run/a.npz .", "scp RAW_DATA/a.npz .")
        self.check("'ann@hpc:~/run/a.npz'", "'RAW_DATA/a.npz'")

    def test_files_in_other_encodings_and_binary_files(self):
        self.assertEqual(hide_paths_in_bytes("# 数据 /home/ann/run/a.npz\n".encode("gbk")),
                         "# 数据 RAW_DATA/a.npz\n".encode("gbk"))
        self.assertEqual(hide_paths_in_bytes(b"\0/home/ann/run/x"), b"\0/home/ann/run/x")
        self.assertEqual(hide_paths_in_bytes(b"\xb5m /home/ann/run/x\xff"), b"\xb5m RAW_DATA/x\xff")

    def test_format_fields_in_the_name_survive(self):
        self.check('f"/home/ann/run/{p}_w{k}.npz"', 'f"RAW_DATA/{p}_w{k}.npz"')

    def test_windows_paths(self):
        self.check(r"open(r'C:\Users\ann\a.csv')", "open(r'RAW_DATA/a.csv')")
        self.check(r"see D:\lab\x\b.csv", "see RAW_DATA/b.csv")

    def test_paths_right_after_chinese_text_or_brackets(self):
        self.check("服务器/home/ann/run/x.npz", "服务器RAW_DATA/x.npz")
        self.check("数据在/data1/ann/x.npz，共3列", "数据在RAW_DATA/x.npz，共3列")
        self.check("路径“/lab7/ann/x.npz”", "路径“RAW_DATA/x.npz”")
        self.check('路径"/lab7/ann/x.npz"', '路径"RAW_DATA/x.npz"')
        self.check("(hpc1)/home/ann/run/x.npz", "(hpc1)RAW_DATA/x.npz")
        self.check("${DATA:-/home/ann/run/x}", "${DATA:-RAW_DATA/x}")

    def test_division_is_not_a_path(self):
        self.unchanged("y = (a + b)/n/dt", "w = x[0]/2/np.pi", "z = (a - b)/data/std", "a = b/c/d/e",
                       "k = A'/n/dt*B'", "r = $x/$y/$z")

    def test_units_and_labels_are_not_paths(self):
        self.unchanged("ax.set_ylabel('N(E)/cm/s')", r"'$\Delta G$/kJ/mol'", "'g/mol/K'", "'转化率/mol/g/h'",
                       "'能量（eV）/atom/step'", "km/s/Mpc", "10 %/min/mg", "训练/验证/测试")

    def test_relative_paths_are_left_alone(self):
        self.unchanged('f"{HERE}/data/points.csv"', "cp ${DIR}/run1/a.npz .", 'cp "$DIR"/run1/a.npz "$OUT"',
                       "'data/points.csv'", "../script/run.py", "glob('*/data/*.csv')", "'{}/run/{}'.format(a, b)")

    def test_names_inside_data_files_are_not_paths(self):
        self.unchanged("C(/C=C/Cl)=O", "f['/particles/all/position']", "f[f'/run{i}/energy']")

    def test_everything_else_is_left_alone(self):
        self.unchanged("#!/usr/bin/env python3", "font = '/System/Library/Fonts/Arial.ttf'",
                       "https://doi.org/10.1038/s41586/x", "'//'", "'////'", "x = '/'", "sep='\\t'",
                       "'/'.join(a)", "name.split('/data/')", "write('/show page\\n')")

    def test_outside_paths_come_with_line_numbers(self):
        self.assertEqual(outside_paths("x = (a)/n/dt\nd = f('/home/ann/work/a.npz')\n"),
                         [(2, "/home/ann/work/a.npz")])

    def test_long_lines_take_no_longer_than_short_ones(self):
        start = time.perf_counter()
        for text in ("a" * 500_000, "a." * 250_000, "/a" * 100_000, "x/a" * 100_000, "'" * 300_000, "'/a/" * 50_000):
            hide_paths(text)
        self.assertLess(time.perf_counter() - start, 5)


if __name__ == "__main__":
    unittest.main()
