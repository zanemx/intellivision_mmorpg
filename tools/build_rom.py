"""Build client/intv-fujinet-controller.bin and .cfg from client/source/.

The ROM keeps its larger arrays in JLP RAM ($8040-$9BFF). Two fixes make
JLP and FujiNet coexist, and this script applies both:

1. IntyBASIC's startup clears all JLP RAM, $8040-$9F7F. That also writes
   zeros over the FujiNet mailbox ($9C00-$9F3F) and erases its "FN"
   signature, so the ROM would report FujiNet offline. The clear is cut
   to $8040-$9BFF.
2. The .cfg gets `fujinet = 1` under [vars], which tells the FujiNet
   cartridge (and the FujiNet jzIntv) to keep the mailbox inside JLP's
   window. It also gets `voice = 1` ("enhanced by the Intellivoice"), so
   jzIntv turns the Intellivoice on for the NPC greetings unless the
   player passes -v0.

Usage, from the repo root:
    python3 tools/build_rom.py [--intybasic DIR] [--as1600 PATH]
or set INTYBASIC_DIR and AS1600.
"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import npc_voices  # noqa: E402  (tools/npc_voices.py)

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "client" / "source"
OUTPUT = ROOT / "client" / "intv-fujinet-controller"
SPRITES = ROOT / "world" / "assets" / "sprites"

JLP_CLEAR = "\tMVII #$1F40,R1\t\t; Words of 16 bits\n\tMVII #$8040,R4\t\t; 16-bit scratch RAM\n"
SAFE_CLEAR = ("\tMVII #$1BC0,R1\t\t; $8040-$9BFF only: $9C00-$9F3F is the FujiNet mailbox\n"
              "\tMVII #$8040,R4\t\t; 16-bit scratch RAM\n")


def bitmap_rows(path: Path) -> str:
    """One native GRAM card: transparent pixels and one opaque foreground ink."""
    with Image.open(path) as image:
        if image.size != (8, 8):
            raise ValueError(f"{path}: expected an 8x8 GRAM card")
        pixels = image.convert("RGBA")
    colors = {pixels.getpixel((x, y)) for y in range(8) for x in range(8)}
    if {color[3] for color in colors} != {0, 255} or sum(c[3] == 255 for c in colors) != 1:
        raise ValueError(f"{path}: expected one solid ink and transparent background")
    lines = []
    for y in range(8):
        bits = "".join("1" if pixels.getpixel((x, y))[3] else "0" for x in range(8))
        lines.append(f'    BITMAP "{bits}"\n')
    return "".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--intybasic", default=os.environ.get("INTYBASIC_DIR"),
                        help="IntyBASIC folder holding the intybasic binary and its library")
    parser.add_argument("--as1600", default=os.environ.get("AS1600") or shutil.which("as1600"),
                        help="path to as1600 (from SDK1600 or jzIntv)")
    args = parser.parse_args()
    if not args.intybasic or not args.as1600:
        sys.exit("Give --intybasic and --as1600, or set INTYBASIC_DIR and AS1600.")
    intybasic_dir = Path(args.intybasic).resolve()
    compiler = intybasic_dir / "intybasic"

    with tempfile.TemporaryDirectory() as work:
        build = Path(work)
        shutil.copyfile(SOURCE / "fujinet-controller.bas", build / "fujinet-controller.bas")
        for asset in ("classes/warrior", "classes/warrior_step", "classes/priest",
                      "classes/priest_step", "classes/mage", "classes/mage_step",
                      "npcs/village_elder", "monsters/forest_wolf", "monsters/cellar_rat",
                      "monsters/ghost"):
            sprite = SPRITES / (asset + ".png")
            (build / (sprite.stem + ".bas")).write_text(bitmap_rows(sprite), encoding="ascii")
        npc_voices.generate(build)
        asm = build / "game.asm"
        subprocess.run([str(compiler), "--jlp", "fujinet-controller.bas", str(asm),
                        str(intybasic_dir)], cwd=build, check=True)
        text = asm.read_text(encoding="latin-1")
        if text.count(JLP_CLEAR) != 1:
            sys.exit("Could not find IntyBASIC's JLP RAM clear to patch; check the IntyBASIC version.")
        asm.write_text(text.replace(JLP_CLEAR, SAFE_CLEAR), encoding="latin-1")
        binary = Path(work) / "game.bin"
        result = subprocess.run([args.as1600, "-o", str(binary), str(asm)],
                                capture_output=True, text=True)
        if result.returncode != 0 or "ERRORS DETECTED 0" not in result.stdout + result.stderr:
            sys.exit(result.stdout + result.stderr)
        cfg = binary.with_suffix(".cfg").read_text(encoding="ascii")
        if "jlp = 1" not in cfg:
            sys.exit("Expected 'jlp = 1' in the generated .cfg.")
        cfg = cfg.replace("jlp = 1\n", "jlp = 1\nfujinet = 1\nvoice = 1\n")
        shutil.copyfile(binary, OUTPUT.with_suffix(".bin"))
        OUTPUT.with_suffix(".cfg").write_text(cfg, encoding="ascii")
    print(f"wrote {OUTPUT.with_suffix('.bin').relative_to(ROOT)} and .cfg")


if __name__ == "__main__":
    main()
