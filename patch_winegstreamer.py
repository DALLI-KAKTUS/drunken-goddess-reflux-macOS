#!/usr/bin/env python3
"""Turn off D3D/D3D11 output in Wine's winegstreamer.dll video decoders.

Unreal Engine games that play videos through Media Foundation (WmfMedia) can
show black or invisible video surfaces on macOS with D3DMetal, because the
decoder hands frames over as D3D11 (NV12) textures. With MF_SA_D3D_AWARE and
MF_SA_D3D11_AWARE set to FALSE, frames are delivered in system memory instead.

The script finds every
    lea  rdx, [rip+MF_SA_D3D_AWARE | MF_SA_D3D11_AWARE]
    mov  r8d, 1
    call [rax+0xa8]        ; IMFAttributes::SetUINT32
in the x86_64 PE winegstreamer.dll and changes the 1 to 0.

Usage:
    patch_winegstreamer.py /path/to/Wrapper.app            # apply
    patch_winegstreamer.py /path/to/Wrapper.app --revert   # restore original
    patch_winegstreamer.py /path/to/Wrapper.app --check    # report only
"""
import argparse, os, shutil, struct, sys, tempfile, uuid
from pathlib import Path

GUIDS = {
    "MF_SA_D3D_AWARE": "eaa35c29-775e-488e-9b61-b3283e49583b",
    "MF_SA_D3D11_AWARE": "206b4fc8-fcf9-4c51-afe3-9764369e33a0",
}
TAIL_ON = b"\x41\xb8\x01\x00\x00\x00\xff\x90\xa8\x00\x00\x00"
TAIL_OFF = b"\x41\xb8\x00\x00\x00\x00\xff\x90\xa8\x00\x00\x00"
CW_HACK = b"Skipping NV12 output format"


def sections(d):
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    if d[pe:pe + 4] != b"PE\0\0":
        sys.exit("not a PE file")
    n = struct.unpack_from("<H", d, pe + 6)[0]
    opt = struct.unpack_from("<H", d, pe + 20)[0]
    out = []
    for i in range(n):
        o = pe + 24 + opt + 40 * i
        name = d[o:o + 8].rstrip(b"\0").decode(errors="replace")
        vsize, va, rsize, raw = struct.unpack_from("<IIII", d, o + 8)
        out.append((name, va, vsize, raw, rsize))
    return out


def find_sites(d):
    secs = sections(d)
    def off2rva(off):
        for _, va, _, raw, rsize in secs:
            if raw <= off < raw + rsize:
                return va + off - raw
    text = next(s for s in secs if s[0] == ".text")
    _, tva, _, traw, trsize = text
    targets = {}
    for name, g in GUIDS.items():
        b = uuid.UUID(g).bytes_le
        i = d.find(b)
        while i != -1:
            targets[off2rva(i)] = name
            i = d.find(b, i + 1)
    sites = []
    i = d.find(b"\x48\x8d\x15", traw, traw + trsize)
    while i != -1:
        disp = struct.unpack_from("<i", d, i + 3)[0]
        tgt = tva + (i - traw) + 7 + disp
        if tgt in targets:
            tail = bytes(d[i + 7:i + 19])
            if tail in (TAIL_ON, TAIL_OFF):
                sites.append((i, targets[tgt], tail == TAIL_OFF))
        i = d.find(b"\x48\x8d\x15", i + 1, traw + trsize)
    return sites


def dll_path(wrapper):
    p = Path(wrapper)
    if p.suffix.lower() == ".dll":
        return p
    return p / "Contents/SharedSupport/wine/lib/wine/x86_64-windows/winegstreamer.dll"


def write_atomic(path, data):
    """Write to a temp file and rename it over path, so a process that has the
    old file mapped keeps its copy intact."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".winegstreamer-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def patch(wrapper, check=False, quiet=False):
    """Apply the patch. Returns the number of sites changed (0 if already done)."""
    log = (lambda *a: None) if quiet else print
    dll = dll_path(wrapper)
    if not dll.is_file():
        raise SystemExit(f"not found: {dll}")
    backup = dll.with_name(dll.name + ".orig")
    d = bytearray(dll.read_bytes())
    if CW_HACK in d:
        log("warning: this DLL has CrossOver's 'hide NV12 on macOS' hack; "
            "this script does not remove it, videos may still stay black")
    sites = find_sites(d)
    if not sites:
        raise SystemExit("no matching code found; this Wine build is not supported")
    for off, name, done in sites:
        log(f"  {hex(off)}  {name}  {'already 0' if done else '1 -> 0'}")
    todo = [s for s in sites if not s[2]]
    if check or not todo:
        if not todo:
            log("already patched")
        return 0
    if not backup.exists():
        shutil.copy2(dll, backup)
    for off, _, _ in todo:
        d[off + 9] = 0
    write_atomic(dll, bytes(d))
    log(f"patched {len(todo)} site(s); original saved as {backup.name}")
    return len(todo)


def revert(wrapper):
    dll = dll_path(wrapper)
    backup = dll.with_name(dll.name + ".orig")
    if not backup.is_file():
        raise SystemExit("no backup (.orig) to restore")
    write_atomic(dll, backup.read_bytes())
    backup.unlink()
    print("restored original winegstreamer.dll")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wrapper", help="Sikarugir wrapper .app (or a winegstreamer.dll)")
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.revert:
        revert(a.wrapper)
    else:
        patch(a.wrapper, check=a.check)


if __name__ == "__main__":
    main()
