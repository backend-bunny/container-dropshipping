import json
from pathlib import Path
import tempfile
import unittest

import sources


class MergeTests(unittest.TestCase):
    def test_union_is_sorted_and_order_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            def write(name, names):
                path = Path(tmp) / name
                pkgs = [{"package": n, "version": "1", "license": "MIT", "recipe": "",
                         "sources": [{"url": f"https://example/{n}", "ref": "", "archive": "",
                                      "checksum": "", "pinned": True}]} for n in names]
                path.write_text(json.dumps({"packages": pkgs, "bundled": []}))
                return path

            x, y = write("x", ["glibc", "zlib", "quad"]), write("y", ["zlib", "glibc"])
            sources.merge(Path(tmp) / "1.json", Path(tmp) / "1.md", x, y)
            sources.merge(Path(tmp) / "2.json", Path(tmp) / "2.md", y, x)
            merged = json.loads((Path(tmp) / "1.json").read_text())
            self.assertEqual([p["package"] for p in merged["packages"]], ["glibc", "quad", "zlib"])
            self.assertEqual((Path(tmp) / "1.json").read_bytes(), (Path(tmp) / "2.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
