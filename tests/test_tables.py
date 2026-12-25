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

    def test_empty_tables_are_reported(self):
        self.assertEqual(self.read("a.dat", "# x y\n").problem, "has no data")
        self.assertEqual(self.read("a.csv", "x,y\n").problem, "has no data")

    def test_other_formats_are_not_tables(self):
        self.assertFalse(is_table(Path("a.npz")))
        self.assertTrue(is_table(Path("a.CSV")))


if __name__ == "__main__":
    unittest.main()
