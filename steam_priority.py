"""Manual macOS smoke test. Run with a Steam Wine runtime and MinGW-w64 on PATH."""
import argparse
import ctypes as ct
import os
from pathlib import Path
import select
import struct
import subprocess
import tempfile


def priorities(exe):
    # A WOW64 launch can go through start.exe. Find the PID mapping this exact PE file.
    output = subprocess.check_output(["/usr/sbin/lsof", "-nP", "-a", "-d", "txt", "-Fp", "--", exe], text=True)
    pid, = {int(s[1:]) for s in output.splitlines() if s.startswith("p")}
    info = ct.CDLL("/usr/lib/libproc.dylib").proc_pidinfo
    info.argtypes = (ct.c_int, ct.c_int, ct.c_uint64, ct.c_void_p, ct.c_int)
    ids = (ct.c_uint64 * 256)()
    size = info(pid, 28, 0, ids, ct.sizeof(ids))  # PROC_PIDLISTTHREADIDS
    thread = struct.Struct("=QQ8i64s")  # struct proc_threadinfo
    buf = ct.create_string_buffer(thread.size)
    result = {}
    for tid in ids[:max(size, 0) // 8]:
        if info(pid, 15, tid, buf, len(buf)) == len(buf):  # PROC_PIDTHREADID64INFO
            fields = thread.unpack(buf)
            result[fields[-1].partition(b"\0")[0]] = fields[8]  # pth_priority, the base priority
    return result[b"SojuMain"], result[b"SojuWorker"]


def check(runtime, prefix, arch, stock, env):
    exe = prefix / f"drive_c/Soju-{arch}.exe"
    source = Path(__file__).with_suffix(".c")
    subprocess.run([arch + "-w64-mingw32-gcc", "-O2", source, "-o", exe], check=True)
    values = []
    with subprocess.Popen([runtime / "bin/wine", "C:\\" + exe.name], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, env=env) as proc:
        for step in ("startup", "disabled", "restored"):
            if not select.select([proc.stdout], [], [], 20)[0] or proc.stdout.readline().strip() != b"ready":
                raise RuntimeError(f"{arch}: failed at {step}")
            values.append(priorities(exe))
            proc.stdin.write(b"x")
            proc.stdin.flush()
        if proc.wait(timeout=10):
            raise RuntimeError(f"{arch}: Windows checks failed")
    initial, disabled, restored = values
    print(arch, "main and worker priorities", values)
    if (initial != (disabled if stock else restored) or disabled[0] != disabled[1] or
            restored[0] <= disabled[0] or restored[1] != disabled[1]):
        raise RuntimeError("Unexpected Wine priority boost")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--stock", action="store_true", help="expect the Wine 11.0 startup bug")
    args = parser.parse_args()
    runtime = args.runtime.resolve()
    with tempfile.TemporaryDirectory() as directory:
        prefix = Path(directory).resolve() / "prefix"
        env = dict(PATH=os.environ["PATH"], HOME=directory, WINEPREFIX=str(prefix), WINEDEBUG="-all", MVK_CONFIG_LOG_LEVEL="0",
                   WINEDLLOVERRIDES="winemenubuilder.exe=d;mscoree,mshtml=d;winemac.drv,winex11.drv=d")
        try:
            subprocess.run([runtime / "bin/wine", "cmd", "/c", "exit 0"], env=env, timeout=90, check=True)
            for arch in ("x86_64", "i686"):
                check(runtime, prefix, arch, args.stock, env)
        finally:
            subprocess.run([runtime / "bin/wineserver", "-w"], env=env, timeout=30, check=True)
