# Web player

A browser version of the cartridge for beta testers: jzIntv compiled to
WebAssembly, an on-screen controller, and a FujiNet adapter (`fujinet.js`)
that sends the cartridge's requests straight to the realm. It is a folder of
static files; any web host works, with nothing to run on it.

## Put it online

When the cartridge or web files change, rebuild and publish the player.
The realm's deployment timer watches server and world content and does
not publish this folder. Server-only changes need no new web build.

1. `python3 tools/build_web.py` writes `build/lelia-play/` and
   `build/lelia-play.zip` with the current cartridge.
2. Upload the folder's files (for example by FTP) to a folder on the site,
   such as `leliaonline.com/play/`. Upload `jzintv.wasm` and the `.bin`
   files in binary mode.
3. The realm must allow the site: `INTV_WEB_ORIGINS` on the server (default
   leliaonline.com, http and https, with or without www).

The page plays the FINKEEP realm. `--realm URL --realm-id N` builds it for
another realm.

## Beta keys

Use **Beta keys** in the realm dashboard with the administrator password.
Create a batch by pasting one tester name per line. Save the keys immediately.
Regenerating a key signs out every browser and keeps the same heroes.
The optional FINKEEP-hosted build is at
[Play in a browser](https://paralellia.73-114-44-177.sslip.io/v1/web/).

On the realm's server, from `server/` with its `INTV_DATABASE_URL`:

    python beta_keys.py create TESTER1 TESTER2   # prints each beta key once
    python beta_keys.py list                     # last use and heroes
    python beta_keys.py regenerate TESTER1     # replacement for the same heroes
    python beta_keys.py revoke TESTER1           # signs its browsers out

A tester enters the beta key once per browser. **Use another beta key** at the top of
the page signs that browser out.

## Controls

The on-screen disc, keypad and side buttons work with a mouse or touch. On a
keyboard: arrows for the disc, 0-9 for the keypad, Enter for ENTER,
Backspace for CLEAR, Space, Z and X for the side buttons (`paralellia.kbd`).
jzIntv starts, with sound, on the first click or tap.

**Real Intellivision controllers** on a USB adapter such as the Ultimate PC
Interface work too. jzIntv in the browser can't open USB joysticks, so the
page reads the adapter with the browser's Gamepad API and sends the keys
`paralellia.kbd` binds to the controller: all 16 disc directions (Q W E R T Y
U I O P A S D F G H, counterclockwise from east), the side buttons and the
keypad. Button numbers follow `client/controller/usb-controller.kbd` (side
buttons 0-2, keypad 8-19); a disc sent as a hat switch on axis 9 works too.
The player plugs in the adapter and presses a button on it; the line under the
screen names the controller and the on-screen pad lights up with each press.
It needs the page on https:// (or localhost).

Attack with **2** up, **4** left, **6** right or **8** down. Each press
attacks once. To break a dummy as a warrior, stand directly below it and
press **2** three times, leaving at least half a second between hits.

## Rebuilding the emulator

`jzintv.js` and `jzintv.wasm` are built from FujiNetWIFI/jzintv at fe4a0c4
with `jzintv-web.patch` (the FujiNet web transport, the fixed command line
and two small build fixes). Convert `src/jzintv_em.c` to LF line endings
first (`sed -i 's/\r$//'`), apply the patch, then with emscripten (SDL1):

    make -f Makefile.emscripten_sdl1 X=.js LFLAGS="-s EXPORTED_RUNTIME_METHODS=['FS','ccall'] -s EXPORTED_FUNCTIONS=['_main','_fujinet_web_reply','_malloc','_free']"

from `src/`; the build lands in `bin/`.
