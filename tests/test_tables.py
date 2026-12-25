import random
import re
import tempfile
import unittest
from pathlib import Path

from figbook.tables import is_number, is_table, read_table


class ReadTable(unittest.TestCase):
    def read(self, name, content):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / name
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
            return read_table(path)

    def test_dat_takes_names_from_the_last_comment(self):
        table = self.read("a.dat", "# 150 configurations, 300 K\n# conf q pB\nc1 0.5 0.4\nc2 +1e-3 nan\n")
        self.assertEqual(table.columns, ["conf", "q", "pB"])
        self.assertEqual(table.rows, [["c1", "0.5", "0.4"], ["c2", "+1e-3", "nan"]])
        self.assertEqual(table.notes, ["150 configurations, 300 K"])
        self.assertIsNone(table.problem)

    def test_comment_that_announces_the_names(self):
        for name, comment, row in (
                ("a.dat", "# columns: x y", "1 2"), ("a.dat", "# Columns : x, y", "1 2"),
                ("a.dat", "# 列名：x y", "1 2"), ("a.csv", "# columns: x,y", "1,2"),
                ("a.csv", "# columns: x,y", "c1,2"), ("a.tsv", "# column: x\ty", "1\t2")):
            with self.subTest(comment):
                table = self.read(name, f"# 300 K\n{comment}\n{row}\n")
                self.assertEqual((table.columns, len(table.rows)), (["x", "y"], 1))
                self.assertEqual((table.notes, table.problem), (["300 K"], None))

    def test_announced_names_must_fit_the_columns(self):
        for comment in ("columns: x y", "columns:", "columns: see the README file"):
            table = self.read("a.dat", f"# {comment}\n1 2 3\n")
            self.assertIn("just the 3 names", table.problem)
            self.assertEqual(table.notes, [comment])
        table = self.read("a.csv", "# columns: see README\ngene,n\nA,1\n")
        self.assertEqual((table.columns, table.notes), (["gene", "n"], ["columns: see README"]))

    def test_announced_names_do_not_depend_on_the_number_of_rows(self):
        for name, comment, d in (("a.csv", "columns:id,value", ","), ("a.csv", "columns: sample id,value", ","),
                                 ("a.tsv", "列名：编号\t值", "\t"), ("a.dat", "columns: id value", " ")):
            for count in (1, 2, 100):
                with self.subTest(comment=comment, count=count):
                    rows = [[f"c{i}", str(i)] for i in range(count)]
                    table = self.read(name, f"# {comment}\n" + "".join(d.join(row) + "\n" for row in rows))
                    self.assertEqual((table.rows, table.notes, table.problem), (rows, [], None))
                    self.assertEqual(table.columns, re.split("[:：] ?", comment)[1].split(d))

    def test_header_row_below_a_comment_that_explains_it(self):
        """The comment stays a note; no row of names ends up in the data."""
        for name, comment, header, row in (
                ("a.dat", "columns: time temperature", "t T", "1 2"), ("a.dat", "time temperature", "t T", "1 2"),
                ("a.dat", "sample energy", "Sample E", "c1 2"), ("a.csv", "columns: sample,energy", "sample,E", "c1,2"),
                ("a.dat", "columns: time, temperature", "t,T", "1,2"),
                ("a.txt", "列名：时间 温度", "t T", "1 2"), ("a.csv", "columns: time,temperature", "t,T", "1,2"),
                ("a.tsv", "column: time\ttemperature", "t\tT", "1\t2")):
            with self.subTest(name=name, header=header):
                table = self.read(name, f"# {comment}\n{header}\n{row}\n{row}\n")
                cells = [line.replace(",", " ").split() for line in (header, row)]
                self.assertEqual((table.columns, table.rows), (cells[0], [cells[1]] * 2))
                self.assertEqual((table.notes, table.problem), ([comment], None))

    def test_names_in_two_places_are_reported_when_the_file_does_not_tell(self):
        for name, text in (("a.dat", "# conf E\nc1 failed\nc2 1.2\n"), ("a.dat", "# sample energy\nname E\nc2 1.2\n"),
                           ("a.csv", "# columns: conf,E,q\nc1,failed,0.5\nc2,1.2,NA\n"),
                           ("a.dat", "# surface E\nsurface 2\nbulk 3\n"), ("a.dat", "# surface E\nSurface 2\n"),
                           ("a.csv", "# surface,E\nsurface,2\nbulk,3\n"),
                           ("a.dat", "# gene year year\ngene 2019 2020\nA 1 2\n"),
                           ("a.csv", "# columns: gene,year,year\ngene,2019,2020\nA,1,2\n")):
            with self.subTest(text):
                table, lines = self.read(name, text), text.replace(",", " ").splitlines()
                self.assertIn(f'has a first row, "{lines[1]}", that can be data or column names', table.problem)
                self.assertEqual(table.rows, [line.split() for line in lines[1:]])

    def test_following_the_advice_solves_it(self):
        for name, text, columns, count in (
                ("a.dat", "# conf E\nc1 nan\nc2 1.2\n", ["conf", "E"], 2),
                ("a.dat", "# surface_type E\nsurface 2\nbulk 3\n", ["surface_type", "E"], 2),
                ("a.csv", "gene,2019,2020\nA,1,2\n", ["gene", "2019", "2020"], 1),
                ("a.dat", "# gene 2019 2020\nA 1 2\n", ["gene", "2019", "2020"], 1)):
            with self.subTest(text):
                table = self.read(name, text)
                self.assertEqual((table.columns, len(table.rows), table.problem), (columns, count, None))

    def test_value_like_a_column_name_further_down_is_data(self):
        table = self.read("a.dat", "# surface E\nbulk 3\nsurface 2\n")
        self.assertEqual((table.rows, table.problem), ([["bulk", "3"], ["surface", "2"]], None))

    def test_no_number_drops_out_without_a_word(self):
        """Whatever stands in the rows under a comment with the names, even the names themselves."""
        pick = random.Random(1)
        cells = ["t", "gene", "c1", "failed", "NA", "-", "nan", "<1", "1", "2.5", "-3", "2019", "1e-3"]
        for _ in range(3000):
            name, d, start = pick.choice([("a.dat", " ", ""), ("a.dat", " ", "columns: "), ("a.csv", ",", "columns: ")])
            width = pick.randint(1, 4)
            names = [pick.choice(["t", "gene", "E", "2019"]) for _ in range(width)]
            rows = [pick.choices(cells, k=width) for _ in range(pick.randint(1, 4))]
            text = f"# {start}{d.join(names)}\n" + "".join(d.join(row) + "\n" for row in rows)
            table = self.read(name, text)
            if not table.problem:
                kept, written = ([v for row in part for v in row if is_number(v)] for part in (table.rows, rows))
                self.assertEqual(kept, written, text)

    def test_first_row_with_a_missing_number_is_data(self):
        for missing in ("nan", "NA", "n/a", "-", "<0.01", "≥ 5"):
            for name, d in (("a.dat", " "), ("a.csv", ",")):
                if d in missing:
                    continue
                table = self.read(name, f"# columns: conf{d}E\nc1{d}{missing}\nc2{d}1.2\n")
                self.assertEqual((table.columns, table.rows[0], table.problem), (["conf", "E"], ["c1", missing], None))

    def test_words_in_every_column_are_data_below_fitting_names(self):
        table = self.read("a.dat", "# conf state\nc1 failed\nc2 converged\n")
        self.assertEqual((table.columns, len(table.rows), table.problem), (["conf", "state"], 2, None))

    def test_commas_between_and_inside_names(self):
        self.assertEqual(self.read("a.dat", "# x, F(x,y), z\n1 2 3\n").columns, ["x", "F(x,y)", "z"])

    def test_dat_with_extra_words_after_the_names_is_reported(self):
        table = self.read("a.dat", "# run t AB   (state: see script)\nw0 0.5 10\n")
        self.assertEqual(table.columns, ["col1", "col2", "col3"])
        self.assertIn("just the 3 names", table.problem)
        self.assertEqual(table.notes, ["run t AB   (state: see script)"])

    def test_comments_below_the_data_are_notes(self):
        for footer in ("two of 3 runs converged", "end here"):
            table = self.read("a.dat", f"# energies\n# x y\n1 2\n3 4\n# {footer}\n")
            self.assertEqual((table.columns, table.rows), (["x", "y"], [["1", "2"], ["3", "4"]]))
            self.assertEqual((table.notes, table.problem), (["energies", footer], None))

    def test_text_with_a_plain_header_row(self):
        table = self.read("a.txt", "gene score\nTP53 1.2\n")
        self.assertEqual((table.columns, table.rows), (["gene", "score"], [["TP53", "1.2"]]))

    def test_csv_with_quotes_comments_and_byte_order_mark(self):
        table = self.read("a.csv", "\ufeff# lengths in nm\nname,note\nA,\"x, y\"\n")
        self.assertEqual(table.columns, ["name", "note"])
        self.assertEqual(table.rows, [["A", "x, y"]])
        self.assertEqual(table.notes, ["lengths in nm"])

    def test_csv_in_a_chinese_encoding(self):
        self.assertEqual(self.read("a.csv", "组别,值\n对照,1\n".encode("gbk")).rows, [["对照", "1"]])

    def test_csv_with_its_names_in_a_comment(self):
        """As numpy.savetxt writes them."""
        table = self.read("a.csv", "# 300 K\n# x,y\n1,2\n3,nan\n")
        self.assertEqual((table.columns, table.rows), (["x", "y"], [["1", "2"], ["3", "nan"]]))
        self.assertEqual((table.notes, table.problem), (["300 K"], None))
        self.assertEqual(self.read("a.tsv", "# x\ty\nc1\t2\n").columns, ["x", "y"])

    def test_csv_without_names_is_reported_and_loses_no_row(self):
        table = self.read("a.csv", "1,2\n3,4\n")
        self.assertEqual(table.rows, [["1", "2"], ["3", "4"]])
        self.assertIn("has no column names", table.problem)
        self.assertIn("has no column names", self.read("a.csv", "# made on Friday\n1,2\n").problem)
        self.assertIn("has no column names", self.read("a.csv", "#\n1\n2\n").problem)

    def test_numbers_among_the_names_of_a_csv(self):
        for comment in ("expression by year", "300 K, 1 bar, dry"):
            for header in ("gene,2019,2020", ",0,1"):
                table = self.read("a.csv", f"# {comment}\n{header}\nA,1,2\n")
                self.assertEqual((table.columns, table.notes, table.problem), (header.split(","), [comment], None))

    def test_comment_below_csv_data(self):
        table = self.read("a.csv", "colour,n\n#ff0000,1\n# made by hand, twice\n")
        self.assertEqual((table.rows, table.notes), ([["#ff0000", "1"]], ["made by hand, twice"]))

    def test_separator_that_does_not_match_the_suffix(self):
        for name, text in (("a.dat", "# x,y\n1,2\n"), ("a.txt", "x,y\n1,2\n"), ("a.dat", "# x, y\n1, 2\n"),
                           ("a.csv", "# x y\n1 2\n")):
            with self.subTest(text):
                table = self.read(name, text)
                self.assertEqual((table.columns, [[v.strip() for v in row] for row in table.rows], table.problem),
                                 (["x", "y"], [["1", "2"]], None))

    def test_commas_inside_spaced_columns(self):
        table = self.read("a.dat", "# gas ratio\nCO,H2 1,5\nCO2 2,5\n")
        self.assertEqual((table.columns, table.rows), (["gas", "ratio"], [["CO,H2", "1,5"], ["CO2", "2,5"]]))

    def test_typeset_minus_signs_are_read_as_minus(self):
        self.assertEqual(self.read("a.dat", "# name e\nA −1234.5\nB -1\nC 1e−5\n").rows,
                         [["A", "-1234.5"], ["B", "-1"], ["C", "1e-5"]])
        self.assertEqual(self.read("a.csv", "name,e\nA,−1.5\n").rows, [["A", "-1.5"]])
        self.assertEqual(self.read("a.csv", "# x y\n−1 −2\n").rows, [["-1", "-2"]])
        table = self.read("a.csv", "−1,−2\n−3,4\n")
        self.assertEqual(len(table.rows), 2)
        self.assertIn("has no column names", table.problem)

    def test_other_text_keeps_its_minus_sign(self):
        self.assertEqual(self.read("a.csv", "name,n\nCO2 −1 e−,1\n−,2\n").rows, [["CO2 −1 e−", "1"], ["−", "2"]])

    def test_unreadable_text_is_reported(self):
        self.assertIn("neither UTF-8 nor GBK", self.read("a.csv", "x,y\n1,2\n".encode("utf-16")).problem)

    def test_empty_tables_are_reported(self):
        self.assertEqual(self.read("a.dat", "# x y\n").problem, "has no data")
        self.assertEqual(self.read("a.csv", "x,y\n").problem, "has no data")
        self.assertEqual(self.read("a.csv", "# columns: x,y\nx,y\n").problem, "has no data")
        self.assertEqual(self.read("a.dat", "# x y\nx y\n").problem, "has no data")
        self.assertEqual(self.read("a.csv", "").problem, "has no data")
        self.assertIn("has no column names", self.read("genes.txt", "TP53\nBRCA1\n").problem)

    def test_other_formats_are_not_tables(self):
        self.assertFalse(is_table(Path("a.npz")))
        self.assertTrue(is_table(Path("a.CSV")))


if __name__ == "__main__":
    unittest.main()
