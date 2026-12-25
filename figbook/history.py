"""Saved versions of figure folders, kept in a git directory of their own.

The history lives in .fighistory/ and never touches the user's repository, git settings or hooks.
Each commit saves one figure folder and names it in a "Folder:" trailer, so the versions of a folder
are found without being confused by figure folders nested inside it.
"""
from __future__ import annotations

import io
import os
import subprocess
import tarfile
import tempfile
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, List

from . import FigError
from .project import HISTORY, NUMBERS, make_executable
from .record import README, Figure, read_figures

try:
    import fcntl
except ImportError:         # Windows
    fcntl = None

_SETTINGS = {
    "user.name": "figbook",
    "user.email": "figbook@localhost",
    "commit.gpgsign": "false",
    "commit.cleanup": "whitespace",
    "core.hooksPath": os.devnull,
    "core.autocrlf": "false",
    "core.quotepath": "false",
    "gc.auto": "0",
}

# Files are saved byte for byte, whatever the project's .gitattributes say. Git LFS, for one, would
# save a pointer in place of the data.
_ATTRIBUTES = "* -text -filter -ident -working-tree-encoding -export-ignore -export-subst\n"

# The note of versions that only keep what was about to be overwritten. All others passed the check
UNCHECKED = "before it was replaced"


@dataclass(frozen=True)
class Version:
    number: int             # 1 is the oldest
    commit: str
    date: str
    note: str


class History:
    def __init__(self, root: Path):
        self.root = root
        self._git_dir = root / HISTORY

    def save(self, folder: Path, names: Iterable[str], note: str) -> List[str]:
        """Save exactly these files as the new version of a folder. Returns what changed since the
        last version; when nothing did, no version is added."""
        where = self._relative(folder)
        wanted = [f"{where}/{name}" for name in names]
        with self._changing():
            dropped = [path for path in self._own_files(where) if path not in wanted]
            if dropped:
                self._git("rm", "-q", "--cached", "--", *dropped)
            self._git("add", "--force", "--", *wanted)
            changed = self._git("diff", "--cached", "--name-only", "--no-renames", "-z", "--", where)
            if changed:
                self._commit(note.strip() or "saved", f"Folder: {where}")
        return [os.path.relpath(path, where) for path in changed.split("\0") if path]

    def versions(self, folder: Path) -> List[Version]:
        """Oldest first."""
        if not self._has_commits():
            return []
        where = self._relative(folder)
        log = self._git("log", "--reverse", "--date=format:%Y-%m-%d %H:%M",
                        "--format=%H%x1f%ad%x1f%s%x1f%(trailers:key=Folder,valueonly)%x1e")
        entries = [entry.strip("\n").split("\x1f") for entry in log.split("\x1e") if entry.strip()]
        mine = [entry for entry in entries if entry[3].strip() == where]
        return [Version(i, commit, date, note) for i, (commit, date, note, _) in enumerate(mine, 1)]

    def passed(self, figure: Figure, folder: Path) -> bool:
        """Whether some version of `folder` has the same script, data, pictures and command as this
        figure, which may be a draft. Then it passed the check, for only checked figures are saved."""
        versions = [version for version in self.versions(folder) if version.note != UNCHECKED]
        if not versions:
            return False
        where, names = self._relative(folder), figure.drawing
        blobs = self._git("hash-object", "--no-filters", "--", *(str(figure.folder / name) for name in names)).split()
        wanted = set(zip(blobs, (f"{where}/{name}" for name in names)))
        for version in reversed(versions):
            # Lines like "100644 blob 5716ca59...<tab>figures/curve/plot.py"
            listing = self._git("ls-tree", "-r", "-z", version.commit, "--", f"{where}/").split("\0")
            if wanted <= {(line.split()[2], line.split("\t", 1)[1]) for line in listing if line}:
                with tempfile.TemporaryDirectory(prefix="figbook-") as temp:
                    self.extract(folder, version, Path(temp))
                    if any(old.draws_like(figure) for old in read_figures(Path(temp))):
                        return True
        return False

    def extract(self, folder: Path, version: Version, target: Path) -> None:
        """Copy a saved version into another folder."""
        where = self._relative(folder)
        paths = self._own_files(where, version.commit)
        archive = self._git_bytes("archive", "--format=tar", version.commit, "--", *paths)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar.getmembers():
                source = tar.extractfile(member) if member.isfile() else None
                if source:
                    copy = target / os.path.relpath(member.name, where)
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    copy.write_bytes(source.read())
                    if member.mode & 0o100:
                        make_executable(copy)

    def mark(self, name: str) -> None:
        """Tag the present state of all figures and of figures.txt, e.g. when exporting."""
        with self._changing():
            if (self.root / NUMBERS).is_file():
                self._git("add", "--force", "--", NUMBERS)
            self._commit(name)
            self._git("tag", "--force", name)

    def _own_files(self, where: str, commit: str = "") -> List[str]:
        """Saved files of a folder, without those of figure folders nested inside it."""
        listing = (self._git("ls-tree", "-r", "--name-only", "-z", commit, "--", f"{where}/") if commit
                   else self._git("ls-files", "-z", "--", f"{where}/"))
        paths = [path for path in listing.split("\0") if path]
        nested = [os.path.dirname(p) + "/" for p in paths
                  if os.path.basename(p) == README and os.path.dirname(p) != where]
        return [p for p in paths if not p.startswith(tuple(nested))]

    def _commit(self, *paragraphs: str) -> None:
        self._git("commit", "--quiet", "--allow-empty", *(f"--message={text}" for text in paragraphs))

    def _relative(self, folder: Path) -> str:
        return Path(os.path.relpath(folder, self.root)).as_posix()

    @contextmanager
    def _changing(self) -> Iterator[None]:
        """Let one process at a time change the history: an agent may save several figures at once."""
        self._git_dir.mkdir(exist_ok=True)
        # Keeps the history out of the user's own repository
        (self._git_dir / ".gitignore").write_text("*\n", encoding="utf-8")
        with open(self._git_dir / "figbook.lock", "w") as lock:         # closing it releases the lock
            if fcntl:
                with suppress(OSError):         # a drive without locks: git itself refuses what collides
                    fcntl.flock(lock, fcntl.LOCK_EX)
            if not self._exists():
                self._create()
            # git skips files whose size and time stamp it knows. Time stamps can be equal by accident,
            # above all on network drives, so start from an index without any: contents get compared.
            self._git("read-tree", "HEAD" if self._has_commits() else "--empty")
            yield

    def _create(self) -> None:
        attributes = self._git_dir / "info" / "attributes"
        attributes.parent.mkdir(exist_ok=True)
        attributes.write_text(_ATTRIBUTES, encoding="utf-8")
        self._git("init", "--quiet")

    def _exists(self) -> bool:
        return (self._git_dir / "HEAD").is_file()

    def _has_commits(self) -> bool:
        return self._exists() and bool(self._git("rev-list", "--all", "--max-count=1"))

    def _git(self, *arguments: str) -> str:
        return self._git_bytes(*arguments).decode("utf-8", errors="replace")

    def _git_bytes(self, *arguments: str) -> bytes:
        settings = [part for key, value in _SETTINGS.items() for part in ("-c", f"{key}={value}")]
        command = ["git", f"--git-dir={self._git_dir}", f"--work-tree={self.root}", *settings, *arguments]
        # Variables such as GIT_INDEX_FILE are set inside git hooks and would redirect us
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env["GIT_LITERAL_PATHSPECS"] = "1"
        try:
            done = subprocess.run(command, cwd=self.root, env=env, capture_output=True)
        except FileNotFoundError:
            raise FigError("git is not installed; figbook needs it to keep versions") from None
        if done.returncode:
            message = done.stderr.decode("utf-8", errors="replace").strip()
            raise FigError(f"the figure history could not be used (git {arguments[0]}): {message}")
        return done.stdout
