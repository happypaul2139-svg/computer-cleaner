"""APFS metadata estimates only; never treat clone IDs as hashes."""
import ctypes
import os
import struct
import sys

if sys.platform == "darwin":
    _getattrlist = ctypes.CDLL(None).getattrlist
    # ATTR_CMNEXT_PRIVATESIZE | ATTR_CMNEXT_CLONEID | ATTR_CMNEXT_CLONE_REFCNT
    _request = struct.pack("=HH5I", 5, 0, 0, 0, 0, 0, 0x1108)


def account(info, path, allocated):
    if sys.platform != "darwin" or allocated is None:
        info["unknown"] = True
        return
    buf = ctypes.create_string_buffer(32)
    if _getattrlist(os.fsencode(path), _request, buf, len(buf), 0x20):
        info["unknown"] = True
        return
    length, private, clone, refs = struct.unpack_from("=IQQI", buf)
    if length != 24 or private > allocated:
        info["unknown"] = True
        return
    info["private"] = info.get("private", 0) + private
    shared = allocated - private
    if shared:
        if not clone or refs < 2:
            info["unknown"] = True
            return
        # String keys preserve 64-bit IDs across JSON.
        info.setdefault("shared", []).append([str(clone), refs, shared])
