"""Assemble the web player folder to upload to a website (see client/web/README.md).

    python3 tools/build_web.py [OUT_DIR] [--realm URL] [--realm-id N]

Copies the page, the FujiNet adapter, the web jzIntv build, the current
cartridge and the bundled BIOS into OUT_DIR (default build/lelia-play) and
writes OUT_DIR.zip beside it. --realm/--realm-id override the page's realm.
"""
import argparse
import hashlib
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "client" / "web"
FILES = {
    "index.html": WEB / "index.html",
    "fujinet.js": WEB / "fujinet.js",
    "jzintv.js": WEB / "jzintv.js",
    "jzintv.wasm": WEB / "jzintv.wasm",
    "paralellia.kbd": WEB / "paralellia.kbd",
    "paralellia.bin": ROOT / "client" / "intv-fujinet-controller.bin",
    "paralellia.cfg": ROOT / "client" / "intv-fujinet-controller.cfg",
    "miniexec.bin": ROOT / "client" / "bios" / "miniexec.bin",
    "minigrom.bin": ROOT / "client" / "bios" / "minigrom.bin",
    "BIOS-COPYING.txt": ROOT / "client" / "bios" / "COPYING",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", nargs="?", default=str(ROOT / "build" / "lelia-play"))
    parser.add_argument("--realm", help="realm origin, such as https://realm.example.com")
    parser.add_argument("--realm-id", type=int, help="the realm's number in its realm list")
    args = parser.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    digest = hashlib.sha256()
    for name, source in FILES.items():
        shutil.copyfile(source, out / name)
        digest.update((out / name).read_bytes())
    page = (out / "index.html").read_text()
    if args.realm:
        page = re.sub(r'const REALM = "[^"]*";', f'const REALM = "{args.realm.rstrip("/")}";', page)
    if args.realm_id:
        page = re.sub(r"const REALM_ID = \d+;", f"const REALM_ID = {args.realm_id};", page)
    # A new build number makes browsers fetch the new cartridge and emulator.
    page = page.replace("<head>\n", f'<head>\n<meta name="build" content="{digest.hexdigest()[:12]}">\n', 1)
    (out / "index.html").write_text(page)
    archive = shutil.make_archive(str(out), "zip", out.parent, out.name)
    print(f"wrote {out} and {archive}")


if __name__ == "__main__":
    main()
