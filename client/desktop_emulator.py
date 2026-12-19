"""Start one desktop emulator with a private, in-process Intellivision hand controller."""

import fcntl
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

CLIENT = Path(__file__).resolve().parent
HANDSET = CLIENT / "controller"
UPSTREAM = CLIENT.parent.parent / "fujinet-jzintv"
REVISION = "fe4a0c4e7314ac0f7d3aadda9a09eb1c65677700"


def controller_emulator() -> Path:
    """Build once per version without editing the user's upstream emulator checkout."""
    inputs = ("handset.c", "handset.h", "handset_macos.m", "jzintv.patch")
    digest = hashlib.sha256(Path(__file__).read_bytes())
    for name in inputs:
        digest.update((HANDSET / name).read_bytes())
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    build = cache / "paralellia" / f"{sys.platform}-{platform.machine()}-{digest.hexdigest()[:16]}"
    build.mkdir(mode=0o700, parents=True, exist_ok=True)
    binary = build / "jzintv"
    with (build / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if binary.is_file():
            return binary
        print("Building the desktop controller emulator (first launch)…", file=sys.stderr, flush=True)
        with tempfile.TemporaryDirectory(dir=build) as temp:
            tree = Path(temp)
            # Build the reviewed revision even if the user's upstream tree has local changes.
            with tempfile.TemporaryFile() as archive:
                subprocess.run(["git", "-C", str(UPSTREAM), "archive", REVISION],
                               stdout=archive, check=True)
                archive.seek(0)
                subprocess.run(["tar", "-xf", "-"], cwd=tree, stdin=archive, check=True)
            subprocess.run(["git", "apply", "--ignore-space-change", str(HANDSET / "jzintv.patch")],
                           cwd=tree, check=True)
            source = tree / "src"
            for name in ("handset.c", "handset.h"):
                shutil.copyfile(HANDSET / name, source / name)
            system = "linux" if sys.platform.startswith("linux") else "osx"
            flags = subprocess.check_output(["sdl2-config", "--libs"], text=True).strip()
            options = []
            if system == "linux":
                flags += " -lX11"
            else:
                # The upstream build already compiles this file as Objective-C with AppKit.
                with (source / "gfx/gfx_sdl2_osx.m").open("ab") as output:
                    output.write(b"\n" + (HANDSET / "handset_macos.m").read_bytes())
                cflags = subprocess.check_output(["sdl2-config", "--cflags"], text=True).strip()
                flags += " -framework AppKit -framework Foundation -lobjc"
                options = [f"ARCH=-arch {platform.machine()}", "MACOS_VERSION_MIN=11.0",
                           f"SDL2_CFLAGS=-DUSE_SDL=2 {cflags}",
                           f"CC_MFILE=clang -arch {platform.machine()} {cflags}"]
            log = build / "build.log"
            with log.open("w") as output:
                result = subprocess.run(["make", "-j4", "-f", f"Makefile.{system}_sdl2",
                                         "GNU_READLINE=0", "OPT_FLAGS=-O2", "LTO=", f"SDL2_LFLAGS={flags}",
                                         *options, "../bin/jzintv"], cwd=source,
                                        stdout=output, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(f"emulator build failed; see {log}")
            (tree / "bin/jzintv").replace(binary)
    return binary


def main():
    profile, executable, *args = sys.argv[1:]
    enabled = os.environ.get("INTV_VIRTUAL_CONTROLLER", "1") != "0"
    # Custom emulator builds still receive the image and can opt into the same hooks.
    bundled = Path(executable).resolve() == (UPSTREAM / "bin/jzintv").resolve()
    if enabled and bundled:
        try:
            executable = str(controller_emulator())
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"Virtual controller unavailable ({error}). Starting the standard emulator.",
                  file=sys.stderr, flush=True)
            enabled = False
    env = os.environ.copy()
    if enabled:
        env["PARALELLIA_HANDSET_IMAGE"] = str(HANDSET / "handset.bmp")
        env["PARALELLIA_HANDSET_PROFILE"] = profile
        # Every USB controller input is also written here, to send when a control misbehaves.
        env.setdefault("PARALELLIA_INPUT_LOG", str(HANDSET.parent / "controller-log.txt"))
        # Wayland gives placement of ordinary top-level windows to the compositor.
        # XWayland lets this one process keep its two windows aligned on KDE.
        if sys.platform.startswith("linux") and env.get("WAYLAND_DISPLAY") and env.get("DISPLAY"):
            if "SDL_VIDEO_DRIVER" not in env:
                env.setdefault("SDL_VIDEODRIVER", "x11")
    else:
        env.pop("PARALELLIA_HANDSET_IMAGE", None)
    os.execvpe(executable, [executable, *args], env)


if __name__ == "__main__":
    main()
