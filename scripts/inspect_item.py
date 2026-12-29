"""On-demand local previews, limited to unchanged items from this scan."""
import base64
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

IMAGES = {".png",".jpg",".jpeg",".webp",".gif",".heic",".heif",".bmp",".tiff",".tif",".avif"}
MOVIES = {".mov",".mp4",".m4v",".avi",".mkv",".webm",".mpeg",".mpg",".wmv"}
DOCS = {".pdf",".docx",".xlsx",".pptx",".pages",".numbers",".keynote",".rtf"}
TEXT = {".txt",".md",".csv",".tsv",".srt",".log"}


def target(row):
    path = Path(row["path"])
    if not path.is_absolute() or path.resolve(strict=True) != path or path.is_symlink():
        raise ValueError("路径已变化，请重新扫描")
    s = path.lstat()
    if row.get("batch"):
        if not stat.S_ISDIR(s.st_mode) or int(s.st_mtime)!=row["time"]:
            raise ValueError("备份位置或内容已变化，请重新扫描")
    else:
        stamp = (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or stamp!=row.get("key"):
            raise ValueError("文件已变化，请重新扫描")
    return path


def inspect_item(row):
    path = target(row)
    ext = path.suffix.lower()
    if row.get("batch"):
        return {"note":f"这是一套包含 {row['batch']} 个文件的备份。请在原应用中核对恢复日期和设备。"}
    if ext in TEXT:
        with path.open("rb") as source:
            block = source.read(12004)
        target(row)
        if b"\x00" not in block:
            return {"excerpt":block.decode("utf-8-sig",errors="replace")[:3000]}
    if sys.platform=="darwin" and ext in IMAGES|MOVIES|DOCS:
        with tempfile.TemporaryDirectory() as folder:
            command = ["/usr/bin/qlmanage","-t","-s","850","-o",folder,str(path)]
            try:
                subprocess.run(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=12)
                for thumb in Path(folder).glob("*.png"):
                    if not thumb.is_symlink() and thumb.stat().st_size<=5000000:
                        image=thumb.read_bytes()
                        if image.startswith(b"\x89PNG\r\n\x1a\n"):
                            target(row)
                            return {"image":"data:image/png;base64,"+base64.b64encode(image).decode()}
            except (OSError,subprocess.TimeoutExpired):
                pass
    if ext in IMAGES and row["size"]<=5000000:
        with path.open("rb") as source:
            image=source.read(5000000)
        target(row)
        for prefix,mime in [(b"\x89PNG\r\n\x1a\n","png"),(b"\xff\xd8\xff","jpeg"),(b"GIF8","gif")]:
            if image.startswith(prefix):
                return {"image":"data:image/"+mime+";base64,"+base64.b64encode(image).decode()}
    return {"note":"此文件暂时没有内容预览，请核对下面的文件信息，或在文件夹中查看。"}
