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
        self.assertEqual({n for n,r in self.rows.items() if r["key"]},{"app.dmg","two.zip","unique.rar","backup.dmg"})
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
        self.assertEqual(set(items),{"clip.mp4","different.mp4","unique.rar","backup.dmg","app.dmg","two.zip","java_error_in_idea.hprof","example_application.log.1"})
        self.assertEqual(items["clip.mp4"]["keeper"],str(original))
        self.assertEqual(cleaner.check(items["clip.mp4"]),copy)
        original.unlink()
        with self.assertRaises(OSError):
            cleaner.check(items["clip.mp4"])

    def test_ignored_and_protected(self):
        for sub in ("node_modules","Cache","AppData",".git","OneDrive"):
            folder=self.downloads/sub
            folder.mkdir()
            (folder/"hidden.pkg").touch()
        data=scan.inventory(self.home,{str(self.downloads/"app.dmg")},lambda n:None)
        self.assertEqual({Path(r["path"]).name for r in data["rows"] if r["key"]},{"two.zip","unique.rar","backup.dmg"})

    def test_quick_preserves_candidates(self):
        fast=scan.inventory(self.home,set(),lambda n:None,quick=True)
        self.assertEqual({r["path"] for r in fast["rows"] if r["key"]},
                         {r["path"] for r in self.data["rows"] if r["key"]})
        self.assertTrue(fast["quick"])
        self.assertFalse(any("old_backup" in r["path"] for r in fast["rows"]))

    def test_personal_and_runtime(self):
        files=["Documents/paper.pdf","Desktop/photo.jpg","Movies/frames_1/01.png","work/assets/clip.mov",
               "Downloads/password.csv","Library/cache/user.mp4","Documents/Chrome.app/image.jpg",
               "Documents/node_modules/assets/01.png","Pictures/Test.photoslibrary/a.jpg",
               "Documents/tool.exe","Documents/config/secret.txt","work/src/code.py","workspace/pkg/mod/sample/logo.png","software/go/docs/sample.md"]
        for name in files:
            p=self.home/name
            p.parent.mkdir(exist_ok=True,parents=True)
            p.write_text("sample")
        for mode in (True,False):
            data=scan.inventory(self.home,set(),lambda n:None,quick=mode)
            keys={str(Path(r["path"]).relative_to(self.home)):r for r in data["rows"] if r["key"]}
            for i,name in enumerate(files):
                self.assertEqual(str(Path(name)) in keys,i<4,name)
                if i<4:
                    r=keys[str(Path(name))]
                    self.assertTrue(r["why"])
                    self.assertEqual(cleaner.check(r),self.home/name)

    def test_whole_backup(self):
        folder=self.home/"Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/old_backup"/("a"*32)
        folder.mkdir(parents=True)
        f=folder/"piece"
        f.write_bytes(b"data")
        for quick in (True,False):
            rows=scan.inventory(self.home,set(),lambda n:None,quick=quick)["rows"]
            batches=[r for r in rows if r.get("batch")]
            self.assertEqual(len(batches),1)
            self.assertEqual(cleaner.check(batches[0]),folder)
            self.assertFalse(any(Path(r["path"])==f for r in rows))
        f.write_bytes(b"changes")
        with self.assertRaises(ValueError):
            cleaner.check(batches[0])
        data=scan.inventory(self.home,{str(f)},lambda n:None,quick=True)
        self.assertFalse(any(r.get("batch") for r in data["rows"]))

    def test_link_in_backup(self):
        folder=self.home/".cleanup-safety-backup/Users"
        folder.mkdir(parents=True)
        (folder/"keep.txt").write_text("test")
        try:
            (folder/"linked").symlink_to(self.downloads)
        except OSError:
            self.skipTest("links unavailable")
        data=scan.inventory(self.home,set(),lambda n:None,quick=True)
        self.assertFalse(any(r.get("batch") for r in data["rows"]))

    def test_modified_keeper(self):
        (self.downloads/"one.zip").write_text("edit")
        with self.assertRaises(ValueError):
            cleaner.check(self.rows["two.zip"])

    def test_modified_candidate(self):
        (self.downloads/"app.dmg").write_text("changed")
        with self.assertRaises(ValueError):
            cleaner.check(self.rows["app.dmg"])

    def test_reveal_selection(self):
        cleaner.state = dict(self.data, version="selection")
        target = self.downloads/"app.dmg"
        with patch.object(cleaner,"MAC",True), patch.object(cleaner,"select_in_finder") as run:
            cleaner.action(dict(cmd="show",version="selection",ids=[self.rows[target.name]["id"]]))
            run.assert_called_with(target)
            directory=self.downloads/"备份 1, 归档"
            directory.mkdir()
            cleaner.reveal(directory)
            run.assert_called_with(directory)
            with self.assertRaises(ValueError):
                cleaner.reveal(self.downloads/"gone")
            self.assertEqual(run.call_count,2)

    def test_move_progress_and_failure(self):
        rows=[self.rows[k] for k in ("app.dmg","unique.rar","two.zip")]
        ids=[r["id"] for r in rows]
        snapshots=[]
        def simulate(path):
            snapshots.append(cleaner.progress_status())
            if len(snapshots)==2:
                raise OSError("mock failure")
        with patch.object(cleaner,"recycle",simulate), patch.object(cleaner,"scan"):
            result=cleaner.process_selection("move",rows,ids)
        self.assertEqual([s["count"] for s in snapshots],[0,1])
        self.assertTrue(all(s["active"] and s["step"]=="recycle" for s in snapshots))
        summary=result["summary"]
        self.assertEqual(summary["failed"],rows[1]["path"])
        self.assertEqual(summary["size"],rows[0]["size"])
        self.assertEqual(summary["count"],1)
        self.assertFalse(summary["active"])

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
