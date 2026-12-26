#!/usr/bin/env python3
"""Verify the Android ARM64 shared library and its required native entry symbols."""
from pathlib import Path
import subprocess
import sys

def run(tool, *args):
    result = subprocess.run([str(tool), *args], text=True, capture_output=True)
    if result.returncode != 0:
        raise SystemExit(
            f"FAIL: {Path(tool).name} exited {result.returncode}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result.stdout

if len(sys.argv) != 3:
    raise SystemExit("Usage: verify_android_elf.py <libmain.so> <ndk-root>")

library = Path(sys.argv[1]).resolve()
ndk = Path(sys.argv[2]).resolve()
if not library.is_file():
    raise SystemExit(f"FAIL: native library not found: {library}")

bin_dir = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
readelf = bin_dir / "llvm-readelf"
nm = bin_dir / "llvm-nm"
for tool in (readelf, nm):
    if not tool.is_file():
        raise SystemExit(f"FAIL: required NDK inspection tool missing: {tool}")

header = run(readelf, "-h", str(library))
if "AArch64" not in header:
    raise SystemExit("FAIL: libmain.so is not AArch64\n" + header)

defined = run(nm, "-D", "--defined-only", str(library))
required = ("ANativeActivity_onCreate", "GetAndroidApp",
            "g_embeddedAssetsBundle", "g_embeddedAssetsBundleEnd")
missing = [symbol for symbol in required if symbol not in defined]
if missing:
    raise SystemExit("FAIL: required native symbols are not exported/defined: "
                     + ", ".join(missing) + "\n" + defined[-5000:])

undefined = run(nm, "-D", "--undefined-only", str(library))
for symbol in required:
    if symbol in undefined:
        raise SystemExit(f"FAIL: required project symbol remains undefined: {symbol}")

print("PASS: ELF machine is AArch64")
print("PASS: NativeActivity, Raylib app access and embedded-asset symbols are defined")
print("PASS: no required project entry or asset symbols remain undefined")
