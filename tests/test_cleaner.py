import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import scan
import cleaner


class TestCleaner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        patcher = patch.object(scan, "HOME", self.home)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.downloads = self.home/"Downloads"
        self.downloads.mkdir()
        for name in ["one.zip","two.zip","unique.rar","app.dmg","backup.dmg"]:
            (self.downloads/name).write_text("same" if name.endswith(".zip") else name)
        folder = self.home/"Library/xwechat_files/old_backup"
        folder.mkdir(parents=True)
        (folder/"secret.msi").write_bytes(b"test")
        with patch.object(scan, "MAC", False), patch.object(scan, "WIN",False):
            self.data = scan.inventory(self.home,set(),lambda n:None)
        self.rows = {Path(r["path"]).name:r for r in self.data["rows"]}

    def test_only_allowed(self):
        self.assertEqual({n for n,r in self.rows.items() if r["key"]},{"app.dmg","two.zip"})
        self.assertEqual(self.rows["old_backup"]["size"],4)
        self.assertTrue(scan.offline(Mock(st_mode=0,st_flags=0,st_file_attributes=0x1000)))

    def test_single_list_candidates(self):
        media = self.downloads/"assets"
        media.mkdir()
        original = media/"clip.mp4"
        original.write_bytes(b"m"*scan.M)
        copy = self.downloads/"clip.mp4"
        copy.write_bytes(original.read_bytes())
        (self.downloads/"different.mp4").write_bytes(b"n"*scan.M)
        (self.home/"java_error_in_idea.hprof").write_bytes(b"test")
        (self.home/"unrelated.hprof").write_bytes(b"test")
        (media/"protected.dmg").touch()
        with (self.downloads/"example_application.log.1").open("wb") as f:
            f.truncate(21*scan.M)
        data=scan.inventory(self.home,set(),lambda n:None)
        items={Path(r["path"]).name:r for r in data["rows"] if r["key"]}
        self.assertEqual(set(items),{"clip.mp4","app.dmg","two.zip","java_error_in_idea.hprof","example_application.log.1"})
        self.assertEqual(items["clip.mp4"]["keeper"],str(original))
        self.assertEqual(cleaner.check(items["clip.mp4"]),copy)
        original.unlink()
        with self.assertRaises(OSError):
            cleaner.check(items["clip.mp4"])

    def test_ignored_and_protected(self):
        for sub in ("node_modules","Cache","Backup",".git","OneDrive"):
            folder=self.downloads/sub
            folder.mkdir()
            (folder/"hidden.pkg").touch()
        data=scan.inventory(self.home,{str(self.downloads/"app.dmg")},lambda n:None)
        self.assertEqual([Path(r["path"]).name for r in data["rows"] if r["key"]],["two.zip"])

    def test_quick_preserves_candidates(self):
        fast=scan.inventory(self.home,set(),lambda n:None,quick=True)
        self.assertEqual({r["path"] for r in fast["rows"] if r["key"]},
                         {r["path"] for r in self.data["rows"] if r["key"]})
        self.assertTrue(fast["quick"])
        self.assertFalse(any("old_backup" in r["path"] for r in fast["rows"]))

    def test_modified_keeper(self):
        (self.downloads/"one.zip").write_text("edit")
        with self.assertRaises(ValueError):
            cleaner.check(self.rows["two.zip"])

    def test_modified_candidate(self):
        (self.downloads/"app.dmg").write_text("changed")
        with self.assertRaises(ValueError):
            cleaner.check(self.rows["app.dmg"])

    def test_ticket(self):
        cleaner.state = dict(self.data,version="test")
        cleaner.readonly=False
        cleaner.root=self.home
        d=dict(cmd="preview",version="test",ids=[self.rows["app.dmg"]["id"]])
        with patch.object(cleaner,"recycle") as move, patch.object(cleaner,"scan"):
            ticket=cleaner.action(d)["ticket"]
            d.update(cmd="move",ticket=ticket,confirm="确认移入")
            cleaner.action(d)
            move.assert_called_once()
            with self.assertRaises(ValueError):
                cleaner.action(d)
            with self.assertRaises(ValueError):
                cleaner.action(dict(d,ids=[-1]))

if __name__=="__main__":
    unittest.main()
