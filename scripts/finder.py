"""Use the native macOS reveal API with an exact file URL."""
import ctypes as c
import os


def select_in_finder(path):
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
        string = send(b"NSString", b"stringWithUTF8String:", (c.c_char_p,), (os.fsencode(path),))
        url = send(b"NSURL", b"fileURLWithPath:isDirectory:", (ptr,c.c_bool), (string,path.is_dir()))
        if not url:
            raise OSError("无法创建文件 URL")
        urls = send(b"NSArray", b"arrayWithObject:", (ptr,), (url,))
        workspace = send(b"NSWorkspace", b"sharedWorkspace")
        send(workspace,b"activateFileViewerSelectingURLs:",(ptr,),(urls,),None)
    finally:
        send(pool,b"drain",result=None)
