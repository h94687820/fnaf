#!/usr/bin/env python3
"""Fast structural audit of the FNaF Android native build graph."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]

def read(path):
    p = ROOT / path
    if not p.is_file():
        raise SystemExit(f"FAIL: required file missing: {path}")
    return p.read_text(encoding="utf-8", errors="replace")

cmake = read("CMakeLists.txt")
ray_cmake = read("thirdparty/raylib/CMakeLists.txt")
ray_platforms = read("thirdparty/raylib/cmake/LibraryConfigurations.cmake")
ray_android = read("thirdparty/raylib/platforms/rcore_android.c")
manifest = read("app/src/main/AndroidManifest.xml")
gradle = read("app/build.gradle")
embedded = read("src/EmbeddedAssets.S")

def block(name):
    match = re.search(r"set\(" + re.escape(name) + r"\s+(.*?)\n\)", cmake, re.S)
    if not match:
        raise SystemExit(f"FAIL: CMake list {name} not found")
    tokens = [x.strip('"') for x in re.findall(r"[^\s]+", match.group(1))]
    return [x for x in tokens if not x.startswith("#") and x != "${ASSETS_BUNDLE}"]

sources = block("SOURCES")
headers = block("HEADERS")
for item in sources + headers:
    if item.startswith("${"):
        continue
    if not (ROOT / item).is_file():
        raise SystemExit(f"FAIL: CMake references missing file: {item}")

cpp_files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").glob("*.cpp"))
listed_cpp = {x for x in sources if x.endswith(".cpp")}
missing_cpp = sorted(set(cpp_files) - listed_cpp)
extra_cpp = sorted(listed_cpp - set(cpp_files))
if missing_cpp or extra_cpp:
    raise SystemExit(f"FAIL: CMake source graph mismatch; missing={missing_cpp}, extra={extra_cpp}")

# Resolve every quoted project-local include from each native translation unit/header.
checked = set(sources + headers)
for rel in sorted(checked):
    if not rel.endswith((".cpp", ".h", ".c", ".S")):
        continue
    content = read(rel)
    for inc in re.findall(r'^\s*#\s*include\s+"([^"]+)"', content, re.M):
        candidates = [(ROOT / rel).parent / inc, ROOT / inc]
        if not any(p.is_file() for p in candidates):
            raise SystemExit(f"FAIL: unresolved quoted include {inc!r} in {rel}")

required_cmake = [
    'if(ANDROID)', 'GRAPHICS_API_OPENGL_ES2',
    'add_library(main SHARED', 'target_link_libraries(main PRIVATE raylib',
    'ANativeActivity_onCreate', 'CMAKE_ANDROID_NDK'
]
for marker in required_cmake:
    if marker not in cmake:
        raise SystemExit(f"FAIL: Android application CMake contract missing: {marker}")

for marker in ['set(PLATFORM_CPP "PLATFORM_ANDROID")',
               'native_app_glue/android_native_app_glue.c',
               'set(CMAKE_POSITION_INDEPENDENT_CODE ON)',
               'set(LIBS_PRIVATE m log android EGL GLESv2 OpenSLES atomic c)']:
    if marker not in ray_platforms:
        raise SystemExit(f"FAIL: Raylib Android platform contract missing: {marker}")

for marker in ['void android_main(struct android_app *app)',
               'struct android_app *GetAndroidApp(void)']:
    if marker not in ray_android:
        raise SystemExit(f"FAIL: Raylib Android entry contract missing: {marker}")

if 'android.app.lib_name' not in manifest or 'android:value="main"' not in manifest:
    raise SystemExit("FAIL: Manifest NativeActivity library name does not match libmain.so")
if 'android.app.NativeActivity' not in manifest:
    raise SystemExit("FAIL: Manifest is not using NativeActivity")
if "ndkVersion '30.0.16248370'" not in gradle:
    raise SystemExit("FAIL: Gradle NDK version differs from the pinned CI toolchain")
if '.incbin "assets.bundle"' not in embedded:
    raise SystemExit("FAIL: embedded asset assembler does not include the generated bundle")
if 'assets.bundle' not in cmake or 'scripts/pack_assets.py' not in cmake:
    raise SystemExit("FAIL: CMake asset generation is not connected to the native target")

print("PASS: CMake source graph")
print(f"PASS: all {len(cpp_files)} game translation units are included")
print(f"PASS: all {len(headers)} declared headers exist")
print("PASS: quoted project includes resolve")
print("PASS: Raylib Android NativeActivity + native_app_glue contract")
print("PASS: Android manifest / libmain.so / NDK version agree")
print("PASS: asset bundle generation is connected to the embedded assembler")
