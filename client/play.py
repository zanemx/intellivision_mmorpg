"""Cross-platform launcher (macOS and Linux): FujiNet adapter + jzIntv for one profile.

Does the same job as run.sh without its Linux-only tools (ss, flock).
Launch one client per player to connect to the hosted realm:

    python3 client/play.py                     # default profile
    python3 client/play.py --profile roger     # a second player, new window
    python3 client/play.py --server http://192.168.1.20:8000

Options after `--` go to jzIntv (for example `-- -f1` for fullscreen).
"""

import argparse
import fcntl
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

CLIENT = Path(__file__).resolve().parent
TOOLS = CLIENT.parent.parent  # sibling folders of the repo, as in client/README.md
sys.path.insert(0, str(CLIENT))
from profile import prepare_profile  # noqa: E402


def free_port_pair(start: int = 19852, stop: int = 19952) -> int:
    """First even port where both it and the next one can be bound on localhost."""
    for port in range(start, stop, 2):
        sockets = []
        try:
            for candidate in (port, port + 1):
                s = socket.socket()
                s.bind(("127.0.0.1", candidate))
                sockets.append(s)
            return port
        except OSError:
            continue
        finally:
            for s in sockets:
                s.close()
    sys.exit("No free local FujiNet port pair.")


def wait_for_listener(port: int, backend: subprocess.Popen, log: Path) -> None:
    for _ in range(50):
        if backend.poll() is not None:
            break
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.2)
    print("The local FujiNet backend did not start:", file=sys.stderr)
    print("".join(log.read_text(errors="replace").splitlines(True)[-15:]), file=sys.stderr)
    sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch one Paralellia client.")
    parser.add_argument("--profile", default="default")
    parser.add_argument("--server", default=os.environ.get("INTV_SERVER_URL", "https://paralellia.73-114-44-177.sslip.io"),
                        help="master list address (default %(default)s)")
    parser.add_argument("--jzintv", default=os.environ.get(
        "JZINTV_FUJINET", TOOLS / "fujinet-jzintv" / "bin" / "jzintv"))
    parser.add_argument("--fujinet", default=os.environ.get(
        "FUJINET_PC", TOOLS / "fujinet-firmware" / "build-rs232" / "fujinet"))
    parser.add_argument("jzintv_args", nargs="*", help="extra jzIntv options, after --")
    args = parser.parse_args()

    for label, path in (("jzIntv", args.jzintv), ("FujiNet backend", args.fujinet)):
        if not Path(path).is_file():
            sys.exit(f"{label} not found at {path}; see client/README.md or pass --jzintv/--fujinet.")

    try:
        sd = prepare_profile(args.profile, args.server)
    except ValueError as error:
        sys.exit(str(error))
    # One running copy per profile and server, like run.sh's flock.
    lock = os.open(sd, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(f"Profile '{args.profile}' is already running on this server. Choose another --profile.")

    port = free_port_pair()
    with tempfile.TemporaryDirectory(prefix="intv-fujinet.") as work:
        config = Path(work) / "fnconfig.ini"
        config.write_text(f"[BOIP]\nenabled=1\nhost=127.0.0.1\nport={port}\n")
        log = Path(work) / "backend.log"
        fujinet = Path(args.fujinet).resolve()
        with log.open("w") as log_file:
            backend = subprocess.Popen(
                [str(fujinet), "-u", f"http://127.0.0.1:{port + 1}/", "-c", str(config), "-s", str(sd)],
                cwd=fujinet.parent, stdout=log_file, stderr=subprocess.STDOUT)
        try:
            wait_for_listener(port, backend, log)
            subprocess.run([sys.executable, str(CLIENT / "desktop_emulator.py"), args.profile,
                            str(args.jzintv), "-z3", f"--fujinet=127.0.0.1:{port}",
                            # Keypad for real controllers on a USB adapter; harmless without one.
                            f"--kbdhackfile={CLIENT / 'controller' / 'usb-controller.kbd'}",
                            # The adapter's disc is digital. jzIntv autocenters sticks on macOS and
                            # Windows, and keypad presses that leak onto the axes can drag that
                            # center until disc pushes stop registering. Linux already uses noac.
                            "--js0=noac", "--js1=noac",
                            *args.jzintv_args,
                            "-e", str(CLIENT / "bios" / "miniexec.bin"),
                            "-g", str(CLIENT / "bios" / "minigrom.bin"),
                            str(CLIENT / "intv-fujinet-controller.bin")])
        except KeyboardInterrupt:
            pass
        finally:
            backend.terminate()
            try:
                backend.wait(timeout=5)
            except subprocess.TimeoutExpired:
                backend.kill()


if __name__ == "__main__":
    main()
