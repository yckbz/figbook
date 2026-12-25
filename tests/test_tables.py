import tempfile
import unittest
from pathlib import Path

from figbook.tables import is_table, read_table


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
        self.assertEqual(self.read("a.csv", "").problem, "has no data")
        self.assertIn("has no column names", self.read("genes.txt", "TP53\nBRCA1\n").problem)

    def test_other_formats_are_not_tables(self):
        self.assertFalse(is_table(Path("a.npz")))
        self.assertTrue(is_table(Path("a.CSV")))


if __name__ == "__main__":
    unittest.main()
