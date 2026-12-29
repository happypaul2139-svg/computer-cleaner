import sys
import tempfile
import unittest
import plistlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import volumes
import scan


class FullDiskTests(unittest.TestCase):
    def test_internal_only(self):
        mounts=("/dev/disk0 on / (apfs, local)\n/dev/disk1 on /Volumes/USB (local)\n"
                "/dev/disk2 on /Volumes/Work Disk (apfs, local)\n"
                "//server/share on /Volumes/share (smbfs)\n/dev/disk3 on /Volumes/DMG (local)")
        def output(cmd,**kw):
            if cmd==["/sbin/mount"]:
                return mounts
            return plistlib.dumps(dict(Internal=cmd[-1]!="/dev/disk1",
                                       BusProtocol="Disk Image" if cmd[-1]=="/dev/disk3" else "SATA"))
        with patch.object(volumes.subprocess,"check_output",side_effect=output):
            self.assertEqual(volumes.mac_roots(lambda *_:None),[Path("/"),Path("/Volumes/Work Disk")])

    def test_coverage_and_selection_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            user=root/"Users/current"
            allowed=user/"Downloads/photo.jpg"
            crash=user/"Library/Logs/DiagnosticReports/app.ips"
            locked=[user/".hidden/a.zip",user/"Library/Caches/cache.png",
                    root/"Users/other/document.pdf",root/"Applications/Tool.app/icon.png",
                    root/"second/installer.dmg"]
            cloud=user/"Library/CloudStorage/private.pdf"
            for p in [allowed,crash,cloud]+locked:
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(b"x")
            with patch.object(scan,"HOME",user), patch.object(scan,"MAC",True), \
                    patch.object(volumes,"internal_roots",return_value=[root,root/"second"]):
                data=scan.inventory(user,set(),lambda n:None,full=True)
                self.assertEqual(data["count"],7)
                self.assertEqual(len(data["volumes"]),2)
                self.assertEqual({Path(r["path"]) for r in data["rows"] if r["key"]},{allowed,crash})
                with patch.object(volumes,"internal_roots",side_effect=AssertionError):
                    fast=scan.inventory(user,set(),lambda n:None,quick=True)
                self.assertEqual(fast["count"],2)
                self.assertEqual({Path(r["path"]) for r in fast["rows"] if r["key"]},{allowed,crash})
                self.assertTrue(scan.eligible(crash))
                self.assertFalse(any(scan.eligible(p) for p in locked))
                self.assertEqual(data["reasons"]["同步或特殊目录"],1)

    def test_forced_quick_and_explicit_root_never_discover_other_volumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp).resolve()
            with patch.object(scan,"HOME",home), patch.object(volumes,"internal_roots") as discover:
                for quick in (True,False):
                    scan.inventory(home,set(),lambda n:None,quick=quick)
                discover.assert_not_called()

    def test_ignored_and_unavailable_volumes_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            home=root/"me"
            home.mkdir()
            ignored=root/"ignore"
            ignored.mkdir()
            (ignored/"example.zip").write_bytes(b"sample")
            (root/"system.txt").touch()
            n,parts,_=volumes.coverage(home,[],[str(ignored)],set(),scan.offline,
                                       lambda n:None,None,[root])
            self.assertEqual(n,1)
            self.assertEqual(parts[0]["count"],1)

    def test_windows_command_returns_only_volume_paths(self):
        with patch.dict(volumes.os.environ,{"SystemRoot":"Windows"}), \
                patch.object(volumes.subprocess,"check_output",return_value=b'["/mnt/data","relative"]') as run:
            if sys.platform!="win32":
                self.assertEqual(volumes.windows_roots(lambda *_:None),[Path("/mnt/data")])
                self.assertIn("Get-Disk",run.call_args.args[0][-1])

    def test_timeout_does_not_block_next_directory(self):
        import threading
        event=threading.Event()
        reader=volumes.DirectoryReader(timeout=0.2)
        def open_folder(path):
            if path=="slow":
                event.wait(2)
            return path
        try:
            with patch.object(volumes.os,"scandir",side_effect=open_folder):
                with self.assertRaises(TimeoutError):
                    reader.open("slow")
                self.assertEqual(reader.open("fast"),"fast")
        finally:
            event.set()
            reader.close()

    def test_unreadable_root_is_not_empty_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp).resolve()
            n,parts,issues=volumes.coverage(home,[],[],set(),scan.offline,lambda _:None,None,
                                           [home/"missing"])
            self.assertEqual(n,0)
            self.assertEqual(parts[0]["denied"],1)
            self.assertEqual(issues["无法访问卷"],1)

class EstimateTests(unittest.TestCase):
    def test_count_distinct_filesystems_only(self):
        from types import SimpleNamespace
        def stats(path):
            return SimpleNamespace(f_fsid=1 if path=='/' else 2,f_files=120,f_ffree=20)
        with patch.object(sys,'platform','darwin'), patch.object(volumes,'internal_roots',return_value=['/','/data']), patch.object(volumes.os,'statvfs',side_effect=stats,create=True):
            self.assertEqual(volumes.entry_estimate('/home'),200)
