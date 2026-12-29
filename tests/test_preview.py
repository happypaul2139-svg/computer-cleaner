"""Verify previews and Finder dispatch without accessing personal files."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import finder
import scan
from inspect_item import inspect_item


class PreviewTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/"文件 1, 2.txt"
        self.path.write_text("核对内容"*2000,encoding="utf8")
        self.row=dict(path=str(self.path), size=self.path.stat().st_size,key=scan.identity(self.path))

    def test_excerpt_and_changed_file(self):
        self.assertEqual(inspect_item(self.row)["excerpt"],"核对内容"*750)
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            inspect_item(self.row)

    def test_missing(self):
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            inspect_item(self.row)

    @patch.object(finder.subprocess,"run")
    def test_exact_finder_argument_and_fallback(self, run):
        run.return_value=subprocess.CompletedProcess([],0)
        self.assertEqual(finder.select_in_finder(self.path),"accepted")
        self.assertEqual(run.call_args.args[0][-1],str(self.path))
        run.return_value=subprocess.CompletedProcess([],1)
        self.assertEqual(finder.select_in_finder(self.path),"requested")
        self.assertEqual(run.call_args.args[0],["/usr/bin/open","-R",str(self.path)])
