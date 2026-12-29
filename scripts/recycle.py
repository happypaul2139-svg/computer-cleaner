"""Native recycle-only operations. No unlink or fallback."""
import ctypes as c
import os
import sys
import uuid


def recycle(path):
    if sys.platform == "darwin":
        lib = c.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices")
        ref = c.create_string_buffer(80)
        if lib.FSPathMakeRef(os.fsencode(path), ref, None) or lib.FSMoveObjectToTrashSync(ref, None, 0):
            raise OSError("废纸篓操作失败")
    elif os.name == "nt" and sys.getwindowsversion().major >= 10:
        windows_recycle(str(path))
    else:
        raise OSError("此平台仅支持查看")


def windows_recycle(path):
    # IFileOperation, Windows 10+. Force recycle, never request a permanent delete.
    ptr = c.c_void_p
    ole = c.windll.ole32
    def guid(value):
        return c.create_string_buffer(uuid.UUID(value).bytes_le)
    def check(hr):
        if hr < 0:
            raise OSError("Shell operation failed")
    def call(obj, slot, types=(), *args):
        table = c.cast(obj, c.POINTER(c.POINTER(ptr)))[0]
        return c.WINFUNCTYPE(c.c_long, ptr, *types)(table[slot])(obj, *args)
    check(ole.CoInitializeEx(None, 2))
    op, item = ptr(), ptr()
    try:
        check(ole.CoCreateInstance(guid("3ad05575-8857-4850-9277-11b85bdb8e09"), None, 1,
                                   guid("947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8"), c.byref(op)))
        check(c.windll.shell32.SHCreateItemFromParsingName(c.c_wchar_p(path), None,
              guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), c.byref(item)))
        check(call(op, 5, (c.c_uint,), 0x00080000 | 0x00000400 | 0x00000004))
        check(call(op, 18, (ptr, ptr), item, None))
        check(call(op, 21))
        aborted = c.c_int()
        check(call(op, 22, (ptr,), c.byref(aborted)))
        if aborted.value or os.path.exists(path):
            raise OSError("回收站操作未完成")
    finally:
        if item:
            call(item, 2)
        if op:
            call(op, 2)
        ole.CoUninitialize()
