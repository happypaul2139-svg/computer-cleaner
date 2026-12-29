"""Local metadata inventory. Review user files separately from runtime dependencies."""
import re
from space_usage import account
from volumes import coverage
from review import WHY, blocked, personal, backup_roots, fingerprint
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


MEDIA = {".mp4",".mov",".mkv",".avi",".webm",".mp3",".wav",".jpg",".jpeg",".png",".webp",".pdf",".pptx",".docx",".xlsx"}
PROJECT = {"src","assets","resources","source","素材","原始素材","原片","footage","projects","venv","dist","build"}
LOG = re.compile(r"(?:[._-](?:application|error|server)\.log|_stderr|\.log\.[0-9]{6})",re.I)


def category(p, s):
    """Potential candidates only. Media and archives still need a keeper."""
    if p.name.startswith(".") or backup(p) or s.st_nlink != 1 or not p.is_relative_to(HOME):
        return None
    parts = p.relative_to(HOME).parts
    ext = p.suffix.lower()
    if len(parts)==1 or (len(parts)==2 and parts[0]=="Downloads"):
        if ext==".hprof" and p.name.lower().startswith(("java_error_in_", "java_pid")):
            return "崩溃转储"
        if ext==".log" and p.name.lower().startswith(("java_error_in_", "jbr_err_pid", "hs_err_pid")):
            return "崩溃日志"
    if len(parts)<2 or parts[0]!="Downloads":
        return None
    if any(n.startswith(".") or n.lower() in PROTECTED|SKIP or backup(Path(n)) for n in parts[1:-1]):
        return None
    if len(parts)==2 and s.st_size>=20*M and (ext==".log" or LOG.search(p.name) and re.search(r"\.(?:log|[0-9_.-]+)$",p.name)):
        return "下载的诊断日志"
    if ext in INSTALL:
        return "安装包"
    if ext in ARCHIVE:
        return "压缩包"
    if s.st_size>=M and ext in MEDIA:
        return "重复待验"
    return None


def project(p):
    for folder in p.parents:
        if folder in (HOME, HOME/"Downloads"):
            break
        if folder.name.lower() in PROJECT or any((folder/f).exists() for f in (".git","package.json","pyproject.toml","go.mod")):
            return True
    return False


def safe_location(p):
    if not p.is_relative_to(HOME) or ".." in p.parts:
        return False
    return not any(blocked(n) or n.lower() in PROTECTED|SKIP for n in p.relative_to(HOME).parts[:-1])


def review_kind(p, st, in_project):
    if p.name.startswith((".", "$")) or st.st_nlink!=1:
        return None
    if not WIN and st.st_mode & 0o111 and p.suffix.lower() not in MEDIA:
        return None
    if re.search("password|credential|secret|cookie|token|密码|私钥|密钥", p.name, re.I):
        return None
    cat = category(p,st)
    if cat and cat!="重复待验" and not in_project:
        return cat
    if not in_project and p.suffix.lower() in ARCHIVE|INSTALL:
        return "压缩包" if p.suffix.lower() in ARCHIVE else "安装包"
    if in_project and p.name.lower() in {"readme.md","license.md","requirements.txt","cmakelists.txt","agents.md","skill.md"}:
        return None
    return personal(p, in_project)


def diagnostic(p, st):
    if st.st_nlink!=1 or offline(st) or p.name.startswith("."):
        return False
    if MAC:
        return (p.parent==HOME/"Library/Logs/DiagnosticReports" and
                p.suffix.lower() in {".ips",".crash",".hang",".spin"})
    if WIN:
        return p.parent==HOME/"AppData/Local/CrashDumps" and p.suffix.lower()==".dmp"
    return False


def eligible(p, for_hash=False):
    if not safe_location(p) and not (p.is_relative_to(HOME) and diagnostic(p,p.lstat())):
        return False
    folder = HOME
    for part in p.relative_to(HOME).parts[:-1]:
        folder = folder/part
        if offline(folder.lstat()):
            return False
    return (p.resolve(strict=True)==p and p.stat().st_dev==HOME.stat().st_dev
            and bool(category(p,p.lstat()) if for_hash else diagnostic(p,p.lstat()) or review_kind(p,p.lstat(),project(p))))


def backup(p):
    n = p.name.lower()
    return n in BACK or "备份" in n or "backup" in n or n.endswith(("_bak", ".bak", ".blend1"))


def digest(p):
    before = identity(p)
    if not eligible(p,for_hash=True):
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


def inventory(root, ignored, progress, system=False, quick=False, full=False, phase=None, details=None):
    deferred=[]
    volumes=[]
    reasons=defaultdict(int)
    def step(text):
        if phase:
            phase(text)
    step("检查个人文件和独立备份")
    rows, errors, sizes, seen = [], [], [], set()
    groups = defaultdict(list)
    started = time.time()
    total = skipped = directories = 0
    dev = root.stat().st_dev
    def issue(p, reason):
        nonlocal skipped
        skipped += 1
        reasons[reason]+=1
        if len(errors) < 300:
            errors.append([str(p), reason])

    def add(p, kind, n, allocated, reason, mtime=0, key=None):
        rows.append(dict(path=str(p), kind=kind, size=n, allocated=allocated,
                         why=reason, time=int(mtime), key=key, risk="需确认" if key else "只读"))
        return rows[-1]

    def walk(folder, depth, protected=False, in_backup=False, in_project=False):
        nonlocal total, directories
        directories+=1
        if details and directories%500==0:
            details(homeDirs=directories)
        logical = blocks = 0
        review = not protected
        if review and not in_project and folder not in (HOME,HOME/"Downloads"):
            in_project = in_project or folder.name.lower() in PROJECT or any((folder/x).exists() for x in (".git","package.json","pyproject.toml","go.mod"))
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
                            lock = protected or n in PROTECTED or blocked(n) or n in {"mobilesync","windows.old","windowsimagebackup","filehistory"}
                            if full and lock:
                                deferred.append(p)
                                continue
                            if quick and lock:
                                issue(p,'已跳过受保护目录的完整遍历')
                                continue
                            prior = skipped
                            a, b = walk(p, depth+1, lock, in_backup or (lock and isback), in_project)
                            logical += a
                            blocks += b
                            if isback and lock:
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
                        candidate = review_kind(p,s,in_project) if review else None
                        verify = category(p,s) if review and folder.is_relative_to(HOME/"Downloads") else None
                        kind = candidate or kind
                        if not kind:
                            continue
                        key = identity(p) if candidate else None
                        reason = WHY.get(candidate,"可能是运行依赖、链接或受保护数据，仅供查看")
                        row = add(p,kind,a,None if WIN else b,reason,s.st_mtime,key)
                        if key:
                            account(row,p,row["allocated"])
                        if key and verify in ("重复待验","压缩包","安装包") and a:
                            row["verify"] = verify
                            groups[a].append(row)
                    except (OSError, ValueError, RuntimeError) as ex:
                        issue(p, type(ex).__name__)
        except (OSError, RecursionError) as ex:
            issue(folder, type(ex).__name__)
        return logical, blocks

    if offline(root.lstat()) or str(root) in ignored:
        raise ValueError("扫描根目录被忽略或为链接")
    walk(root, 0, not safe_location(root/"_probe"), False, project(root/"_probe") if root.is_relative_to(HOME) else False)
    if root==HOME:
        progress(total)
        step("检查微信和设备备份")
        try:
            for folder, label in backup_roots(HOME):
                try:
                    if not folder.is_dir() or folder.resolve()!=folder or offline(folder.lstat()):
                        continue
                    for batch in folder.iterdir():
                        if batch.name.startswith(".") or not batch.is_dir() or str(batch) in ignored:
                            continue
                        try:
                            usage={}
                            sig,a,b,count = fingerprint(HOME,batch,label,offline,ignored,usage)
                            row=add(batch,label,a,None if WIN else b,WHY[label],batch.stat().st_mtime,sig)
                            row.update(usage)
                            row["batch"]=count
                            if quick:
                                total+=count
                                progress(total)
                            row["why"] += f" 整套共 {count} 个文件，可能与其他副本共享存储。"
                        except (ValueError,OSError) as ex:
                            issue(batch,str(ex))
                except OSError as ex:
                    issue(folder,type(ex).__name__)
        except OSError as ex:
            issue(HOME,type(ex).__name__)
    progress(total)
    if details:
        details(homeDirs=directories)
    if full or (quick and root==HOME):
        def visit(entry,st):
            if not entry.name.lower().endswith((".ips",".crash",".hang",".spin",".dmp")):
                return
            path=Path(entry.path)
            if not diagnostic(path,st):
                return
            try:
                key=identity(path)
                row=add(path,"崩溃日志",st.st_size,None if WIN else st.st_blocks*512,
                        WHY["崩溃日志"],st.st_mtime,key)
                account(row,path,row["allocated"])
            except (OSError,ValueError):
                issue(path,"诊断文件已变化")
    if quick and root==HOME and (MAC or WIN):
        step("检查个人崩溃报告")
        folder=HOME/("Library/Logs/DiagnosticReports" if MAC else "AppData/Local/CrashDumps")
        try:
            for parent in reversed([folder,*folder.parents]):
                if not parent.is_relative_to(HOME):
                    continue
                st=parent.lstat()
                if str(parent) in ignored or offline(st) or st.st_dev!=dev:
                    issue(parent,"跳过忽略项、链接或其他卷")
                    break
            else:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        if entry.path in ignored or not entry.is_file(follow_symlinks=False):
                            continue
                        total+=1
                        visit(entry,entry.stat(follow_symlinks=False))
        except FileNotFoundError:
            pass
        except OSError:
            issue(folder,"无法读取部分崩溃报告")
    if full:
        step("扫描内置磁盘、隐藏目录和应用数据")
        extra,volumes,omissions=coverage(HOME,deferred,ignored,SKIP,offline,
                                         lambda n: progress(total+n),visit,details=details)
        total+=extra
        for reason,n in omissions.items():
            reasons[reason]+=n
            skipped+=n
    if root == HOME and system and not quick and not full:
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
    progress(total)
    checked=0
    if details:
        details(checkTotal=sum(len(g) for g in groups.values() if len(g)>1),checked=0)
    step("核对重复文件")
    for group in groups.values():
        if len(group)<2:
            continue
        originals = {}
        for row in sorted(group, key=lambda r: (r["kind"]!="项目素材",r["path"])):
            try:
                sig = digest(Path(row["path"]))
                if sig not in originals:
                    originals[sig] = row
                elif row["key"]:
                    keeper = originals[sig]
                    kind = "重复下载文件" if row["verify"]=="重复待验" else "重复包"
                    row.update(kind=kind, keeper=keeper["path"], sha=sig, why="内容一致。移走后引用此路径的项目可能失效。保留 "+keeper["path"])
                    keeper.update(key=None, risk="只读", why="重复组保留基准")
            except (OSError, ValueError, RuntimeError):
                row.update(key=None, risk="只读", why="校验失败")
            finally:
                checked+=1
                if details:
                    details(checked=checked)
    for r in rows:
        r.pop("verify",None)
    selectable_paths={r["path"] for r in rows if r.get("batch")}
    rows=[r for r in rows if r.get("batch") or r["path"] not in selectable_paths]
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
        row["id"] = i
    step("汇总结果")
    return dict(full=full,volumes=volumes,reasons=dict(reasons),rows=rows, dirs=sorted(sizes, reverse=True)[:200], errors=errors, skipped=skipped,
                count=total, root=str(root), snapshots=snapshots() if system and not quick else [], quick=quick,
                disk=shutil.disk_usage(root), stamp=int(time.time()))
