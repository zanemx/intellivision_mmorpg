# Client setup and rebuild

## One-time Linux setup

You need Git, a C/C++ toolchain, GNU Make, SDL2 development files, CMake, Ninja,
and Linux's `ss` command (iproute2). Install the dependencies for your
distribution before building. From the MMORPG repo root, build the two tools in
sibling folders:

```sh
git clone https://github.com/FujiNetWIFI/jzintv.git ../fujinet-jzintv
git clone https://github.com/FujiNetWIFI/fujinet-firmware.git ../fujinet-firmware

make -C ../fujinet-jzintv/src -j4 -f Makefile.linux_sdl2 \
  GNU_READLINE=0 LTO= SDL2_LFLAGS="$(sdl2-config --libs)" ../bin/jzintv
cmake -S ../fujinet-firmware -B ../fujinet-firmware/build-rs232 \
  -G Ninja -DFUJINET_TARGET=RS232 -DCMAKE_BUILD_TYPE=Release
cmake --build ../fujinet-firmware/build-rs232 --target fujinet
```

If you already have either tool, skip its clone/build and set
`JZINTV_FUJINET` or `FUJINET_PC` to its executable path. If a FujiNet backend
is already serving BoIP, set `FUJINET_BOIP=host:port` and the launcher won't
start another one. The automatic backend uses loopback ports 19852 and 19853;
nothing binds to the LAN. For silent troubleshooting, set
`SDL_AUDIODRIVER=dummy`. Set `FUJINET_LOG=/absolute/path` to keep the automatic
backend log after closing the emulator.

Alternatively, open the bundled `intv-fujinet-controller.bin` in FujiNet Go
with its `.cfg` beside it. FujiNet Go has its own BIOS setup.

## What the ROM calls

Start the [FastAPI server](../server/README.md) first, verify `/healthz`,
and leave it running on port 8000. Then run `./client/run.sh` in a second
terminal. The launcher starts FujiNet only. If the API was unavailable when
the ROM booted, restart the client after the health check succeeds.

The ROM asks FujiNet to POST
`http://127.0.0.1:8000/launch-count` once per boot, then reads the returned count.
That address is local to the machine running the FujiNet backend. The screen
shows `API: RESPONDED` only after it reads and validates the count.

## Rebuild the status ROM

Run from `client/source/` with IntyBASIC and SDK1600 installed:

```sh
/path/to/IntyBASIC/intybasic fujinet-controller.bas /tmp/intv-net.asm /path/to/IntyBASIC
/path/to/sdk1600/bin/as1600 -o ../intv-fujinet-controller.bin /tmp/intv-net.asm
```

Keep the generated `.bin` and `.cfg` together. The status ROM is adapted from
Oscar Toledo G.'s IntyBASIC demo; see `source/LICENSE`. The mailbox and HTTP
commands are documented in the
[FujiNet Intellivision programming guide](https://github.com/FujiNetWIFI/fujinet-firmware/wiki/FujiNet-Programming-Guide-for-the-Intellivision).

## Bundled mini firmware

Joe Zbiciak's Mini EXEC and Mini GROM are GPL-2.0-or-later firmware replacements,
not the original Mattel firmware. Source and GPL text are in `bios/`, from
[SDK1600 revision 07a9e1e7](https://github.com/intelliputer/sdk1600/tree/07a9e1e756d0aa36c8965d9a7beea548d28a4b87/src/mini).
To regenerate the binaries from `client/bios/`:

```sh
as1600 -o miniexec.bin source/miniexec.asm
truncate -s 8192 miniexec.bin
as1600 -o minigrom-words.bin source/minigrom.asm
cc source/gromfix.c -o gromfix
./gromfix < minigrom-words.bin > minigrom.bin
```
