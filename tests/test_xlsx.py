import tempfile
import unittest
from pathlib import Path

from figbook.xlsx import Sheet, write_workbook

from .reading import read_workbook


class Workbook(unittest.TestCase):
    def write(self, *sheets):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "book.xlsx"
            write_workbook(path, sheets)
            return read_workbook(path)

    def column(self, *values):
        rows = self.write(Sheet("s", ["x"], [[v] for v in values]))["s"][1:]
        return [row.get("A") for row in rows]

    def test_numbers_become_numbers(self):
        self.assertEqual(self.column("1", "-2.50", "+3.4e-05", ".5", "6.", "1E3"), [1, -2.5, 3.4e-05, .5, 6, 1000])

    def test_missing_values_do_not_turn_a_column_into_text(self):
        self.assertEqual(self.column("1.5", "nan", "", "NA"), [1.5, "nan", None, "NA"])

    def test_codes_and_names_stay_exactly_as_written(self):
        for values in (["SEPT1", "MARCH1"], ["007", "012"], ["1234567890123456789", "1"], ["2310009E13", "1"],
                       ["=1+1", "2"], ["1e999", "1"], ["a & b <c>", "\u6cbb\u7597\u7ec4"]):
            self.assertEqual(self.column(*values), values)

    def test_values_that_keep_a_column_from_being_numbers(self):
        rows = [["1", "a", "007", "1", ""], ["2", "b", "012", "<0.1", "3"], ["nan", "3", "100", "2", "4"]]
        self.assertEqual(Sheet("s", ["n", "name", "code", "p", "gap"], rows).strays(), {"p": ["<0.1"]})
        self.assertEqual(Sheet("s", ["a"], [["1", "x"], ["2"], ["3", "4"], ["-"]]).strays(), {"a": ["-"]})

    def test_control_characters_do_not_break_the_file(self):
        self.assertEqual(self.column("a\x00b\x1f", "tab\there"), ["ab", "tab\there"])

    def test_sheet_names_are_made_acceptable(self):
        long = "cd " + "x" * 40
        book = self.write(Sheet("a/b", ["x"], [["1"]]), Sheet("A_B", ["x"], [["1"]]), Sheet(long, ["x"], [["1"]]),
                          Sheet(long, ["x"], [["1"]]), Sheet("''", ["x"], [["1"]]))
        self.assertEqual(list(book), ["a_b", "A_B_2", long[:31], long[:28] + "_2", "Sheet"])

    def test_more_than_26_columns(self):
        names = [f"c{i}" for i in range(30)]
        [header, row] = self.write(Sheet("s", names, [[str(i) for i in range(30)]]))["s"]
        self.assertEqual((header["Z"], header["AA"], header["AD"], row["AD"]), ("c25", "c26", "c29", 29))

    def test_rows_longer_than_the_header(self):
        self.assertEqual(self.write(Sheet("s", ["a"], [["1", "2"]]))["s"][1], {"A": 1, "B": 2})

    def test_limits_of_excel(self):
        self.assertTrue(Sheet("s", ["a"], [["1"]] * 1_048_575).fits)
        self.assertFalse(Sheet("s", ["a"], [["1"]] * 1_048_576).fits)


if __name__ == "__main__":
    unittest.main()
