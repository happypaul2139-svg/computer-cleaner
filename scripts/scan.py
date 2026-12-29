"""Local metadata inventory. Only known download artifacts can become actionable."""
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time
from collections import defaultdict

HOME = Path.home()
MAC = sys.platform == "darwin"
WIN = os.name == "nt"
M = 1024 ** 2
INSTALL = {".dmg", ".pkg", ".msi", ".msix", ".apk", ".deb"}
ARCHIVE = {".zip", ".rar", ".7z", ".tar", ".gz"}
PROTECTED = {"library", "appdata", "applications", "windows", "programdata", "program files",
             "program files (x86)", "node_modules", "cache", "caches", "temp", "tmp",
             "wechat files", "xwechat_files", "wechat", "cookies", "profiles"}
SKIP = {"cloudstorage", "mobile documents", "dropbox", "google drive", "icloud drive",
        ".trash", "$recycle.bin", "volumes", "network", "dev", "proc", "sys"}
BACK = {"backup", "backups", "old_backup", "bak", "windows.old", "filehistory",
        "windowsimagebackup", "mobilesync", ".cleanup-safety-backup"}


def offline(s):
    return (stat.S_ISLNK(s.st_mode) or getattr(s, "st_flags", 0) & 0x40000000
            or getattr(s, "st_file_attributes", 0) & 0x441400)


def identity(p):
    s = p.lstat()
    if offline(s) or not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise ValueError("链接或文件类型已变化")
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def eligible(p):
    return (p.parent == HOME / "Downloads" and p.suffix.lower() in INSTALL | ARCHIVE
            and not p.name.startswith(".") and not backup(p)
            and not offline(p.parent.lstat()) and p.resolve(strict=True) == p
            and p.stat().st_dev == HOME.stat().st_dev)


def backup(p):
    n = p.name.lower()
    return n in BACK or "备份" in n or "backup" in n or n.endswith(("_bak", ".bak", ".blend1"))


def digest(p):
    before = identity(p)
    if not eligible(p):
        raise ValueError("超出允许范围")
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(M), b""):
            h.update(block)
    if before != identity(p):
        raise ValueError("文件已变更")
    return h.hexdigest()


def snapshots():
    if WIN:
        commands = [("卷影副本", ["vssadmin.exe", "list", "shadows"])]
    elif MAC:
        commands = [("系统卷快照", ["/usr/sbin/diskutil", "apfs", "listSnapshots", "/"]),
                    ("数据卷快照", ["/usr/sbin/diskutil", "apfs", "listSnapshots", "/System/Volumes/Data"]),
                    ("Time Machine 与系统快照（可能重合）", ["/usr/bin/tmutil", "listlocalsnapshots", "/"])]
    else:
        return []
    result = []
    for label, cmd in commands:
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=12)
            info = r.stdout.decode("oem" if WIN else "utf8", "replace") if not r.returncode else "查询失败或权限不足"
        except (OSError, subprocess.TimeoutExpired):
            info = "不可用或查询超时"
        result.append([label, info[:12000]])
    return result


def inventory(root, ignored, progress, system=False):
    rows, errors, sizes, seen = [], [], [], set()
    groups = defaultdict(list)
    started = time.time()
    total = skipped = 0
    dev = root.stat().st_dev
    def issue(p, reason):
        nonlocal skipped
        skipped += 1
        if len(errors) < 300:
            errors.append([str(p), reason])

    def add(p, kind, n, allocated, reason, mtime=0, key=None):
        rows.append(dict(path=str(p), kind=kind, size=n, allocated=allocated,
                         why=reason, time=int(mtime), key=key, risk="需确认" if key else "只读"))
        return rows[-1]

    def walk(folder, depth, protected=False, in_backup=False):
        nonlocal total
        logical = blocks = 0
        try:
            with os.scandir(folder) as entries:
                for e in entries:
                    p = folder / e.name
                    n = e.name.lower()
                    try:
                        if str(p) in ignored or n in SKIP or n.startswith("onedrive"):
                            issue(p, "忽略、云盘或特殊目录")
                            continue
                        s = e.stat(follow_symlinks=False)
                        if offline(s) or s.st_dev != dev:
                            issue(p, "链接、占位文件或其他卷")
                            continue
                        if stat.S_ISDIR(s.st_mode):
                            isback = backup(p) or folder.name == ".cleanup-safety-backup" or (n == "updates" and folder.name == "Library")
                            lock = protected or n in PROTECTED or n.startswith(".") or isback
                            prior = skipped
                            a, b = walk(p, depth+1, lock, in_backup or isback)
                            logical += a
                            blocks += b
                            if isback:
                                tip = "只读核对整套备份与原件，勿拆分删除"
                                if "wechat" in str(p).lower() or "微信" in str(p):
                                    tip = "微信 → 迁移与备份 → 管理备份，先核实能否恢复"
                                elif n == "updates":
                                    tip = "系统更新由操作系统管理"
                                add(p, "备份与更新", a, None if WIN else b, tip, s.st_mtime)
                            elif depth < 1 or a >= 1024*M:
                                sizes.append((a, str(p), b, skipped != prior))
                            continue
                        if not stat.S_ISREG(s.st_mode):
                            continue
                        total += 1
                        if total % 2000 == 0:
                            progress(total)
                        if s.st_nlink > 1:
                            inode = (s.st_dev, s.st_ino)
                            if inode in seen:
                                continue
                            seen.add(inode)
                        a = s.st_size
                        b = getattr(s, "st_blocks", 0)*512
                        logical += a
                        blocks += b
                        if in_backup:
                            continue
                        kind = None
                        ext = p.suffix.lower()
                        if backup(p) and (a >= 10*M or depth < 2):
                            kind = "备份与更新"
                        elif not protected and ext in INSTALL | ARCHIVE:
                            kind = "安装包" if ext in INSTALL else "压缩包"
                        elif ext in {".vhdx", ".vmdk", ".qcow2", ".vdi", ".raw", ".ipsw"}:
                            kind = "镜像与固件"
                        elif a >= 500*M:
                            kind = "大文件"
                        elif not protected and a >= 50*M and started-s.st_mtime > 365*86400:
                            kind = "一年未修改"
                        elif not protected and a >= 20*M and any(t in n for t in ("render","preview","草稿","副本","旧版","_v1")):
                            kind = "历史版本与渲染线索"
                        if not kind:
                            continue
                        key = None
                        if not protected and kind in ("安装包","压缩包") and s.st_nlink == 1 and eligible(p):
                            key = identity(p)
                        reason = ("请核实已安装或已解压，并确认无需原件" if key else
                                  "受保护或用途待核实，仅供查看")
                        row = add(p, kind, a, None if WIN else b, reason, s.st_mtime, key)
                        if key and a:
                            groups[a].append(row)
                    except (OSError, ValueError, RuntimeError) as ex:
                        issue(p, type(ex).__name__)
        except (OSError, RecursionError) as ex:
            issue(folder, type(ex).__name__)
        return logical, blocks

    if offline(root.lstat()) or str(root) in ignored:
        raise ValueError("扫描根目录被忽略或为链接")
    walk(root, 0, root != HOME and root != HOME/"Downloads")
    if root == HOME and system:
        extras = [Path("/Library/Updates"), Path("/Library/Application Support/MobileSync/Backup")] if MAC else []
        if WIN:
            extras = [Path(root.anchor)/n for n in ("Windows.old", "WindowsImageBackup","FileHistory")]
        for folder in extras:
            try:
                st = folder.lstat()
                if not offline(st) and folder.is_dir() and str(folder) not in ignored and folder.resolve()==folder and st.st_dev==dev:
                    a,b = walk(folder,1,True,True)
                    add(folder,"备份与更新",a,None if WIN else b,"使用系统储存管理工具核实",st.st_mtime)
            except FileNotFoundError:
                pass
            except OSError:
                issue(folder,"无法读取系统目录")
    for group in groups.values():
        if len(group)<2:
            continue
        originals = {}
        for row in sorted(group, key=lambda x: x["path"]):
            try:
                sig = digest(Path(row["path"]))
                if sig in originals:
                    keeper = originals[sig]
                    row.update(kind="重复包", keeper=keeper, sha=sig, why="SHA-256 一致，保留 "+keeper)
                    for first in group:
                        if first["path"] == keeper:
                            first.update(key=None, risk="只读", why="重复组保留基准")
                else:
                    originals[sig] = row["path"]
            except (OSError, ValueError):
                row.update(key=None, risk="只读", why="校验失败")
    bypath = {r["path"]: r for r in rows}
    safety = HOME/".cleanup-safety-backup"
    for r in rows:
        path = Path(r["path"])
        if safety in path.parents:
            relative = path.relative_to(safety)
            if relative.parts and len(HOME.parts)>1 and relative.parts[0] == HOME.parts[1]:
                original = str(Path(HOME.anchor)/relative)
                if original in bypath:
                    r["why"] += " · 可能对应原路径 "+original+"（未验证内容）"
                    bypath[original]["why"] += " · 存在同路径历史副本，空间可能共享"
            elif len(relative.parts)==1:
                r["why"] += " · 历史批次，原件状态未知"
    for i,row in enumerate(rows):
        if row["kind"]=="压缩包" and row["key"]:
            row.update(key=None, risk="只读", why="未证实有保留副本，可能是唯一原件")
        row["id"] = i
    return dict(rows=rows, dirs=sorted(sizes, reverse=True)[:200], errors=errors, skipped=skipped,
                count=total, root=str(root), snapshots=snapshots() if system else [],
                disk=shutil.disk_usage(root), stamp=int(time.time()))
