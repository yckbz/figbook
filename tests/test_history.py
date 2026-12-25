import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from figbook import FigError
from figbook.history import History


class Versions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.history = History(self.root)

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def test_versions_are_numbered_and_come_back_whole(self):
        a = self.root / "data/a"
        self.write("data/a/README.md", "one")
        self.write("data/a/p.dat", "1")
        self.assertEqual(self.history.save(a, ["README.md", "p.dat"], "first"), ["README.md", "p.dat"])
        self.write("data/a/p.dat", "2")
        self.assertEqual(self.history.save(a, ["README.md", "p.dat"], "new data"), ["p.dat"])
        first, second = self.history.versions(a)
        self.assertEqual([(v.number, v.note) for v in (first, second)], [(1, "first"), (2, "new data")])
        self.history.extract(a, first, self.root / "fig-draft/a-v1")
        self.assertEqual(self.read("fig-draft/a-v1/p.dat"), "1")
        self.assertEqual(self.read("data/a/p.dat"), "2")

    def test_nothing_changed_adds_no_version(self):
        self.write("a/README.md", "x")
        self.history.save(self.root / "a", ["README.md"], "first")
        self.assertEqual(self.history.save(self.root / "a", ["README.md"], "again"), [])
        self.assertEqual(len(self.history.versions(self.root / "a")), 1)

    def test_a_version_holds_only_the_files_listed_then(self):
        a = self.root / "a"
        for name in ("README.md", "old.dat", "new.dat"):
            self.write(f"a/{name}", name)
        self.history.save(a, ["README.md", "old.dat"], "first")
        self.assertEqual(self.history.save(a, ["README.md", "new.dat"], "second"), ["new.dat", "old.dat"])
        self.history.extract(a, self.history.versions(a)[1], self.root / "out")
        self.assertEqual(sorted(p.name for p in (self.root / "out").iterdir()), ["README.md", "new.dat"])
        self.assertTrue((a / "old.dat").exists())

    def test_nested_figure_folders_have_separate_versions(self):
        outer, inner = self.root / "m", self.root / "m/solvent"
        for path in ("m/README.md", "m/sub/a.dat", "m/solvent/README.md", "m/solvent/b.dat"):
            self.write(path, path)
        self.history.save(inner, ["README.md", "b.dat"], "inner")
        self.history.save(outer, ["README.md", "sub/a.dat"], "outer")
        self.assertEqual([v.note for v in self.history.versions(outer)], ["outer"])
        self.assertEqual([v.note for v in self.history.versions(inner)], ["inner"])
        self.history.extract(outer, self.history.versions(outer)[0], self.root / "out")
        files = sorted(p.relative_to(self.root / "out").as_posix() for p in (self.root / "out").rglob("*") if p.is_file())
        self.assertEqual(files, ["README.md", "sub/a.dat"])

    def test_names_that_git_would_treat_specially(self):
        folder = self.root / "图 [1]"
        for name in ("README.md", "a*b.dat", ":x.dat"):
            self.write(f"图 [1]/{name}", name)
        self.history.save(folder, ["README.md", "a*b.dat", ":x.dat"], "原样保存")
        [version] = self.history.versions(folder)
        self.assertEqual(version.note, "原样保存")
        self.history.extract(folder, version, self.root / "out")
        self.assertEqual(self.read("out/a*b.dat"), "a*b.dat")

    def test_the_users_repository_is_not_touched(self):
        def git(*arguments):
            return subprocess.run(["git", *arguments], cwd=self.root, check=True, capture_output=True, text=True).stdout
        git("init", "-q")
        self.write(".gitignore", "*.dat\n")
        self.write("a/README.md", "x")
        self.write("a/p.dat", "1")
        git("add", ".gitignore")
        # As inside one of the user's git hooks
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.root / ".git"), "GIT_INDEX_FILE": str(self.root / ".git/index")}):
            self.history.save(self.root / "a", ["README.md", "p.dat"], "first")
        self.assertEqual(git("status", "--short").splitlines(), ["A  .gitignore", "?? a/"])
        self.history.extract(self.root / "a", self.history.versions(self.root / "a")[0], self.root / "fig-draft/a")
        self.assertEqual(self.read("fig-draft/a/p.dat"), "1")

    def test_git_attributes_of_the_project_do_not_change_what_is_saved(self):
        # With Git LFS, a filter like this one replaces the data by a pointer
        self.write("home/.gitconfig", '[filter "lfs"]\n\tclean = echo pointer\n\trequired = true\n')
        self.write(".gitattributes", "*.dat filter=lfs export-ignore\n")
        self.write("a/README.md", "x")
        self.write("a/p.dat", "1\r\n")
        with mock.patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            self.history.save(self.root / "a", ["README.md", "p.dat"], "first")
            self.history.extract(self.root / "a", self.history.versions(self.root / "a")[0], self.root / "out")
        self.assertEqual((self.root / "out/p.dat").read_bytes(), (self.root / "a/p.dat").read_bytes())

    def test_change_that_leaves_size_and_time_stamp_alone(self):
        # Two drafts written within one second, on a system or network drive that tells git no more
        self.write("home/.gitconfig", "[core]\n\tcheckStat = minimal\n\ttrustctime = false\n")
        with mock.patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            for text in ("1", "2"):
                self.write("a/README.md", text)
                os.utime(self.root / "a/README.md", (1_700_000_000, 1_700_000_000))
                self.assertEqual(self.history.save(self.root / "a", ["README.md"], text), ["README.md"])

    def test_several_saves_at_the_same_time(self):
        folders = [self.root / f"fig{i}" for i in range(8)]
        for folder in folders:
            self.write(f"{folder.name}/README.md", folder.name)
        with ThreadPoolExecutor(8) as pool:
            changed = list(pool.map(lambda folder: History(self.root).save(folder, ["README.md"], "x"), folders))
        self.assertEqual(changed, [["README.md"]] * 8)
        for folder in folders:
            [version] = self.history.versions(folder)
            self.history.extract(folder, version, self.root / "out" / folder.name)
            self.assertEqual(self.read(f"out/{folder.name}/README.md"), folder.name)
            self.assertEqual(self.history.save(folder, ["README.md"], "again"), [])

    def test_blank_note(self):
        self.write("a/README.md", "x")
        self.history.save(self.root / "a", ["README.md"], " \n")
        self.assertEqual([v.note for v in self.history.versions(self.root / "a")], ["saved"])

    def test_note_is_kept_as_typed_whatever_the_user_configured(self):
        self.write("home/.gitconfig", "[commit]\n\tcleanup = strip\n")
        self.write("a/README.md", "x")
        with mock.patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            self.history.save(self.root / "a", ["README.md"], "#2 from the referee")
        self.assertEqual([v.note for v in self.history.versions(self.root / "a")], ["#2 from the referee"])

    def test_mark_keeps_the_figure_numbers(self):
        self.write("figures.txt", "Fig 1 = a/x\n")
        self.history.mark("export-1")
        shown = subprocess.run(["git", f"--git-dir={self.root}/.fighistory", "show", "export-1:figures.txt"],
                               check=True, capture_output=True, text=True).stdout
        self.assertEqual(shown, "Fig 1 = a/x\n")

    def test_no_history_yet(self):
        self.assertEqual(self.history.versions(self.root / "a"), [])
        self.assertFalse((self.root / ".fighistory").exists())

    def test_missing_git_is_explained(self):
        self.write("a/README.md", "x")
        with mock.patch.dict(os.environ, {"PATH": ""}), self.assertRaisesRegex(FigError, "git is not installed"):
            self.history.save(self.root / "a", ["README.md"], "first")


if __name__ == "__main__":
    unittest.main()
