# Client setup and rebuild

## One-time Linux setup

You need Git, a C/C++ toolchain, GNU Make, SDL2 development files, CMake, Ninja,
Python 3, and Linux's `ss` (iproute2) and `flock` (util-linux). Install the dependencies for your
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
start another one. Each automatic backend takes a free pair of loopback ports starting at 19852/19853. For silent troubleshooting, set
`SDL_AUDIODRIVER=dummy`. Set `FUJINET_LOG=/absolute/path` to keep the automatic
backend log after closing the emulator.

Alternatively, open the bundled `intv-fujinet-controller.bin` in FujiNet Go
with its `.cfg` beside it. FujiNet Go has its own BIOS setup.

## What the ROM calls

Start the [FastAPI server](../server/README.md) first, verify `/healthz`,
and leave it running on port 8000. Then run `./client/run.sh` in a second
terminal. The launcher starts FujiNet only. The ROM retries loading the player while the server is unavailable.

The default profile talks to `http://127.0.0.1:8000` on the machine running
the adapter. To select a different player or server, put launcher options
before any jzIntv arguments:

```sh
./client/run.sh
./client/run.sh --profile caleb
./client/run.sh --profile caleb --server http://192.168.1.20:8000 -f1
```

`INTV_SERVER_URL` sets the default for `--server`. Use the same server address
each time. Each origin gets a separate SD directory inside the profile so a
different server cannot receive an existing player's credential. Launch different profiles in separate terminals to play on one computer.

On first boot, the ROM registers via `POST /players`, saves the private token
in a FujiNet AppKey, and verifies it by reading it back. Each boot enters the room with `POST /v2/room` and records
the launch with `POST /launch-count`. The arrows or controller disc move the
avatar in four-pixel steps. Each `POST /v2/room/{x}/{y}` sends the same token
and the avatar moves when the server confirms the save. While idle, the ROM
polls the room roughly twice per second. Both requests return all active players with their assigned colors.
The ROM draws up to eight hardware sprites directly. In a larger room it
draws additional heroes with background tiles. When crowded tiles or off-grid
positions require more sprites, the excess sprites alternate across frames.
The save directory lives under
`${XDG_DATA_HOME:-~/.local/share}/intellivision-mmorpg/profiles/<profile>/`.
Copying a profile to another machine transfers its identity. Keep profile
backups and optional adapter debug logs private.

For FujiNet Go or an existing `FUJINET_BOIP` backend, the adapter owns the
SD directory. The ROM uses creator `494d`, app `01`, key `01` for the
credential and key `02` for the server origin (ASCII bytes, up to 64 bytes,
no trailing slash or newline). An absent server key selects localhost.
Use separate SD storage for each profile and server on an external adapter.

## Rebuild the ROM

Run from `client/source/` with IntyBASIC and SDK1600 installed:

```sh
/path/to/IntyBASIC/intybasic fujinet-controller.bas /tmp/intv-net.asm /path/to/IntyBASIC
/path/to/sdk1600/bin/as1600 -o ../intv-fujinet-controller.bin /tmp/intv-net.asm
```

Keep the generated `.bin` and `.cfg` together. The ROM is adapted from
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
