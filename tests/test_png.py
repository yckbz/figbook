import tempfile
import unittest
from pathlib import Path

from figbook.png import same_picture, software_change

from .drawing import png


class SamePicture(unittest.TestCase):
    def same(self, a, b):
        with tempfile.TemporaryDirectory() as temp:
            one, two = Path(temp, "a.png"), Path(temp, "b.png")
            one.write_bytes(a)
            two.write_bytes(b)
            return same_picture(one, two)

    def test_metadata_does_not_count(self):
        self.assertTrue(self.same(png([[0, 9]]), png([[0, 9]], note="made on Friday")))

    def test_one_pixel_or_a_different_shape_does(self):
        self.assertFalse(self.same(png([[0, 9]]), png([[0, 8]])))
        self.assertFalse(self.same(png([[0, 9]]), png([[0], [9]])))

    def test_damaged_file_differs_from_a_good_one(self):
        good = png([[0, 9] * 50] * 20)
        for length in range(len(good) - 24):          # cut anywhere before the end of the pixels
            self.assertFalse(self.same(good[:length], good))

    def test_change_of_software(self):
        with tempfile.TemporaryDirectory() as temp:
            files = {}
            for name, tag in (("old", "Matplotlib version3.9.4, https://matplotlib.org/"),
                              ("new", "Matplotlib version3.11.2, https://matplotlib.org/"), ("none", "")):
                files[name] = Path(temp, name)
                files[name].write_bytes(png([[0]], software=tag))
            files["text"] = Path(temp, "text")
            files["text"].write_text("tEXtSoftware")
            self.assertEqual(software_change(files["old"], files["new"]), "Matplotlib 3.9.4, now Matplotlib 3.11.2")
            for a, b in (("old", "old"), ("none", "new"), ("old", "none"), ("text", "new")):
                self.assertEqual(software_change(files[a], files[b]), "")

    def test_file_that_is_not_a_png(self):
        self.assertFalse(self.same(png([[0]]), b"not a picture"))


if __name__ == "__main__":
    unittest.main()
