import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import threading
import time
import webbrowser
from scan import HOME, MAC, WIN, eligible, project, identity, inventory, digest
from volumes import entry_estimate
from recycle import recycle
from finder import select_in_finder
from inspect_item import inspect_item, target
from review import fingerprint
import scan as inventory_mod

ASSETS = Path(__file__).resolve().parents[1]/"assets"
CONFIG = HOME/".computer-cleaner-ignore.json"
token = secrets.token_urlsafe(32)
state = {}
pending = {}


# Publish a fresh snapshot per step. Polling never waits behind the move lock.
progress = {}


def report(**changes):
    global progress
    progress = {**progress, **changes}


def progress_status():
    snapshot = progress
    current = state
    elapsed = snapshot.get("ended",time.monotonic()) - snapshot.get("started",time.monotonic())
    return dict(snapshot, elapsed=max(0,int(elapsed)), scanning=bool(current.get("busy")),
                scanned=current.get("count",0), scanError=current.get("error"))


def process_selection(cmd, rows, ids):
    global progress
    moving = cmd == "move"
    progress = dict(stage=cmd, started=time.monotonic(), total=len(rows), count=0,
                    size=0, active=True, name="", failed="", message="")
    done = []
    try:
        for row in rows:
            report(name=Path(row["path"]).name, step="check")
            path = check(row)
            if moving:
                report(step="recycle")
                recycle(path)
            done.append(row["path"])
            report(count=len(done),size=progress["size"]+row["size"])
    except Exception as ex:
        report(failed=row["path"],message=str(ex) or type(ex).__name__)
        if not moving:
            raise
    finally:
        report(active=False,ended=time.monotonic())
    if not moving:
        pending.clear()
        ticket = secrets.token_hex(24)
        pending[ticket] = ids
        return dict(ticket=ticket)
    result = dict(done=done,errorText=progress["message"],summary=progress_status())
    scan()
    return result


def reveal(path):
    """Select an existing file or directory without launching it."""
    if not path.exists() or path.is_symlink() or path.resolve(strict=True) != path:
        raise ValueError("目标已移动、已删除或路径已变化，请重新扫描")
    if MAC:
        return select_in_finder(path)
    elif WIN:
        # A fully qualified PIDL and zero children select the item in its parent.
        import ctypes as c
        shell, ole = c.OleDLL("shell32"), c.OleDLL("ole32")
        pidl = c.c_void_p()
        ole.CoInitializeEx(None, 2)
        try:
            shell.SHParseDisplayName(c.c_wchar_p(str(path)), None, c.byref(pidl), 0, None)
            shell.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
        finally:
            if pidl:
                c.windll.ole32.CoTaskMemFree(pidl)
            c.windll.ole32.CoUninitialize()
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])


def check(row):
    p = Path(row["path"])
    if row.get("batch"):
        if not row["key"] or fingerprint(inventory_mod.HOME,p,row["kind"],inventory_mod.offline,
                                         state.get("ignored",[]))[0]!=row["key"]:
            raise ValueError("备份内容或路径已变化，请重新扫描")
        return p
    if not row["key"] or not eligible(p) or identity(p) != row["key"]:
        raise ValueError("文件已变化或被保护，请重新扫描")
    if "keeper" in row:
        for path in [Path(row["keeper"]), p]:
            if digest(path) != row["sha"]:
                raise ValueError("重复组已变化")
    return p


def scan():
    global state
    full=args.root is None and not args.quick
    previous=state.get("count",0) if state.get("spaceVersion") else 0
    started=time.monotonic()
    state = dict(busy=True, count=0, started=started, changed=started,
                 phase="正在估算扫描总量", previous=previous)
    def details(**fields):
        if any(state.get(k)!=v for k,v in fields.items()):
            state.update(changed=time.monotonic(),**fields)
    def phase(text):
        details(phase=text,phaseStart=time.monotonic())
    pending.clear()
    def run():
        global state
        try:
            details(estimate=previous or (entry_estimate(root) if full else 0))
            data = inventory(root, ignored, lambda n: details(count=n), True, args.quick,
                             full=full, phase=phase, details=details)
            data["elapsed"]=int(time.monotonic()-started)
            data["rows"] = [r for r in data["rows"] if r["key"]]
            for i, row in enumerate(data["rows"]):
                row["id"] = i
                row["candidate"] = True
                if readonly or not (MAC or WIN):
                    row["_stamp"] = row["key"]
            if readonly or not (MAC or WIN):
                for row in data["rows"]:
                    row.update(key=None, risk="只读")
            state = dict(data, spaceVersion=1, readonly=readonly, ignored=sorted(ignored), version=secrets.token_hex(12))
        except Exception as ex:
            state = dict(error=str(ex))
    threading.Thread(target=run, daemon=True).start()


def action(d,snapshot=None):
    current = snapshot if snapshot is not None else state
    cmd = d["cmd"]
    if cmd == "state":
        if current.get("busy"):
            now=time.monotonic()
            return dict(current,elapsed=int(now-current["started"]),
                        idle=int(now-current["changed"]),
                        phaseElapsed=int(now-current.get("phaseStart",now)))
        return current
    if current.get("busy"):
        raise ValueError("扫描中")
    if cmd == "scan":
        scan()
        return state
    if not current.get("version") or d.get("version") != current["version"]:
        raise ValueError("页面已过期，请刷新")
    if cmd == "restore":
        if readonly:
            raise ValueError("只读模式下不可修改忽略名单")
        ignored.discard(d["path"])
    else:
        ids = d["ids"]
        if not ids or any(type(i)!=int or not 0<=i<len(current["rows"]) for i in ids) or len(set(ids))!=len(ids):
            raise ValueError("选择无效")
        rows = [current["rows"][i] for i in ids]
        p = Path(rows[0]["path"])
        if cmd in ("show","inspect"):
            if len(rows)!=1:
                raise ValueError("请一次选择一个文件")
            row=dict(rows[0],key=rows[0].get("_stamp",rows[0]["key"]))
            if cmd=="inspect":
                return inspect_item(row)
            status=reveal(target(row))
            return {"requested":True, "status":status, "mac":MAC}
        if readonly and cmd == "ignore":
            raise ValueError("只读模式下不可修改忽略名单")
        if cmd == "ignore":
            ignored.update(r["path"] for r in rows)
        elif cmd in ("preview","move") and not readonly:
            if cmd=="move" and (pending.pop(d.get("ticket"),None)!=ids or d.get("confirm")!="确认移入"):
                raise ValueError("请重新确认")
            return process_selection(cmd,rows,ids)
        else:
            raise ValueError("操作不可用")
    if CONFIG.is_symlink():
        raise ValueError("忽略名单路径异常")
    temp = CONFIG.with_suffix("."+secrets.token_hex(8))
    with temp.open("x") as f:
        json.dump(sorted(ignored), f)
    temp.replace(CONFIG)
    scan()
    return {}


action_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass

    def reply(self, body, mime="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != address or self.path not in ("/","/app.js","/style.css"):
            return self.send_error(404)
        file = ASSETS/(self.path[1:] or "index.html")
        self.reply(file.read_bytes(), {".html":"text/html",".js":"text/javascript",".css":"text/css"}[file.suffix])

    def do_POST(self):
        if (self.path!="/api" or self.headers.get("Host")!=address or self.headers.get("Origin")!="http://"+address
                or self.headers.get("X-Session")!=token):
            return self.send_error(403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0<n<1000000:
                raise ValueError("请求过大")
            request = json.loads(self.rfile.read(n))
            # Idle or slow sockets must not block other clients. Serialize mutations only.
            if request.get("cmd")=="progress":
                result=progress_status()
            elif request.get("cmd") in ("inspect","show"):
                # Slow native viewers should not block page loads or other clients.
                with action_lock:
                    if state.get("busy") or request.get("version")!=state.get("version"):
                        raise ValueError("扫描结果已变化，请刷新")
                    snapshot=state
                result=action(request,snapshot)
            else:
                with action_lock:
                    result = action(request)
        except Exception as ex:
            result = dict(error=str(ex))
        self.reply(json.dumps(result).encode())


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--root", type=Path, default=None)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="快速扫描个人文件、独立备份和崩溃报告（默认）")
    mode.add_argument("--full", action="store_true", help="额外统计内置卷的受保护目录，耗时较长")
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if args.full and args.root:
        parser.error("--full 不能与 --root 同时使用")
    args.quick=args.quick or (not args.full and args.root is None)
    root = (args.root or HOME).expanduser().absolute()
    if not root.is_dir() or root.resolve()!=root or root.stat().st_dev!=HOME.stat().st_dev:
        parser.error("请选择主目录所在卷上的本地真实目录")
    readonly = args.read_only
    ignored = set(json.loads(CONFIG.read_text()) if CONFIG.is_file() and not CONFIG.is_symlink() else [])
    server = ThreadingHTTPServer(("127.0.0.1",args.port), Handler)
    address = "127.0.0.1:"+str(server.server_port)
    url = "http://"+address+"/#"+token
    print(url, flush=True)
    scan()
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
