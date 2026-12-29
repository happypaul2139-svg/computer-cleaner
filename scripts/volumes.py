"""Discover locally mounted internal volumes. Never assume a fixed USB disk is internal."""
import json
import queue
import threading
import os
from pathlib import Path
import plistlib
import subprocess
import sys


def mac_roots(note):
    result = []
    devices = set()
    mounts = subprocess.check_output(["/sbin/mount"], timeout=15, text=True)
    for line in mounts.splitlines():
        device, _, tail = line.partition(" on ")
        mount = tail.rpartition(" (")[0]
        if not device.startswith("/dev/disk") or not mount:
            continue
        # Skip the second mount of the system snapshot.
        if mount == "/System/Volumes/Update/mnt1":
            continue
        if device in devices:
            continue
        try:
            data = plistlib.loads(subprocess.check_output(
                ["/usr/sbin/diskutil","info","-plist",device],stderr=subprocess.DEVNULL,timeout=10))
            if data.get("Internal") is not True or data.get("BusProtocol")=="Disk Image":
                note(mount,"外接或非内置卷")
                continue
            devices.add(device)
            result.append(Path(mount))
        except (OSError,ValueError,subprocess.SubprocessError,plistlib.InvalidFileException):
            note(mount,"卷类型无法确认")
    return result


def windows_roots(note):
    # Check the underlying disk, not just GetDriveType (USB SSDs can report FIXED).
    ps = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    code = """
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new()
    $items = foreach ($disk in Get-Disk) {
      if ($disk.IsOffline -or ([string]$disk.BusType -notin @('NVMe','SATA','ATA','SAS','RAID','SCSI','MMC','UFS','Storage Spaces'))) {continue}
      foreach ($part in (Get-Partition -DiskNumber $disk.Number)) {
        $paths = @($part.AccessPaths | Where-Object {$_ -match '^[a-zA-Z]:'})
        if ($paths.Count -gt 0) { $paths[0] }
      }
    }
    ConvertTo-Json -Compress -InputObject @($items)
    """
    raw=subprocess.check_output([str(ps),"-NoProfile","-NonInteractive","-Command",code],
                                timeout=30,stderr=subprocess.DEVNULL)
    paths=json.loads(raw.decode("utf-8-sig"))
    return [Path(p) for p in paths if Path(p).is_absolute()]


def internal_roots(home,note):
    try:
        if sys.platform=="darwin":
            roots=mac_roots(note)
        elif os.name=="nt":
            roots=windows_roots(note)
        else:
            roots=[]
    except (OSError,ValueError,subprocess.SubprocessError):
        roots=[]
    if not roots:
        note(home,"未识别内置卷，仅检查主目录")
    return list(dict.fromkeys(roots))


class DirectoryReader:
    """Reuse one daemon for directory opens. Abandon a blocked open without
    letting a late result reach the next request or mutate scan results."""
    def __init__(self, timeout=8):
        self.timeout=timeout
        self.worker=None
        self.pending=[]

    def start(self):
        requests=queue.SimpleQueue()
        results=queue.SimpleQueue()
        def run():
            while True:
                folder=requests.get()
                if folder is None:
                    return
                try:
                    results.put(os.scandir(folder))
                except Exception as ex:
                    results.put(ex)
        self.requests=requests
        self.results=results
        self.worker=threading.Thread(target=run,daemon=True)
        self.worker.start()

    def close(self):
        if self.worker:
            self.requests.put(None)
            self.worker=None

    def open(self,folder):
        if self.worker is None:
            self.pending=[t for t in self.pending if t.is_alive()]
            if len(self.pending)>=8:
                raise TimeoutError("Too many blocked directories")
            self.start()
        self.requests.put(folder)
        try:
            result=self.results.get(timeout=self.timeout)
        except queue.Empty:
            self.pending.append(self.worker)
            self.close()
            raise TimeoutError("Directory open timed out")
        if isinstance(result,Exception):
            raise result
        return result


def metadata(root,excluded,skip,offline,issue,progress,seen,visit,reader):
    """Read metadata only. Retain aggregate counts, never protected file names."""
    todo=[root]
    count=allocated=0
    denied=0
    try:
        st=root.lstat()
        dev=st.st_dev
        if offline(st):
            raise OSError("offline")
        seen.add((dev,st.st_ino))
    except OSError:
        issue(root,"无法访问卷")
        return dict(path=str(root),count=0,denied=1)
    while todo:
        folder=todo.pop()
        try:
            with reader.open(folder) as entries:
                for e in entries:
                    try:
                        n=e.name.casefold()
                        if n in skip or n.startswith("onedrive"):
                            issue(e.path,"同步或特殊目录")
                            continue
                        if e.is_symlink():
                            issue(e.path,"链接或占位文件")
                            continue
                        if e.is_dir(follow_symlinks=False):
                            p=Path(e.path)
                            if p in excluded:
                                continue
                            st=e.stat(follow_symlinks=False)
                            if offline(st) or st.st_dev!=dev:
                                issue(e.path,"其他挂载点或占位目录")
                                continue
                            key=(dev,st.st_ino)
                            if key in seen:
                                continue
                            seen.add(key)
                            todo.append(p)
                        elif e.is_file(follow_symlinks=False):
                            st=e.stat(follow_symlinks=False)
                            if offline(st) or st.st_dev!=dev:
                                issue(e.path,"其他挂载点或占位文件")
                                continue
                            count+=1
                            allocated+=getattr(st,"st_blocks",0)*512
                            if visit:
                                visit(e,st)
                            if count%5000==0:
                                progress(count)
                    except OSError:
                        denied+=1
                        issue(folder,"无法读取部分条目")
        except TimeoutError:
            denied+=1
            issue(folder,"打开目录超时，已跳过")
        except OSError:
            denied+=1
            issue(folder,"目录无权限或不可访问")
    return dict(path=str(root),count=count,denied=denied,allocated=allocated)


def entry_estimate(home):
    """Filesystem counters include directories and inaccessible entries."""
    if sys.platform != "darwin":
        return 0
    total=0
    devices=set()
    for path in [home]+internal_roots(home,lambda *_:None):
        try:
            info=os.statvfs(path)
            # APFS can report the same st_dev for distinct mounted volumes.
            dev=getattr(info,"f_fsid",None) or path.stat().st_dev
            if dev in devices:
                continue
            total+=max(0,info.f_files-info.f_ffree)
            devices.add(dev)
        except OSError:
            continue
    return total


def coverage(home, deferred, ignored, skip, offline, progress, visit, roots=None, details=None):
    from collections import Counter
    reasons=Counter()
    seen=set()
    def note(path, reason):
        reasons[reason]+=1
        if details and "超时" in reason:
            details(timeouts=reasons[reason])
    if roots is None:
        roots=internal_roots(home,note)
    def update(n):
        if details:
            details(extraDirs=len(seen))
        progress(n)
    h=home.stat()
    seen.add((h.st_dev,h.st_ino))
    excluded=set(roots)|{home}|{Path(p) for p in ignored}
    if sys.platform=="darwin":
        excluded.add(Path("/System/Volumes/Update/mnt1"))
    count=0
    volumes=[]
    reader=DirectoryReader()
    try:
        for folder in dict.fromkeys(deferred+roots):
            if str(folder) in ignored:
                continue
            part=metadata(folder,excluded,skip,offline,note,lambda n:update(count+n),seen,
                          visit if folder in deferred else None,reader)
            count+=part["count"]
            if folder in roots:
                volumes.append(part)
            update(count)
    finally:
        reader.close()
    return count,volumes,dict(reasons)
