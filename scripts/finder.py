"""Run the synchronous AppKit selection API on a fresh main thread."""
import ctypes as c
import os
import subprocess
import sys


def select_in_finder(path):
    # The HTTP handler runs in a worker with no AppKit event loop.
    try:
        result = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), str(path)],
                                capture_output=True, timeout=10)
        if result.returncode == 0:
            return "accepted"
    except subprocess.TimeoutExpired:
        pass
    subprocess.run(["/usr/bin/open", "-R", str(path)], capture_output=True, check=True, timeout=8)
    return "requested"


def native_select(path):
    c.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit")
    objc = c.CDLL("/usr/lib/libobjc.A.dylib")
    ptr = c.c_void_p
    objc.objc_getClass.restype = objc.sel_registerName.restype = ptr

    def send(receiver, name, types=(), args=(), result=ptr):
        if isinstance(receiver, bytes):
            receiver = objc.objc_getClass(receiver)
        if not receiver:
            raise OSError("无法创建 Finder 定位请求")
        method = c.CFUNCTYPE(result, ptr, ptr, *types)(("objc_msgSend", objc))
        return method(receiver, objc.sel_registerName(name), *args)

    pool = send(send(b"NSAutoreleasePool", b"alloc"), b"init")
    try:
        def string(value):
            return send(b"NSString", b"stringWithUTF8String:", (c.c_char_p,), (os.fsencode(value),))

        workspace = send(b"NSWorkspace", b"sharedWorkspace")
        file_name = string(path)
        if not file_name:
            return False
        # An empty root opens the enclosing folder and selects the exact item.
        ok = send(workspace, b"selectFile:inFileViewerRootedAtPath:",
                  (ptr, ptr), (file_name, string("")), c.c_bool)
        if ok:
            apps = send(b"NSRunningApplication", b"runningApplicationsWithBundleIdentifier:",
                        (ptr,), (string("com.apple.finder"),))
            finder = send(apps, b"firstObject")
            if finder:
                send(finder, b"activateWithOptions:", (c.c_ulong,), (2,), c.c_bool)
        return ok
    finally:
        send(pool, b"drain", result=None)


if __name__ == "__main__":
    raise SystemExit(0 if native_select(sys.argv[1]) else 1)
