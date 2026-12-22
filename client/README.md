# Client setup and rebuild

## Join the public realm

After the one-time setup below, run the command for your platform from the repo root.

| Platform | Default profile | Second profile |
| --- | --- | --- |
| macOS | `python3 client/play.py` | `python3 client/play.py --profile roger` |
| Linux | `./client/run.sh` | `./client/run.sh --profile roger` |

Both launchers use the public HTTPS server that lists FINKEEP by default. To check your
connection, open the [readiness check](https://paralellia.73-114-44-177.sslip.io/readyz). Once you enter the
grounds, your hero appears on the [dashboard map and roster](https://paralellia.73-114-44-177.sslip.io/dashboard).

## Desktop hand controller

Each windowed game opens an original-style Intellivision controller along its
right edge. Click a side button to select, or hold and drag on the disc to
move. The twelve keypad keys are available to ROMs that read them. The
controller follows its game when moved, resized or minimized. Fullscreen
hides it until you return to windowed play. Arrow keys and Right Shift also work.
[See the controller beside a running ROM](../docs/screenshots/desktop-hand-controller.png).

On first launch with the standard sibling jzIntv checkout, the launcher builds
and caches a controller-enabled emulator in the user cache (`paralellia/`).
The build uses SDL2 2.0.18 or newer and, on Linux, the X11 development headers
and library. KDE Wayland uses XWayland for window placement. A custom
`--jzintv` or `JZINTV_FUJINET` executable needs the same hooks to show the
controller. If the build fails, the launcher reports the error and runs the
existing emulator. [Controller artwork credit](controller/ARTWORK.md)

For keyboard or physical gamepad play without the desktop panel, set
`INTV_VIRTUAL_CONTROLLER=0` before either launch command. On an actual
Intellivision, use the cartridge and console controller as usual. This
feature runs entirely in the desktop emulator.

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

## One-time macOS setup (Apple Silicon)

`run.sh` needs Linux tools, so on a Mac use `client/play.py`, which does
the same job. Not yet tried on a real Mac; if a step fails, note the error.

Install Xcode's command line tools (`xcode-select --install`) and
[Homebrew](https://brew.sh), then from the folder that contains this repo
(so the tools land beside it):

```sh
brew install sdl2 mbedtls@3 cmake ninja
git clone https://github.com/FujiNetWIFI/jzintv.git fujinet-jzintv
git clone https://github.com/FujiNetWIFI/fujinet-firmware.git

make -C fujinet-jzintv/src -j8 -f Makefile.osx_sdl2 GNU_READLINE=0 LTO= \
  ARCH="-arch arm64" MACOS_VERSION_MIN=11.0 \
  SDL2_CFLAGS="-DUSE_SDL=2 $(sdl2-config --cflags)" \
  SDL2_LFLAGS="$(sdl2-config --libs) -framework AppKit -framework Foundation -lobjc" \
  ../bin/jzintv
cmake -S fujinet-firmware -B fujinet-firmware/build-rs232 -G Ninja \
  -DFUJINET_TARGET=RS232 -DCMAKE_BUILD_TYPE=Release \
  -DMBEDTLS_ROOT_DIR="$(brew --prefix mbedtls@3)"
cmake --build fujinet-firmware/build-rs232 --target fujinet
```

Start one player per Terminal window from the repo root:

```sh
python3 client/play.py
python3 client/play.py --profile roger
```

`play.py` also works on Linux and takes the same `--profile` and
`--server` options as `run.sh`; put jzIntv options after `--`.

### Gamepads and real controllers over USB

On a PS4 controller, **Triangle (△)** sends keypad **ENTER**. On other gamepads
use SDL button 3. The on-screen handset highlights **ENTER** when it registers.

Both `run.sh` and `play.py` load `client/controller/usb-controller.kbd`, so original
Intellivision controllers on a USB adapter such as the Ultimate PC Interface
work alongside the on-screen handset: the disc moves, the side buttons act
and the whole keypad works. Plug the adapter in (controller mode, port A for
player one) before starting the game. When jzIntv starts it prints a
`joy: Joystick JS0 "..."` line for each controller it found. If buttons land
on the wrong keypad keys, edit the button numbers in that file. An adapter that
reports the disc as a hat switch (POV) also moves the disc.

The desktop launcher also writes every USB controller input to
`client/controller-log.txt`, starting with each controller's name and its
number of axes, hats and buttons. If a control does nothing, play a moment,
press it, and send that file.

**Dual action (optional).** The game reads both controllers equally, so one
controller is enough. Players with two can steer with the disc on one and use
the other's keypad: a keypad press only pauses the disc of the controller it
was pressed on, so the hero keeps walking while the other controller picks
menus or attacks.

## What the ROM calls

The launchers connect to the public realm at `https://paralellia.73-114-44-177.sslip.io`. To select a different player or server, put launcher options
before any jzIntv arguments:

```sh
./client/run.sh
./client/run.sh --profile caleb
./client/run.sh --profile caleb --server http://192.168.1.20:8000 -f1
```

`INTV_SERVER_URL` sets the default for `--server`. Use the same server address
each time. Each origin gets a separate SD directory inside the profile so a
different server cannot receive an existing player's credential. Launch different profiles in separate terminals to play on one computer.

The ROM boots to the title screen, then asks the server (the "master
list") for its realms with `POST /v1/realms` and shows them. After you pick
one, it fetches that realm's address, loads or registers a per-realm
credential, lists your characters, and either shows character select or
the creation screen. Entering the world fetches the saved area from `POST /v1/map`.
Heroes stand on 8×8 background cards and move one card at a time (up,
down, left or right). Your hero starts sliding the moment you press the
disc: a hardware sprite carries it to the next card, then it is drawn back
into the background and the sprite is freed. Holding the disc keeps it
walking. The ROM reports your card with `POST /v1/play/{area}/{x}/{y}` in the
background. A late reply leaves your hero on the card you reached. On a slow
connection you can walk up to four more cards while a report is pending,
then walking resumes when the realm confirms it. Other
heroes stand as background cards too and slide over with a sprite when the
roster shows they moved, so all 15 can be on screen without flicker. While
idle, the ROM polls the room roughly twice per second. The status bar on the
top row shows your name and level. During a room change the old room stays up
(with a moth if loading is slow) until the new one slides in.

New heroes start in the Training Grounds. Walk into Vale at the center to
start **The Gate Trial**. Break a dummy, then return to Vale for the reward
and access to the north gate. Talk to Vale again for **Meet the Elder**.
The south drawbridge opens by day and closes at night. Walk north through
the gate to enter Finkeep Courtyard. Go around
the fountain and through the north doors to Village Exterior.
See the village [by day](../docs/screenshots/village-joins.png) and
[at night](../docs/screenshots/village-joins-night.png). The health and energy
bars sit one tile in from each corner so you can see where the walls meet.
Choose **Meet the Elder** at the Village Elder for 5 gold and 10 XP.

Take the east road in Village Exterior. Look for a copper roof and two
banners. At night the windows and the bell stay lit. Walk north up the
[steps under the bell](../docs/screenshots/copper-bell-door.png), then up the
center aisle of [The Copper Bell Inn](../docs/screenshots/copper-bell-inn.png)
to Innkeeper Branst. Use the disc and **ENTER** to choose a service.

- **Set as Home** saves this inn for your hero across chapters. Confirm
  **Yes** to replace a previous Home. On later visits, choose **Your Home**
  for Branst's welcome.
- Choose **Sell goods** at Branst or **Sell fish** at Fishmonger Tull, then
  pick an item. The highlighted line starts at **SELL 1**. Use the arrow keys
  or disc **Left/Right** to change the quantity. The payout updates below it.
  **Left** from 1 selects **SELL ALL**, and **Right** from the maximum
  returns to 1. Active quest deliveries stay in your bag.
  **ENTER** or a side button completes the sale immediately. **CLEAR** cancels.
  If only one item is available, the quantity stays at 1. On older realms
  marked **ONE/ALL**, the same line toggles between those two amounts.

Look for the flickering hearth on the north wall. Follow the floorboards
to the southeast corner and walk **Down** onto the white stairs to enter
the [Copper Bell Basement](../docs/screenshots/copper-bell-basement.png).
Walk **Up** into the yellow stairs on the north wall to return to the inn.
The south door still leads outside. The
[dashboard atlas](../docs/screenshots/copper-bell-atlas.png) shows a gold
line for the front door and another for the stairs.

The village's north gate leads to Forest Entrance, where the east trail
leads to Grobers Lake.
A single oversized Grobers Wolf guards the east bank, across the lake from Reed.
It has 12 HP and bites for 20 damage once per second. It moves one tile every
1.75 seconds. Aim at its feet to hit it.
Use the west gate to return to Forest Entrance.
Walking into any gate or door goes straight through; let go of the disc
once in the next room to keep walking. Going through plays a chime and keeps the room on screen
while the next one loads; if that takes more than about a second, the moth
flutters over it. The new room then slides
in from the gate's side (from the top when heading north), pushing the old one
out, and heroes and wolves appear once it is in place. The screen has one
ground color, so the outgoing room takes the new room's ground while it slides.
Fisherman Reed stands just north of the west trail. Push the disc toward him
and accept **Six Yellow Perch**. Perch already in your bag count, so with six
you can turn it in at once. Press **1** to check your tally, then speak to Reed
with six perch for 60 gold and 120 XP; he keeps the fish. Speak to him again to
accept another round. Each round pays the same reward. You can bring perch
from any water. When you finish your first round, Reed also offers
**Perch for the Village**. Bring three Yellow Perch to the Village Elder.
Fish already in your bag count. Advance the Elder's turn-in dialogue to give
him three perch for 30 gold and 50 XP.
To fish, first pay Reed to learn it (until then the shore shows **TRAIN TO
FISH**). Stand beside any water tile, hold the top side button and push the
disc toward the water, as you would attack; the shore shows **FIRE + DISC TO
FISH**. You can't fish while in combat. The red float, a sprite over the water card,
bobs for 240 frames
(about four seconds at 60 Hz). The HUD then shows **NO BITE** or the fish
you landed in its rarity color.
A skill gain also flashes **FISHING LEVEL UP!**. Press **5** to open
**Professions** and see your fishing level and last catch. Press **5** again
or a side button to close it. Each successful catch has a 20% chance to raise
fishing by one level. The bag (keypad **9**) shows each item as a 16x16 icon
in its rarity color.

All water ripples in the same blue. Four unmarked tiles at Grobers Lake give an 85% bite
chance instead of the usual 75%. At the end of the west trail, face north
for a bonus spot or east for ordinary water.
Reed's **Tackle shop** sells
five bait for 2 gold and a reusable Fine Pole for 25 gold. The pole works
while in your bag and adds five percentage points. Bait adds another ten
percentage points. Each cast uses one bait if available, even on a miss.
Both upgrades also shift the odds toward rarer species.

Larger bodies of water favor rarer fish. Without tackle, the chance that
a landed fish is rare or better is about 0.6% in the courtyard pool and
4.1% on either side of the Training Grounds bridge. When the bridge rises
at night, the two pools connect and the chance rises to 8.8%. Grobers Lake
offers the best odds at 13%.

| Rarity | Color | Grobers Lake fish | Chance per catch without upgrades |
| --- | --- | --- | --- |
| Poor | Gray | Mud Minnow, Reed Darter | 32%, 23% |
| Common | White | Yellow Perch, Lake Trout | 18%, 14% |
| Rare | Blue | Silver Pike | 9% |
| Epic | Purple | Moonfin Char | 3.5% |
| Legendary | Gold | Gilded Sturgeon | 0.5% |

Choose **Cook fish** at Reed. Use **Left/Right** to browse pages.
Fish in your bag come first. Select a fish to preview the meal, then
choose **Cook one** to trade one fish for the dish. Save any perch you
still need for the Elder. Press **9** and choose **Use One** on a meal
to heal and increase Will for five minutes. Will speeds health recovery
outside combat. Eating a weaker meal leaves the stronger bonus in place.

| Fish | Meal | Health restored | Bonus Will |
| --- | --- | ---: | ---: |
| Mud Minnow | Minnow Crisps | 6 | 2 |
| Reed Darter | Darter Skewer | 8 | 3 |
| Lake Fish | Fish Stew | 8 | 3 |
| Yellow Perch | Perch Chowder | 14 | 5 |
| Lake Trout | Smoked Trout | 18 | 6 |
| Silver Pike | Silver Pike Pie | 30 | 10 |
| Moonfin Char | Moonfin Bisque | 48 | 15 |
| Gilded Sturgeon | Gilded Feast | 75 | 25 |

Quest givers show a gold **!** above their heads when they have a quest for
your hero. A gray **?** means objectives remain. A gold **?** means you
can collect the reward there. A rising three-note chime plays when your hero
meets the last objective, even if the quest giver is in another room.
When a level or turn-in unlocks a new quest, the status
row briefly names its giver while you keep moving.

To speak to the Village Elder, push the
disc toward him from the next tile. If several quests are available, use
**Up/Down** to highlight one, **Left/Right** to change page and a side button
to open it. Choose **Back** to leave. Use Up or Down to highlight a reply
and the side button (Right Shift on a keyboard) to choose it. Accepting
The Wolf Problem saves it for your hero. Speak to him again for his reminder. Use the south gates to return. Press **1** on the keypad or keyboard while on the map to open the quest journal.
Use Up/Down to highlight a quest and the side button (Right Shift) to review
its objective, turn-in NPC, and reward. Use Left/Right when more pages are
available. To abandon it, select **Abandon Quest** twice. **Keep Quest**
cancels the confirmation. An abandoned quest can be accepted from its NPC again.
Press **7** on the keyboard or controller keypad from the map to see your
character screen. The realm draws its seven pages: summary (level, XP and a
description), attributes (green when food or gear raises them), combat stats,
talents, special moves and professions, gear, and inventory. On the Gear page,
16x16 icons for the eight slots line both edges. Rarity rises from gray to
white, green, blue, purple and gold. Empty slots have gray outlines.
Up and Down pick a slot, ENTER shows the item and can take it off, and
CLEAR goes back. In the inventory, ENTER on armor or a weapon shows it and can
equip it. On the Talents page, ENTER opens your class's talent tree: three
paths climbing five tiers from the bottom (warriors: damage, balance,
defense; mages: burst, focus, endure; priests: healing, balance, shadow). The
disc moves between boxes and the right side describes the one you're on;
ENTER spends a point. Each level-up gives one point, and a box opens once the
box below it has a rank. Gray boxes are locked, white ones can be learned,
green ones have ranks, and green arrows show how far up you've climbed. Character Select
shows each hero's level. A new hero starts at **0 / 400**. Earn XP by defeating
wolves and turning in quests. Use **Left** and **Right** to change pages, and
**ENTER**, a side button, **7** or **Right Shift** to return to the map.
Press **9** from the map to open your inventory. Use **Up/Down** to highlight a
stack and a **side button** or **Right Shift** to select it. Use **Left/Right**
to change pages. **Use One** consumes a potion, fish or meal to heal your hero.
**Discard One** asks you to choose **Keep Item** or confirm the discard.
Press **9** again to return to the map.

## Character slots

Each player has three slots, listed in the order the heroes were created.
On Character Select:

- **Disc Up/Down** or keypad **1**–**3** chooses a slot.
- **ENTER** (or a side button) plays the chosen hero, or opens the creation screen on a
  **+ NEW CHARACTER** slot. **CLEAR** backs out of creation when you already
  have a hero.
- **CLEAR** on a hero asks **DELETE NAME?**; **ENTER** deletes it with its
  quests and items, and **CLEAR** cancels.

After you pick a hero who has reached level 11 or more, **CHOOSE A CHAPTER**
lists the chapters you've reached, newest first. Disc Up/Down picks one,
**ENTER** plays it, and **CLEAR** plays the newest.

In the world, press **3** and choose **RETURN HOME** to travel to your inn.
Press **ENTER** on the [inn's name](../docs/screenshots/copper-bell-home.png)
to confirm or **CLEAR** to cancel. Travel is free while alive and out of
combat. Each successful teleport starts a **20-minute cooldown** for that
hero. Open **RETURN HOME** again to check the
[remaining time](../docs/screenshots/copper-bell-cooldown.png). It keeps
running while you are offline. You can still use the door and stairs.
Spirits still need to recover their bodies.
Choose **CHARACTER SELECT** to leave the world. Each hero returns to the
spot where you last played it, and a new hero starts in the training grounds.

Every route and reply is in
[docs/PROTOCOL.md](../docs/PROTOCOL.md).
The save directory lives under
`${XDG_DATA_HOME:-~/.local/share}/intellivision-mmorpg/profiles/<profile>/`.
Copying a profile to another machine transfers its identity. Keep profile
backups and optional adapter debug logs private.

For FujiNet Go or an existing `FUJINET_BOIP` backend, the adapter owns the
SD directory. The ROM uses creator `494d`, app `01`, key `02` for the
master-list origin (ASCII bytes, up to 64 bytes, no trailing slash or
newline) and key `16 + realm id` for each realm's credential. An absent
server key selects localhost. The first prototype's credential in key `01`
is no longer read, so an existing profile registers again on first launch.
Use separate SD storage for each profile and server on an external adapter.

## Add or update sprite artwork

For room terrain, `prepare_terrain` in the [cartridge source](source/fujinet-controller.bas)
checks neighboring tiles before it draws the NPCs and bridges. Gates and doors
connect both walls and paths. Only paths with one connection get a rounded end.
Wall patterns use GRAM 1–9 and 16. On the map, GRAM 41–46 hold the last wall
pattern, the side gate and four path ends. GRAM 47–49 hold three grass tufts.
On green ground, `grass_spots` marks up to eleven open tiles per room. The
tufts stay in place and disappear outside the light at night. Character Select
reuses GRAM 41–49 for vines and lettering.

To move a figure or reuse one of the cartridge's existing designs, edit its
world placement or `sprite` path, restart the realm, and re-enter the map
with the current ROM. The ROM fetches figure placements when it enters a room.
See [Place an NPC or monster](../world/README.md#place-an-npc-or-monster).

To redraw an existing figure, replace its PNG under
`world/assets/sprites/{npcs,monsters,classes}/` and rebuild the ROM. Draw one
8×8 mask with a single fully opaque color and a fully transparent background.
The build reads the alpha mask. The cartridge selects the on-screen color.

To add a **new NPC or monster silhouette**, wire it into the cartridge and realm together.

1. Save `<sprite_id>.png` in the appropriate sprite directory and set the YAML
   `sprite` to its world-relative path, such as `assets/sprites/npcs/village_elder.png`.
2. Add the asset to [the ROM builder](../tools/build_rom.py). In
   [the cartridge source](source/fujinet-controller.bas), include its generated
   bitmap, allocate a free GRAM card, and update the `DEFINE` count.
3. Give the path an unused figure code in [the realm's `_FIGURES` table](../server/world.py).
   Match that code in the cartridge's `figure_words` table and its accepted
   code range in `show_area`. Preserve existing codes. The packet supports
   codes 1–8 and reserves 0 for terrain. Update the [figure codes in the protocol guide](../docs/PROTOCOL.md#server-loaded-areas)
   when assigning a code.
4. Rebuild and commit the cartridge `.bin` and `.cfg` together. Restart the
   test realm, open the rebuilt ROM, and walk onto and off the figure's tile
   to check that it redraws. Players need the updated ROM to see new art.

Player class artwork lives in `world/assets/sprites/classes/`. The Warrior
uses `warrior.png`, the Priest uses `priest.png`, and the Mage uses `mage.png`.
Each has a matching `_step.png` for the middle of a walking step. The menus
preview the standing pose. In the world, both poses use the player's assigned
color. [See the three classes together in the Training Grounds](../docs/screenshots/hero-classes.png).
To make a new class selectable, the character creation menu and server character
catalog also need to support it.

## Rebuild the ROM

The splash screen shows the ROM release version. To change it, edit
`@@version` in [`show_splash`](source/fujinet-controller.bas) before
rebuilding. The assembler centers the label automatically. Every pull
request that changes the ROM raises the last number (v0.2.1, v0.2.2, ...),
so players can tell releases apart; the middle number marks a milestone
and the first a major release. Rebuilding without a change keeps it.

To rebuild after a client code or artwork change, run from the repo root with
IntyBASIC (1.5 or later), as1600 (from SDK1600 or jzIntv), and Python's Pillow
package installed. The builder converts the PNG masks in
`world/assets/sprites/` to native 8×8 GRAM cards before compiling.

```sh
python3 -m pip install -r tools/requirements.txt  # in your build virtual environment
python3 tools/build_rom.py --intybasic /path/to/IntyBASIC --as1600 /path/to/as1600
```

The ROM keeps its larger arrays in JLP cartridge RAM, so it needs a
JLP-capable cartridge or emulator. The script builds with `--jlp`, stops
IntyBASIC's startup from clearing JLP RAM over the FujiNet mailbox
($9C00-$9F3F), and adds `fujinet = 1` to the `.cfg` so the FujiNet cart
keeps the mailbox inside JLP's memory window. jzIntv turns JLP on from
the `.cfg`, so `run.sh` needs no extra flags.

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

## Fighting wolves

From Village Exterior, take the north gate to Forest Entrance. Attack with
a **side button**: the hero attacks the way it faces (push the disc toward a
wolf to turn and step up to it). Press once for each attack and allow half a
second between hits. Keypad **5** switches stance: a priest's Holy bolt heals
the first hero in line (10 health, or the priest if no one is there) and
harms nothing; a mage's Ice bolt does half damage and freezes the wolf it hits
for 2 seconds. Warriors swing at the adjacent tile. A swing through empty space
makes a short whoosh. Priests and mages shoot up to
four tiles in a straight line. Trees stop the shot. The bolt leaves the caster and travels across open ground,
including in town. You can walk through wolves. Wolves stop beside a hero to bite.

Health appears on the left beneath your name and energy on the far right of
the same row. Every 10 Will restores 3 health points per 10 seconds out of combat.
When you return, the realm also adds health for time spent offline, starting
when your ten-second room presence expires. Energy restores 5 points per
second while online, including during combat. Both cap at 100. Basic attacks are free.

Forest Wolves are level 3. A level-1 hero attracts them from five walkable
tiles away, a level-3 hero from three tiles, and a level-6 hero can pass
until they hit a wolf. An engaged wolf follows until it dies or its hero
leaves the room. A defeated hero leaves its body where it fell and rises as a
white spirit in the graveyard west of the village, with **SPIRIT** in the status
row. Wolves ignore spirits, which cannot fight or fish and walk through other
creatures. Walk back to the room where you fell and step onto your body (a white
figure lying on its side) to revive with half health. If you would rather not
run back (to buy potions for your party, or to go elsewhere), walk up to the
golden **Angel of Rest** above the spot where you rose and choose **Return to
life**, then confirm: you revive there with half health and your body is gone.
Spirits can talk only to her, and only spirits can see her: once you are
alive the room reloads without her, and the living walk through her spot. While you are a spirit the world
is gray: gray ground, everything else black or white. It returns to color when
you revive. Each defeated wolf
returns to its original spawn three minutes after its own defeat, once that tile is free.


After accepting *The Wolf Problem*, open the journal with keypad **1** to
see the current and required counts beside each active quest. Select a quest
to see each objective. A cast makes a rising tone as you fire, a confirmed hit
makes a short impact sound, and a dying wolf gives a falling howl that nearby
players in the room can hear. At **6/6**, speak to the Village Elder for **50 gold and
100 XP**. He remembers the turn-in on later visits.

## Android APK builds

The Android app opens the bundled cartridge using FujiNet Go Intv's touch controller. The build pins the emulator source and the upstream APK by SHA-256. It compiles the Android UI from source and takes the matching jzIntv and FujiNet native libraries and runtime data from that APK. The bundled Mini EXEC and Mini GROM firmware, cartridge and configuration come from this checkout.

On Linux with JDK 21, Android SDK platform 36 and build-tools 36.0.0, run `client/android/build.sh` from the repository root. The unsigned output is `client/android/build/Paralellia-unsigned.apk`. The app version identifies the game commit. Published Android version codes start at 1,000,000 plus the first-parent commit count on main. This lets an official APK update a signed local test build, including after a squash merge.

Pull requests build the unsigned APK. Every push to main builds it again, signs it, and publishes it to GitHub Releases. The shared download points to the highest successfully released version. For release signing, the repository's Actions secrets are `PARALELLIA_ANDROID_KEYSTORE` (base64 of the persistent PKCS12 keystore, alias `paralellia`) and `PARALELLIA_ANDROID_PASSWORD` (the keystore password). Keep a private backup of both for future updates.
