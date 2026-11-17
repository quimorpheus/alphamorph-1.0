"""tools/verify_release.py: the manifest verifies on an untouched tree and a changed file is reported (negative control)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "releases")) and any(
    os.path.exists(os.path.join(ROOT, "releases", d, "EXPORT-MANIFEST.json")) for d in os.listdir(os.path.join(ROOT, "releases"))),
    "no manifest in this checkout")
class ReleaseManifest(unittest.TestCase):
    def _run(self, root):
        return subprocess.run([sys.executable, os.path.join(root, "tools", "verify_release.py")], capture_output=True, text=True)

    def test_untouched_tree_verifies(self):
        r = self._run(ROOT)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_negative_control_modified_file_is_reported(self):
        d = tempfile.mkdtemp()
        dst = os.path.join(d, "t")
        shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "scratch"))
        with open(os.path.join(dst, "README.md"), "a") as f:
            f.write("\nmodified\n")
        r = self._run(dst)
        self.assertEqual(r.returncode, 1)
        self.assertIn("hash differs: README.md", r.stdout)
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
