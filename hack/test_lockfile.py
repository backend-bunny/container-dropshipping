import json
from pathlib import Path
import tempfile
import unittest

import lockfile


def write(path, checksum, arch, names):
    lock = {
        "config": {"name": "apko.yaml", "checksum": checksum},
        "contents": {"packages": [
            {"name": n, "architecture": arch, "url": f"https://example/{arch}/{n}.apk"}
            for n in names
        ]},
    }
    path.write_text(json.dumps(lock))


class CombineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_combines_archs(self):
        write(self.dir / "x", "sha256-a", "x86_64", ["pkg"])
        write(self.dir / "a", "sha256-a", "aarch64", ["pkg", "extra"])
        out = self.dir / "out"
        lockfile.combine(out, self.dir / "x", self.dir / "a")
        packages = json.loads(out.read_text())["contents"]["packages"]
        self.assertEqual(
            [(p["name"], p["architecture"]) for p in packages],
            [("pkg", "x86_64"), ("pkg", "aarch64"), ("extra", "aarch64")],
        )

    def test_rejects_different_configs(self):
        write(self.dir / "x", "sha256-a", "x86_64", ["pkg"])
        write(self.dir / "a", "sha256-b", "aarch64", ["pkg"])
        with self.assertRaises(SystemExit):
            lockfile.combine(self.dir / "out", self.dir / "x", self.dir / "a")

    def test_rejects_repeated_arch(self):
        write(self.dir / "x", "sha256-a", "x86_64", ["pkg"])
        write(self.dir / "y", "sha256-a", "x86_64", ["pkg"])
        with self.assertRaises(SystemExit):
            lockfile.combine(self.dir / "out", self.dir / "x", self.dir / "y")


if __name__ == "__main__":
    unittest.main()
