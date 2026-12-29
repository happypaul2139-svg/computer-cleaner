from space_usage import account
"""Classify user-managed data separately from applications and their state."""
import hashlib
import os
import stat
from pathlib import Path

BUNDLES = (".app", ".framework", ".bundle", ".plugin", ".photoslibrary", ".musiclibrary",
           ".photolibrary", ".kext", ".xcodeproj", ".xcworkspace", ".pvm", ".vmwarevm",
           ".sparsebundle", ".logicx", ".fcpbundle", ".imovielibrary", ".lrcat-data")
RUNTIME = {"bin", "lib", "lib64", "pkg", "software", "toolchains", "toolchain", "gopath", "jre", "jdk", "python.framework", "pods", "bower_components", "third_party", "third-party", "deps", "include", "phplib", "external", "site-packages", "venv", "env", "dist", "build",
           "target", "vendor", "plugins", "extensions", "drivers", "config", "settings",
           "mobilesync","windows.old","windowsimagebackup","filehistory","application support", "databases", "browser", "user data", "keychains", "credentials",
           "wechat files", "wechatapp", "微信", "微信文件", "微信数据", "tencent files", "tencent",
           "xwechat_files", "wechat", "windowsapps", "packages", "runtime", "caches", "tmp",
           "icloud", "dropbox", "google drive", "icloud drive","jianyingpro","capcut","lightroom","miniconda3","anaconda3","sdk","sdks","logs", "creative cloud files"}
TYPES = {
    "照片与图像": "jpg jpeg png gif webp heic heif bmp tiff tif dng cr2 cr3 nef arw raf avif",
    "视频": "mp4 mov m4v mkv avi webm mpeg mpg flv mts m2ts wmv 3gp",
    "录音与音乐": "mp3 wav flac aac m4a aiff ogg opus wma amr",
    "文档与表格": "pdf doc docx ppt pptx xls xlsx csv tsv pages numbers keynote odt ods odp rtf epub mobi azw3 txt md",
    "设计与工程文件": "psd ai indd fig blend prproj aep sketch dwg stl step xmind srt ass",
    "磁盘镜像": "iso img ipsw",
    "归档与导出": "bz2 xz tgz txz zst tar lzh cab sql eml mbox",
    "历史版本": "bak blend1 blend2 old orig",
}
EXT = {"."+ext:kind for kind, extensions in TYPES.items() for ext in extensions.split()}
WHY = {
 "照片与图像":"图像或照片，可能是唯一原片。移走后相册或文档中的本地引用可能失效。",
 "视频":"视频素材或成片。移走后可能丢失原片，剪辑工程可能离线。",
 "录音与音乐":"音频或录音。移走后可能丢失原始记录或使播放列表失效。",
 "文档与表格":"个人文档、表格或笔记。可能是唯一版本，移走后原路径无法打开。",
 "设计与工程文件":"设计源文件、字幕或项目成果。移走可能导致工程无法继续编辑。",
 "磁盘镜像":"安装、固件或磁盘映像。先确认已卸载映像且无需恢复或重装。",
 "归档与导出":"归档、导出记录或数据库转储。可能是唯一可用于恢复的副本。",
 "历史版本":"按名称推断为历史副本。移走后可能无法回退到该版本。",
 "项目素材":"项目中的媒体或设计素材。移走可能导致工程缺图、缺音频或无法导出。",
 "渲染与预览":"按路径推测为渲染帧或预览，可能需要重新生成，也可能是唯一成片。",
 "压缩包":"压缩归档。未确认有其他完整副本，移走可能失去其中的全部资料。",
 "安装包":"安装或升级程序。删除后离线重装可能需要重新下载。",
 "下载的诊断日志":"下载的运行日志，排障、审计或归档时可能需要。",
 "崩溃日志":"程序异常时的诊断记录，移走后无法从原路径追查故障。",
 "崩溃转储":"程序异常时保存的内存状态，移走后无法从原路径分析崩溃。",
 "微信历史备份":"用于恢复微信聊天记录。将移走整套历史备份，可能失去唯一恢复来源。请先退出微信并核对其他副本。",
 "设备备份":"用于恢复手机或平板。将移走整套本地备份，可能无法恢复设备。请先结束同步并核对其他副本。",
 "历史清理副本":"上次清理留下的恢复副本。将移走整个批次，原件可能已不存在。请先核对原件和其他备份。",
}


def blocked(name):
    n = name.casefold()
    return n in RUNTIME or n.startswith((".", "onedrive", "$")) or n.endswith(BUNDLES)


def personal(p, is_project):
    name = p.name.lower()
    if any(x in name for x in ("password", "credential", "secret", "token", "cookie", "密码", "私钥", "密钥")):
        return None
    kind = EXT.get(p.suffix.lower())
    if not kind:
        return None
    if kind in ("照片与图像","视频","录音与音乐","设计与工程文件"):
        if any(x.lower().startswith(("frames","render","preview","渲染","预览")) for x in p.parts[:-1]):
            return "渲染与预览"
        if is_project:
            return "项目素材"
    return kind


def backup_roots(home):
    """Use fixed local roots. Never infer a movable directory from its name alone."""
    data = home/"Library/Containers/com.tencent.xinWeChat/Data"
    yield home/".cleanup-safety-backup", "历史清理副本"
    yield data/"Documents/xwechat_files/old_backup", "微信历史备份"
    old = data/"Library/Application Support/com.tencent.xinWeChat"
    if old.is_dir() and old.resolve()==old:
        for folder in old.iterdir():
            if folder.name[:1].isdigit():
                yield folder/"Backup", "微信历史备份"
    for rel in ("Library/Application Support/MobileSync/Backup","Apple/MobileSync/Backup",
                "AppData/Roaming/Apple Computer/MobileSync/Backup"):
        yield home/rel, "设备备份"


def fingerprint(home, path, kind, offline, ignored, usage=None):
    """Only whole, non-overlapping backup sets, with a fresh metadata snapshot."""
    if (path.parent, kind) not in backup_roots(home) or path.name.startswith("."):
        raise ValueError("不是已知备份集")
    if kind=="历史清理副本" and path.name!="Users" and not path.name.startswith("web-cleanup-backup-"):
        raise ValueError("未知的历史备份目录")
    if kind=="设备备份" and not (path/"Manifest.plist").is_file():
        raise ValueError("缺少设备备份清单")
    if kind=="微信历史备份" and not (len(path.name)==32 and all(ch in "0123456789abcdefABCDEF" for ch in path.name)):
        raise ValueError("未识别的微信备份结构")
    dev = home.stat().st_dev
    parent = home
    for name in path.relative_to(home).parts:
        parent = parent/name
        if str(parent) in ignored or offline(parent.lstat()) or parent.resolve()!=parent:
            raise ValueError("备份路径包含链接、忽略项或占位文件")
    signature = hashlib.sha256()
    size = blocks = count = 0
    todo = [path]
    while todo:
        p = todo.pop()
        s = p.lstat()
        if offline(s) or s.st_dev!=dev or str(p) in ignored:
            raise ValueError("备份含链接、跨卷或忽略项")
        signature.update(repr((str(p),s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)).encode("utf8","surrogatepass"))
        if stat.S_ISDIR(s.st_mode):
            todo.extend(sorted(p.iterdir()))
        elif stat.S_ISREG(s.st_mode) and s.st_nlink==1:
            if usage is not None:
                account(usage,p,getattr(s,"st_blocks",0)*512)
            size += s.st_size
            blocks += getattr(s,"st_blocks",0)*512
            count += 1
        else:
            raise ValueError("含特殊文件或硬链接")
    if not count:
        raise ValueError("空目录")
    return signature.hexdigest(),size,blocks,count
