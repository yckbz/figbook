import unittest

from figbook.names import internal_names, mentions


class InternalNames(unittest.TestCase):
    def names(self, text):
        return sorted(internal_names(text))

    def test_names_next_to_paths_and_commands(self):
        for text, names in (("- Raw data: hpc1:/data/clin.h5", ["hpc1"]),
                            ("服务器 hpc1：/home/ann/run/x.npz", ["hpc1"]),
                            ("copied from ann@login.hpc.edu:/home/ann/x", ["ann", "login.hpc.edu"]),
                            ("scp hpc1:run/x.npz .", ["hpc1"]),
                            ("rsync -av ann@tianhe:~/run/ .", ["ann", "tianhe"]),
                            ("ssh -p 22 gpu-a", ["gpu-a"]),
                            ("#SBATCH --mail-user=ann@uni.edu.cn", ["ann", "uni.edu.cn"]),
                            ("hpc1 上的 /home/ann/run/x.npz", ["hpc1"]),
                            ("在集群 hpc1 上运行", ["hpc1"]),
                            ("run on server node07.", ["node07"])):
            with self.subTest(text):
                self.assertEqual(self.names(text), names)

    def test_what_only_looks_similar(self):
        for text in ("usage: /a/b", "Minv.T@x + (a @ b)", "1.724A@tilt=90", "@property", "{d}:/a/b/c", "C:/data/x.csv",
                     "http://x.org/a/b", "the cluster Cu52 and the host HEK293", "在服务器 Cu52/iter7 下运行", "x@self.weight",
                     "slices[1:/2]", "run on iter4"):
            with self.subTest(text):
                self.assertEqual(self.names(text), [])

    def test_mentions_are_whole_words_with_their_lines(self):
        text = "# run on hpc1\nhpc10 = 1\nshpc1 = 'hpc1_a'\n"
        self.assertEqual(list(mentions({"hpc1", "ann"}, text)), [("hpc1", 1), ("hpc1", 3)])
        self.assertEqual(list(mentions(set(), text)), [])


if __name__ == "__main__":
    unittest.main()
