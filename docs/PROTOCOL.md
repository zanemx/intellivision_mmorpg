# Client–server protocol

This is the contract between the Intellivision ROM (`client/`) and the
FastAPI server (`server/`). **Any change to a route or reply format must
update this file in the same pull request.**

Every game request is an HTTP `POST` made by FujiNet. Replies are short
plain ASCII with fixed-width fields, because the ROM parses them byte by
byte from the FujiNet mailbox (at most 129 bytes per reply). Numbers are
zero-padded decimal.

## Authentication

- `POST /v1/players` (body: any single byte) creates an account and returns a
  32-character lowercase hex token. The server stores only its SHA-256 hash.
- Protected routes take the raw 32-byte token as the request body. A
  missing or unknown token gets HTTP 401.
- The ROM keeps one token **per realm** in FujiNet AppKey
  creator `494d`, app `01`, key `16 + realm id`, so a token is only ever
  sent to the realm that issued it.
- AppKey key `02` holds the master-list address (written by
  `client/run.sh`); absent means `http://127.0.0.1:8000`.

Public routes (`/v1/players`, `/v1/realms…`) still need a non-empty body,
because the FujiNet PC HTTP client refuses an empty POST.

## Flow

1. ROM boots, waits for the FujiNet link, shows the title.
2. `POST /v1/realms` on the master list → server list screen.
3. `POST /v1/realms/{id}` → address of the chosen realm.
4. Load this realm's token, or `POST /v1/players` and save it.
5. `POST /v1/characters` → character select (three slots), or the creation
   screen, which sends `POST /v1/characters/{g}/{r}/{c}/{s}/{name}`. Choosing
   a hero sends `POST /v1/characters/{name}/enter`.
6. Fetch the saved area with `POST /v1/map`. Poll `POST /v1/play/{area}`
   while idle and append `/{x}/{y}` to report the hero's card after it moves.
7. At a gate, fetch the destination, validate the layout and confirm the crossing.

## Server list (master list)

### `POST /v1/realms` (public)

`<count>` (one digit, 1–8) followed by one 16-byte record per realm:

| Bytes | Field |
| --- | --- |
| 2 | realm id, 01–99 |
| 2 | players online, `00`–`99`, or `--` when unknown |
| 12 | name, space padded |

Example: `10102FINKEEP     `

Realms come from `server/realms.json` (see `server/realms.example.json`).
Without that file the server lists only itself, named by `INTV_REALM_NAME`
(default `FINKEEP`). Only a realm with origin `"self"` reports a player
count; remote realms show `--` until game servers report to the master list.

### `POST /v1/realms/{id}` (public)

The realm's origin, e.g. `http://203.0.113.5:8000`, or `=` meaning "the
server you are already talking to". Unknown id: HTTP 404.

## Characters

Codes used everywhere:

| Field | 0 | 1 | 2 |
| --- | --- | --- | --- |
| gender | Male | Female | |
| race | Human | Dwarf | Elf |
| class | Warrior (tank) | Priest (healer) | Mage (DPS) |
| specialization | Tough (+2 strength) | Quick (+2 agility) | Wise (+2 intelligence) |

Class 0 was called Paladin before the Warrior rename. The code and every
reply layout are unchanged; the sheet's class word now reads `Warrior`
(same seven letters). Older cartridges still label it PALADIN on the
creation screen until players update the ROM.

New names are 1–6 characters (heroes created earlier keep up to 8, and enter
and delete still take them), `A`–`Z` and `0`–`9`, starting with a letter, and
unique on the realm. Each player may have `MAX_CHARACTERS` characters
(currently 3); the reply format allows up to 9. Records are listed in
creation order, so a hero keeps its slot.

One of a player's heroes is **active**. Every route that acts on "your hero"
(room, play, map, gate, cross, talk, journal, sheet, inventory, items,
professions and the combat exchange) uses the active hero, so those routes
are unchanged. A player's first hero becomes active when it is created.
Cartridges without slots never send `/enter` and keep playing that hero.

### `POST /v1/characters` (token)

`<count>` (one digit) followed by one 18-byte record per character:

| Bytes | Field |
| --- | --- |
| 4 | character id (mod 10000) |
| 1 | gender |
| 1 | race |
| 1 | class |
| 1 | specialization |
| 2 | level |
| 8 | name, space padded |

Example: `10001000001CALEB   `

### `POST /v1/characters/{gender}/{race}/{class}/{specialization}/{name}` (token)

Creates a character and replies with the same list format. A retried
request that matches the caller's existing character returns the list
again rather than an error. Otherwise errors are five-letter words:

| Reply | Meaning |
| --- | --- |
| `TAKEN` | Another player has that name |
| `LIMIT` | This player already has the maximum number of characters |
| `BADNM` | The name breaks the rules above |

Out-of-range codes get HTTP 422.

### `POST /v1/characters/{name}/enter` (token)

Makes the named hero, which must belong to the caller, the active hero and
replies `OK`. The previously active hero leaves the room at once, keeps its
area and position for its next visit, and starts its offline recovery as if
its presence had expired. A hero that has never played starts at the spawn
point of the training grounds. Entering the hero that is already active
changes nothing, so a retry is harmless. The hero plays its latest chapter
(below) until screen 9 picks another.

#### Chapters

Every ten levels opens a chapter of the world: levels 1-10 are chapter 1,
11-20 chapter 2, and so on. Reaching level 11 moves a hero playing chapter 1
into chapter 2 (and likewise for later chapters). Each chapter keeps its own
worn gear, bag and talents; opening a chapter copies those from the chapter
before it. A hero only sees, chats with, invites and fights alongside heroes
in the same chapter, and each chapter has its own wolves and training dummies.
In an earlier chapter the hero plays at that chapter's top level (10, 20, ...)
in the sheet, the HUD, combat and talent points, and earns no XP; the sheet's
progress reads `MAX LEVEL`. Quests and positions are shared by all chapters
for now. Character Select still shows each hero's real level.

| Reply | Meaning |
| --- | --- |
| `OK` | The hero is active; continue with `POST /v1/map` |
| `GONE` | The caller has no hero with that name |
| `BADNM` | The name breaks the rules above |

### `POST /v1/characters/{name}/delete` (token)

Deletes the named hero with its quests and inventory, then replies with the
caller's character list in the format above. The name in the URL is the
confirmation. A name the caller doesn't own deletes nothing and returns the
list, so a retried delete is harmless. If the deleted hero was active, the
earliest remaining hero becomes active; with none left, the room routes reply
`NOCHR`. `BADNM` as above.

### `POST /v1/clock` (token)

The realm's day/night phase: `D` (day) or `N` (night) followed by four digits,
the whole seconds until the phase changes (`D0423`). Every realm shares one
20-minute cycle counted from the Unix epoch: 15 minutes of day, then 5 of
night. `INTV_DAY_SECONDS` and `INTV_NIGHT_SECONDS` override the lengths, for
example to test night quickly. Cartridges poll it every few seconds while in
the world; older cartridges never ask and always show day.

### `POST /v1/corpse` (token)

Where the caller's body lies while it is a spirit: area (2 digits), then x and
y in pixels (3 digits each), for example `04040016`; otherwise `NONE`. The
ROM asks after entering a room as a spirit and draws the body there.

### `GET /v1/armory` (public, JSON)

Lists up to ten saved characters in name order, including offline heroes.
`search` matches a case-insensitive name prefix. Each entry in `characters`
contains `name`, `hero_class`, and `level`. Pass `next_after` as `after` with
the same search to read the next page. A null cursor marks the last page.

### `GET /v1/armory/{name}` (public, JSON)

The full character sheet for web pages, like Quicksilver's character
viewer. It includes level, lifetime `experience`, XP earned in this level
(`level_experience`), the full requirement for this level (`experience_needed`),
health, armor, strength, agility, intelligence, will,
stamina, damage rate, luck, hit rate, critical strike, dodge, resist magic
and skill chance. The starting values are placeholders until the stat
formulas are designed. The sheet also includes the last assigned `color_slot`
(null before the first assignment) and an `inventory` array with the display
name, quantity, and optional rarity of each carried stack. Name lookup is
case-insensitive. An unknown character returns HTTP 404.

### `POST /v1/beta-key` (public)

Send the eight ASCII digits of the beta key as the request body. The reply is
a 32-character player token, shared across the tester's browsers until an
administrator revokes or regenerates the key. The web player saves this token
as its realm credential. Invalid format returns 422, unknown or retired keys
return 404, and 20 failed attempts in a minute trigger 429 on the realm worker.
Previously published players can still use `POST /v1/pin/{key}`. Use the body
form for new clients so credentials stay out of URL logs.

The realm answers cross-site requests from the sites in `INTV_WEB_ORIGINS`
(space separated; default leliaonline.com and www.leliaonline.com, http and
https), so the web player can run on the project site. Requests carry no
Content-Type, so browsers send them without a preflight.

### `POST /v1/screen/{screen}/{page}/{selection}` (authenticated)

The realm composes some cartridge screens so they can grow without ROM space.
`screen` is 0-22, `page` 0-9 and `selection` 0-31, in decimal (cartridges
before v0.2.66 spell 10-15 as `1` and the character 48 + n − 10, the same
digits). A player without a character receives `NOCHR`.

| Screen | Page | Reply |
| --- | --- | --- |
| 0 | 0-7 | Character screen (keypad **7**): SUMMARY, ATTRIBUTES, COMBAT, TALENTS, MOVES, GEAR, INVENTORY, TOOLS; `selection` is the highlighted gear slot, bag item or move. Page 4, MOVES, lists the special moves the hero knows with the key each is on (`4`, `2`, `6` or `-`) and opens screen 19 |
| 1 | 0-1 | Icon art for gear slots 0-3 or 4-7: 128 raw bytes, four 16x16 icons of four GRAM cards (top left, top right, bottom left, bottom right), eight row bytes each |
| 1 | 4-5 | Bag art: the icons of bag slots 0-3 / 4-7 on the bag page holding `selection` (selection ÷ 8), blank for empty slots (128 bytes each) |
| 1 | 2-3 | Talent art: page 2 is the fifteen boxed 8x8 talent icons and the ladder arrow (GRAM 26-41), page 3 is blank (128 bytes each) |
| 2 | slot 0-7 | The item worn in that slot (head, chest, legs, feet, hands, neck, weapon 1, weapon 2) |
| 3 | slot 0-7 | Removes that item to the bag, then confirms |
| 4 | bag 0-15 | The bag item at that position (bag order is by item ID; money is not a slot) with its choices as the last rows: USE (food and potions, screen 11), EQUIP (gear, screen 5), DESTROY (screen 12). `selection` picks the choice, and the header's target is the selected choice's screen |
| 5 | bag 0-15 | Equips that bag item (a weapon goes to the first free weapon slot; anything in the way returns to the bag), then confirms |
| 6 | 0-1 | Party screen, two tabs (`W2`): page 0 YOUR PARTY lists the members in their party colors with pings, then REMOVE NAME for each other member (leader only, the lowest position) and LEAVE PARTY, opening screen 14; page 1 INVITE lists the other heroes in the room who aren't in the caller's party (present within 10 s, by name, up to 8) with pings, opening screen 7. Both end with `YOU nMS SRV nMS` (see `m` above) |
| 9 | 0-1 | Chapter choice after entering a hero: the chapters reached, newest first, with the level the hero plays at in each; `page` 1 plays the selected chapter and replies `OK`. The target `*` marks a pick list: ENTER sends page 1 and the cartridge goes into the world, CLEAR keeps the latest chapter, and with one chapter the cartridge skips the screen |
| 8 | 0-1 | Talent tree: the class's three paths as a five-tier ladder (tier 1 at the bottom) on the left, the selected box's name, path, rank, per-rank bonus and status on the right; `page` 1 first spends a point on the selected box. Boxes are numbered (tier − 1) × 3 + path |
| 10 | 0 | Bag (keypad **9**): eight 16x16 icons in two rows of four with their counts, the selected item's name and use below, the hero's coin in the title (`40S 50C`). A top-down grid (`Wd`) of 8 slots, or 16 (two bag pages) when there are more than eight kinds of item; ENTER opens screen 4 for the selected slot. The art version `0`-`@` loads screen 1 pages 4-5 |
| 11 | bag 0-15 | Uses one of that bag item, then shows the result |
| 12 | bag 0-15 | Asks before destroying the whole stack (ENTER opens screen 13, CLEAR returns to the bag) |
| 13 | bag 0-15 | Destroys the whole stack, then confirms |
| 1 | 6-7 | Map art: page 6 is the map's ten cards (GRAM 26-35: block, road across, road down, wide road across, wide road down, the hero, the cursor's left, middle and right, the cursor's middle with the hero) and an eleventh, GRAM 36, the unvisited checker; page 7 is blank (128 bytes each) |
| 15 | 0 | Map (keypad **8**), FINKEEP LANDS: the lands' rooms as 3-card blocks (a room the active hero hasn't been to is a gray checker named `???`, and a road shows only once one of its ends has been visited) in a 5 x 5 top-down grid (`We`, 25 cells), colored by kind, with yellow roads (wide for an open edge) between rooms a gate or edge joins; the hero's room carries the hero, the selected cell a yellow frame, row 11 its room's name. ENTER opens screen 16. Art version `[` loads screen 1 pages 6-7 |
| 16 | 0 | Map, FINKEEP CASTLE (unvisited rooms as on screen 15): the ground floor (columns 0-2), upper floor (3-5, rows 0-1) and cellars (3-5, rows 2-3; every Haunted Cellar room is one block) as 2-card blocks in a 6 x 4 top-down grid (`Wf`, 24 cells). ENTER opens screen 17 |
| 17 | 0 | Map, LELIA: the land as blocks, Finkeep in green with the hero, `?` for lands not yet reached. ENTER opens screen 18 |
| 18 | 0 | Map, THIS ROOM: the caller's room, its exits by side (`N`, `S`, `W`, `E`, `DOOR`) with the rooms they lead to, the NPCs in it, and up to two party members' rooms. ENTER opens screen 15 |
| 19 | move 0-15 | A move from the MOVES page: its name, rank, energy, cooldown and description, then PUT ON KEY 4, PUT ON KEY 2 and PUT ON KEY 6; the selected choice opens screen 20, 21 or 22 |
| 20-22 | move 0-15 | Puts that move on key 4, 2 or 6 (whatever was there comes off), then shows `NOW ON KEY n` |
| 7 | choice | Invites that hero (`page` is the INVITE tab's line index), then confirms |
| 14 | choice | Removes that member (`page` is the REMOVE line's index; leader only) or, for the line after them, leaves the party, then confirms |

Every reply except screen 1 is at most 255 ASCII bytes: `W`, the page count
digit, the selectable item count, the screen ENTER opens (`-` for none), the
icon art version (`-` for none; the cartridge loads screen 1 when it changes),
then up to twelve rows joined by `|`. Inside a row, `~` and a hex digit set
the color until changed again (text takes 0-7, icons all 16); `^` and a
character draw one card: `0`-`2` the warrior, priest and mage figures, `3`-`9`
the rarity gem for codes 0-6, and `A` onward GRAM cards 26 onward (the loaded
icons); `{` and a character jump to column (character − 48); `` ` ``, a count
character (48 + n) and one card (`^` and its character) or letter draw it n
times (cartridges v0.2.66 on). A row shows at most twenty cards.

A map screen (15-16) asked for with selection 31 starts on the caller's room:
its first row begins with `@` and the selected cell's character (48 + n),
which the cartridge takes as its selection.

A page count of `A` or later marks a grid of (letter − 64) columns instead of
pages: the disc moves the selection (Up adds one row of columns, since grids
count from the bottom row), and ENTER fetches page 1 of the same screen once,
then returns to page 0. A lower-case page count (`a` onward, (letter − 96)
columns) marks a top-down grid: Down adds a row. In a grid whose header names
a target screen, ENTER opens that screen with the selection as its page
instead. The talent tree is a grid (`WC?-` plus its art
version `w`, `p` or `m`, which loads screen 1 pages 2-3). Character page 3
summarizes the points spent per path and opens screen 8. Heroes earn one
talent point per level-up; talent bonuses add to the ATTRIBUTES and COMBAT
pages, and talent-only stats (magic, healing, casting, energy cost and regen,
threat) are listed on the COMBAT page but are not yet used by combat.

On screen 0, Left and Right change pages and Up and Down move the selection.
ENTER opens the screen named in the header with the selection as its page
(other screens keep their page); the bag (screen 10) opens the same way from
keypad 9. CLEAR returns to the character screen where
it left off, or closes it; a side button or 7 closes it. Room polling
continues while the screen is open.

### `POST /v1/sheet/{page}` (authenticated, ASCII)

The ROM reads the sheet for the level and XP row on Character Select and after
level-ups. Each page reads the same
saved stats used by the armory. A player without a character receives `NOCHR`.
The 108-byte reply starts with `S`, the page digit, the two-digit level,
and a 20-byte space-padded race, class, and specialization line. Seven
12-byte, right-aligned decimal values follow in display order.

| Page | Values |
| --- | --- |
| 0, Attributes | Health, strength, agility, intelligence, will, stamina, luck |
| 1, Combat | Armor, damage rate, hit rate, critical strike, dodge, resist magic, skill chance |

The last five combat values include a percent sign inside their field. Left
and Right change pages. A side button returns to the map. Room polling
continues while the sheet is open.

Cartridges can request `?xp=1` on either page. The first 108 bytes keep their
original layout. A 20-character, space-padded row follows, for 128 bytes in all.
The row reads `XP 75 / 900` for a level 2 hero with 475 lifetime XP, or
`MAX LEVEL` at level 60. The ROM also reads this row on Character Select.
Earlier realms return the original sheet.

### Experience and leveling

New heroes begin at level 1 with 0 / 400 XP. The realm derives level from
lifetime XP using the original WoW Classic thresholds through level 60.
An exact threshold starts the next level at zero. Excess XP carries forward
across as many levels as the reward covers. Existing quest XP counts on upgrade.
Previously granted levels above 60 remain capped at their saved level.

The hero who lands the killing blow earns monster XP in the same transaction
as the defeat. An equal-level monster awards 45 plus five times its level.
Each level above the hero adds 5%, up to 20%. Each level below subtracts
20%, down to zero. A level 1 hero earns 66 XP for a level 3 Forest Wolf.
Quest turn-ins grant their authored XP once. Retrying an attack or turn-in
preserves the original reward.

## Server-loaded areas

These POST routes take the player token as the body. Content and links are
loaded at realm startup from YAML definitions in `world/maps/` with an assigned `area_id`. Map packets are 112 ASCII
bytes. The first two are a decimal area ID (01–99). Each remaining byte encodes
two tiles in row-major order, left tile first. Subtract 33, then divide by 9 for
the first tile index and take the remainder for the second. Valid bytes are
33–113. Tile indices 0 through 8 correspond to `.:#T~FdgX`. The server sends
`S` spawn markers as path tiles.

Drawbridge tiles (`B`) use path terrain in daylight. At night the southern
hinge becomes a wall and the rest becomes water. Map loads, gate previews,
movement and the dashboard use the realm clock. A hero on the span at
nightfall returns to the north bank on the next sync. Ordered clients receive
`RELOAD` to pick up the safe position. Cartridges also refresh the area when
the bridge state disagrees with the clock.

| Route | Reply and behavior |
| --- | --- |
| `/v1/map` | Saved area's map packet. A new character starts in area 01. |
| `/v1/figures/{area}` | Static figures for this numbered area. Uses the same 112-byte layout as a terrain map. Unknown area IDs return HTTP 404. Spirit healers (the Graveyard's Angel of Rest) appear only for a hero who is a spirit; for the living, this and `/v1/objects` leave her out and her tile is walkable. |
| `/v1/play/{area}` or `/v1/play/{area}/{x}/{y}` | Same movement and eight-byte roster records as below, limited to heroes in the caller's area. A stale area ID returns `RELOAD`. |
| `/v1/gate/{source}/{x}/{y}` | Map packet for the linked area if one legal step would touch its gate. The server keeps the saved position until confirmation. An invalid exit returns `BLOCKED`. |
| `/v1/cross/{source}/{x}/{y}/{destination}` | Rechecks the step and link, saves destination and arrival coordinates together, then replies `OK`. Retrying at the arrival position also returns `OK`. Invalid crossings return `BLOCKED`. |
| `/v1/home/{source}?h={hero}` | Preview Return Home. Send the chosen destination selector in `q` to confirm. |

**Open edges.** Both gate routes take `e=N`, `S`, `E` or `W` (before `h=`): the
hero leaves by that open edge from its own card `(x, y)`, which must be a
walkable card of that edge. The arrival is the same spot along the
neighbour's opposite edge (row 0 and 10, column 0 and 19 swap). A closed edge
returns `BLOCKED`, which the ROM ignores without a message. Maps declare
`edges` (see the world authoring guide); Forest Entrance's west edge and
Briarwood's east edge are open, rows 3-5.

The door at card (14, 3) in Village Exterior (03) leads to The Copper Bell
Inn (12). The south door at (9, 10) leads back outside. The stairs at (17, 9)
lead to (14, 1) in Copper Bell Basement (13). Its north stairs at (14, 0)
return to (17, 8) in the inn. All use the usual gate and crossing routes.
If another online hero in the same chapter occupies an arrival, the realm
picks the nearest free floor card. Retrying a
crossing after arrival leaves the actual position intact.

The training grounds' two north gate tiles require the active hero's saved
turn-in of The Gate Trial. Both preview and confirmation check it, including
on retries. Heroes saved in the courtyard can always return to the grounds.

On area entry the new ROM requests the figure layer once. Each cell selects
the terrain (0), Village Elder (1), Forest Wolf (2), or Warrior (3). A standing
player draws over a figure. Earlier cartridges use terrain for local movement and gate detection.
Rooms on servers that lack the figure route remain playable. The ROM also uses
terrain for unrecognized figure codes or a missing, malformed, or wrong-area
figure packet. Older cartridges continue fetching the original terrain packets.

### Signposts

`POST /v1/signs/{area}` (token) lists the room's signposts: `N`, the count
(0-4), then for each a 3-digit cell (`row * 20 + column`) and its text,
upper-cased and space-padded to 20 characters. The ROM reads it with each
room, draws a signpost on those cells, and reads it again when the hero steps
onto one to show its text (the name of the room the road leads to) in the
message stack. An unknown area gets 404; older ROMs never ask.

### Return Home

Keypad **3** opens the game menu. **RETURN HOME** posts the usual credential
to `/v1/home/{source}?menu=1&h={hero}`. The realm returns a `C` menu with the
saved inn's name and one selector. Cancel locally or send
`/v1/home/{source}?q={selector}&h={hero}` to travel. The realm rechecks the
active hero, Home, chapter, source area, position, attack serial and current
service selection before moving the hero to the inn's `home` spawn or the
nearest free card. Travel costs no coin.

A successful teleport sets the hero's `home_ready_at` to the server time
plus 10 minutes in the same transaction as the move. Both preview and
confirmation check this deadline. While it is active, an `A` dialogue shows
the time remaining in minutes and seconds, rounded up to the next second.
The timer runs while offline and survives changing chapters or inns.
Previews, cancellations, failed attempts and walking through doors or
stairs leave the deadline unchanged.

Success returns `RELOAD`. A stale source, including a retry after travel,
also returns `RELOAD` so the client can fetch the saved position. A different
active hero returns `RESELECT`. An `A` dialogue explains a missing Home,
an expired choice, a full inn, being home already, being a spirit or being
targeted by a wolf. Travel leaves login and graveyard rules unchanged.

### NPCs and dialogue

#### Per-character quest discovery

`POST /v1/discovery/{area}/{ack}?h={hero}` takes the usual player credential.
The cartridge requests the current area's markers on entry, after closing
dialogue or the journal, and periodically during play. The reply uses the
active hero's journal and the same quest selection as talking to the NPC.
Reading markers has no effect on the NPC conversation or quest rewards.
A stale hero returns `RESELECT`, a different saved area returns `RELOAD`.

| Offset | Bytes | Contents |
|---|---:|---|
| 0 | 3 | `Q` and the two-digit area ID |
| 3 | 10 | Decimal notice ID, all zeros when there is no notice |
| 13 | 20 | Space-padded HUD message, blank when there is no notice |
| 33 | 74 | Marker states for 220 NPC positions in row-major order |

Subtract 33 from each marker byte, then read three two-bit states, least
significant first. The two spare positions in the final byte are zero.
State 0 clears the marker, 1 is an available offer (gold `!`), 2 is an
unfinished objective (gray `?`), and 3 is a ready turn-in (gold `?`).
The ROM draws the glyph one map card above the NPC. Heroes crossing that
card draw in front. The same two-bit fields on scenery tiles carry the display
state. On a linked double gate or quest gate, state 1 shows the open leaves.
On a training dummy (`X`), state 1 shows the broken base for everyone in the
room. Water tiles stay at state 0 regardless of their bite bonus.
State 0 selects the authored terrain. The ROM redraws these tiles after
discovery, including after an attack in a room with dummies. Gate tiles still
use preview and confirmation for crossing. Older ROMs read only NPC positions.

Send zero for the first acknowledgement. After displaying a notice, send its
ID in the next discovery request. Unacknowledged notices survive disconnects.
A repeated acknowledgement is safe and applies only to the named active hero.
Crossing a quest's minimum level or turning in its last outstanding prerequisite
queues one notice per hero and quest when all requirements are met. Existing
heroes start at their level at migration. The 107-byte reply fits the current
FujiNet read buffer. Earlier cartridges continue using the original world routes.

The same notice field carries the latest successful kill's loot summary.
Quest unlocks take priority. Loot and quest IDs share one sequence, so an
old acknowledgement cannot dismiss a newer drop. A later successful roll
replaces an unread loot summary. All items are already in the killer's bag.
Coin comes first, as `+2S50C` (gold `G`, silver `S`, copper `C`; 100 copper
make a silver and 100 silver a gold). A final `+N` counts other dropped stacks.

The new player lessons use the same field: `LESSON: n OF m DONE` or
`DONE! TALK TO <NAME>` after a `practice` step, and `TALK TO VALE: SEE !` for a
newly created hero.

With `&audio=1`, discovery appends one byte at offset 107. Subtract 33 to get
the hero's quest-ready serial (0–63). It advances once when discovery finds
one or more newly ready quest acceptances anywhere in the hero's journal.
Turning in or abandoning a quest leaves the serial alone. A delivery that
loses its required items can become ready again. Repeat runs have their own
acceptance IDs. The cartridge takes the first valid serial after hero selection
as its baseline and plays a chime on changes. Older realms return the usual
107-byte marker packet.

#### Talking to an NPC

The current ROM requests `POST /v1/objects/{area}` on area entry. It uses the
112-byte figure packet layout. Codes 0–3 select the same artwork as the figure
layer. Codes 4–7 mark a solid NPC and select artwork 0–3 respectively.
Code 8 over water marks a fishing spot. Over path or wall it selects the
lowered or raised drawbridge artwork respectively. The terrain determines
collision, including for older cartridges that ignore the bridge artwork.
Placement determines collision even when the NPC uses the terrain artwork.
The ROM tries the existing figure layer for older realms. Once a realm has
supplied an objects packet, the ROM retries a failed load before entering the room. The realm enforces solid NPC positions on every movement route.

| Authenticated POST | Reply |
| --- | --- |
| `/v1/talk/{area}/{col}/{row}/{page}` | Dialogue for the NPC on that map card. Pages start at zero. |
| `/v1/accept/{area}/{col}/{row}` | Accept a quest or confirm a service for the caller’s character. A retry returns the same state. |

Both routes require the hero’s saved position to be one cardinal step from
the NPC in the same area. Coordinates are **card indices** (0–19, 0–10).
Invalid targets or pages reply `BLOCKED`. A dialogue page is 121 ASCII bytes.
The first byte is `M` for more text, `O` for the final offer page, or `A` for
the final active page. Six space-padded 20-byte fields follow in order:
NPC name, three dialogue rows, accept label, decline label. Only an offer
uses the last two fields. The ROM polls the room while reading. Declining
or closing the screen requires no quest write.

Talking on page zero selects a conversation for the active character. The realm
prioritizes a ready turn-in, then an outstanding conversation objective at that
NPC, then the highest-level eligible offer or unfinished
quest. Unfinished quests break level ties, followed by the NPC's dialogue order.
A completed conversation or a choice-free `A` greeting fills an otherwise empty
list. An NPC with no dialogue and no services answers every page-zero talk,
with or without `menu=1`, with its authored greeting as one `A` page; other
pages and `accept` are `BLOCKED`. A new offer requires the minimum level and every prerequisite turn-in
on the active hero's journal. Accepted quests keep their progress if the
authored requirements change.

For an NPC with multiple conversations, the realm remembers the selected quest
per character and NPC. Further pages and acceptance use that selection across
requests and restarts. Switching characters closes that hero's conversations.
Acceptance checks the current level and saved completions in the transaction
that creates the journal entry. A missing selection, abandoned acceptance, or
newly ineligible offer returns `BLOCKED`. Starting another conversation on page
zero replaces the selection for that character and NPC, including when two
clients share a character. Single-conversation NPCs also support direct acceptance.

Cartridges can open `talk` with `?menu=1` to browse eligible conversations.
With zero or one conversation and no services, page zero returns the usual
dialogue. Otherwise the server returns a 121-byte `C` packet. The path's page number
selects up to three choices. Browsing a menu leaves conversation progress and
selection untouched.

| Byte offset | Length | Contents |
| ---: | ---: | --- |
| 0 | 1 | `C` |
| 1 | 20 | NPC name or menu title |
| 21 | 60 | Three padded labels, each 20 characters. `!` marks an offer and `?` marks a journal entry. Services have no marker. |
| 81 | 36 | Three opaque 12-character uppercase hexadecimal selectors. Empty slots are spaces. |
| 117 | 1 | `1` for another page, otherwise `0` |
| 118 | 3 | Spaces |

Send the selected key as `?q=<key>` on talk page zero, subsequent dialogue
pages, and acceptance. The realm checks eligibility when opening the selected
quest and checks the pinned selection on continuation and acceptance. An
invalidated selection returns `BLOCKED`. Older cartridges can continue to
open the default conversation. A cartridge receiving ordinary dialogue from
an older realm displays it directly.

Casting needs fishing training (Reed's **Learn fishing 10c**: an `O` offer, then
`accept` pays 10 copper and saves it; an `A` reply once trained or without the
fee). Quests with `requirements.trained: [fishing]` are offered only afterwards.
Casting also needs a Used Fishing Rod or the Fine
Pole in the bag. Without them a cast returns result 0 and the loot notice field
says `TRAIN TO FISH` or `NEED A FISHING ROD`. Fishmonger Tull across the lake
adds **Sell fish** (the innkeeper's sale flow, limited to items a lake's fishing
table awards) and **Browse wares** (the vendor flow) to his menu.

Reed's **Tackle shop** and **Cook fish** selectors open another `C` menu.
Keep the service key while paging, then send the selected item's key to
`talk` on page zero. An `O` preview allows confirmation through `accept`
with that item key. An `A` page reports the result or an unavailable choice.
Each new service page invalidates older orders. The realm checks the hero,
NPC, price or ingredient stack revision, and available funds or ingredients.
It saves the exchange and receipt together. Retrying the last confirmation
returns the receipt without charging or cooking twice.

Innkeeper Branst at (9, 5) in area 12 uses the same `talk` and `accept`
packets. A living hero can choose **Set as Home** and confirm the `O`
offer. The realm stores a single map ID per hero across chapters. Confirming
another inn replaces the previous one. **Your Home** returns an `A` greeting
if this inn is already Home. After Home and Sell goods, Branst offers
**Cellar Rats** with a standard quest selector. The journal counts five
`cellar_rat` defeats in `copper_bell_basement`. Returning to Branst pays
50 copper and 20 XP once.

**Sell goods** and **Sell fish** open a paged `C` list of available stacks.
On keyed `talk` requests, `&qty=0` advertises support for choosing a quantity.
It changes only the response to selecting a stack with multiple sellable
units. The 121-byte `Q` packet contains the item name at bytes 1–20, the
unit price label at 21–40, the zero-padded decimal maximum at 41–59
(19 digits), and spaces at 60–120. The maximum excludes active quest
deliveries. The cartridge adjusts the amount locally from 1 to that maximum.

To review, send the original stack key and `&qty=N` to `talk` page zero.
Use the same key and positive quantity on `accept`. A single sellable unit
goes straight to an `O` offer and needs only the key on `accept`. Without
`qty`, multi-unit stacks keep the original one/all `C` menu and its selectors.
The `O` offer shows quantity, payout and remaining units. The realm checks
the service revision, item handle, eligible quantity, selected amount and
unit price again. Active quest deliveries stay in the bag.
It removes the sold units, credits the coin and records the `A` receipt in one
transaction. Retrying that confirmation returns the receipt. Opening a
new service, crossing a gate or switching heroes invalidates old selections.

Money is copper, silver and gold (100 copper = 1 silver, 100 silver = 1 gold),
kept as one copper total per hero and written like `1s 50c`. Every wolf kill
drops some copper; quest rewards, prices and sale offers use the same form.

A vendor with wares (Herbalist Wren in the Village Market sells Health and
Energy Potions for 1 silver each) adds **Browse wares** to its menu. That
opens a paged `C` list titled with the hero's coin, one entry per item and
price. Selecting an item returns an `O` offer (what it restores, its price and
the hero's coin) or an `A` reply when the hero can't afford it. `accept` with
the offer's selector pays and puts one in the bag, recording the `A` receipt
in the same transaction; retrying returns the receipt without charging again.
Spirits get `BLOCKED`.

The final active page at a `speak_to` target credits the selected quest once.
If this is the only objective and its target is also the recipient, the
NPC shows the turn-in dialogue and awards the reward on its final page.
New item grants advance matching `collect` objectives up to their target
quantity. With `include_owned: true`, acceptance also credits items already
in the hero's bag up to the target. Turn-in leaves those items in the bag.
A successful fishing cast also advances each active `catch` objective
for the landed species by one. Replaying a cast serial preserves its original
credit. The journal displays the number caught, and the hero keeps the fish
after turn-in.

`practice` objectives need no route of their own. The realm credits them when
it answers the request that performs the action: `/v1/quest` (reading a lesson's
journal page), `/v1/screen` pages for the hero, bag, map and party screens, equip and
talent screens, item use, quick chat, combat, shop, trainer and innkeeper
exchanges. A repeated request credits an objective once.

Drillmaster Vale's menu ends with **Skip training** while a hero is between
Vale's lessons. It is a service: page zero answers an `O` offer, and `accept`
marks Vale's remaining lessons completed, without rewards, and replies `A`.
Retrying is safe. A vendor that takes part in a quest lists that quest beside
**Browse wares** while it is active there.

### Quest journal

From the map, keypad 1 opens the journal after the last movement sync. The
ROM continues polling room presence while the journal is open. These routes
take the standard player credential and operate on the caller's character.

| POST | ASCII reply |
| --- | --- |
| `/v1/journal/{page}` | `L0` (last page) or `L1` (another page), then up to four records. Each record contains a ten-digit acceptance ID and a space-padded 20-character quest title. An empty journal replies `L0`. |
| `/v1/quest/{entry}/{page}` | `D` (last page) or `M` (more), followed by the title and five detail rows, each 20 printable ASCII characters. Missing entries or detail pages reply `GONE`. |
| `/v1/abandon/{entry}` | `OK` once this acceptance is absent from the caller's journal. Retaking the quest creates a fresh ID, so resending an old request is safe. |

Both lists and details use zero-based pages. Entries are ordered by acceptance ID.
Each active list row reserves the end of its 20-character label for current/required
progress (for example, `The Wolf Problem 1/6`). For several objectives the list
sums their capped counts. Detail pages show each objective’s individual counts,
the turn-in NPC, and the authored reward. A `practice` objective reads
`Done!` or `Not yet`, and a lesson's pages end with its how-to text. At 6/6,
the wolf quest shows “Ready to turn in.” Talking to the Elder delivers the
authored turn-in text and credits the reward on its final page. The same
transaction removes the quest from the active journal and records completion.
Delivery progress follows the active hero's inventory. Journal detail shows the
requested item, quantity in the bag, and recipient. The recipient's ready
marker follows the same quantities. Reading the final reward page rechecks
and removes the required stacks or units and pays the reward in one transaction.

For a delivery, a repeatable quest, or an NPC with multiple conversations, rewards start on a subsequent page.
Retrying that final page returns completed dialogue. Starting a new conversation
can reveal another eligible quest. A repeatable quest becomes an offer again
on page zero when the hero meets its requirements. Acceptance starts a fresh
journal ID and objective counters. A discarded or completed run's ID cannot
affect a later run. Prior completions keep their prerequisite credit.

### Inventory

Keypad **9** opens or closes the character's inventory. The ROM polls the room
while browsing. Both endpoints accept the standard player token.

| Authenticated POST | ASCII reply |
| --- | --- |
| `/v1/inventory/{page}` | Zero-based pages ordered by item ID. The journal list framing carries up to four stacks. Each has a ten-digit revision and a 20-character label containing the name and quantity. An empty page replies `L0`. Counts above 999999 display as `999999+`. |
| `/v1/item/{action}/{entry}` | Use `use` or `discard` with the selected stack revision. The reply is `R` followed by one space-padded 20-character status line. Refresh the list after an action. |

Each successful action removes one unit. Healing caps at 100 HP. At full
health only a meal that grants or refreshes a Will bonus can be consumed.
Meal bonuses last five minutes. A stronger bonus replaces a weaker one,
an equal bonus refreshes the timer and a weaker meal only heals. The sheet
and armory include the active bonus in Will. Online and offline recovery
apply it only during the part of the recovery interval it was active. Every change to
a stack gives it a fresh revision. A stale or another player's revision
returns `Stack changed` and leaves both health and inventory intact.

With `?rarity=1`, an inventory page starts with `I` in place of `L`. Each
20-byte label starts with a rarity digit, followed by the name and quantity
in 19 characters. Code 0 means unranked. In ascending rarity order the codes
are 1 poor (gray), 2 common (white), 6 uncommon (green), 3 rare (blue),
4 epic (purple), and 5 legendary (gold). Code 6 preserves the existing digits
for all previously authored items. Older cartridges show common as green and
lack the uncommon gem. Earlier realms return the original list, which the ROM
also accepts.

The killing character receives successful rolls from the monster's loot table.
The realm also adds authored quest items on final turn-in and one fish from the current lake per
successful catch. Grants share the same transaction as the kill, reward or catch.

### Professions

The character screen's third page (keypad **7**, then **Right** twice) shows professions. `POST /v1/professions` takes the
character owner's token and replies `NOCHR` if the player has no character.
Its 62-byte reply contains `P`, a digit indicating whether the last catch
raised fishing (0 or 1), then three 20-byte display fields.

| Field | Contents |
| --- | --- |
| Fishing | `Fishing Lv1` for a new or existing hero starting the profession. |
| Last catch | Inventory rarity digit plus the species name padded to 19 characters. Before the first catch this is `0` and 19 spaces. |
| Rarity | The rarity name, space-padded. Blank before the first catch. |

A successful cast rolls once on the map's fishing loot table and independently
has a 20% chance to raise fishing by one. The realm saves the level, catch,
inventory grant and action serial in the same transaction. On a confirmed catch
the ROM reads the professions packet to show the species and any skill gain.
Earlier realms still give the generic catch confirmation.

The ROM sends `POST /v1/professions?t=1`. With `t=1` the reply has a 63rd
byte, `1` once the hero has paid to learn fishing and `0` before. When the hero
first stands facing fishing water, the ROM reads it to show **FIRE + DISC TO FISH**
or **TRAIN TO FISH**. Realms that ignore `t` reply with 62 bytes, and the ROM
then treats the hero as untrained.

### Training dummy attacks

Each standing `X` tile takes three normal hits to break. Melee and ranged
attacks use their usual reach, cooldown, serial and confirmed-hit result.
A broken dummy stays solid and stands back up after 15 seconds. Its health and
respawn time are shared across heroes and persist through a realm restart.
Only the hero who lands the final blow earns credit for an accepted trial.
The attack saves 1/1 progress and makes the trial ready to turn in. Discovery
shows marker 3 over Drillmaster Vale and state 0 on both gate tiles. Vale's
reward page pays 50 copper and 20 XP and saves completion in one transaction.
The next discovery shows state 1 on both gate tiles for that hero.

### Card-grid movement

The current ROM moves heroes a whole 8×8 card at a time (up, down, left or
right) and animates the step locally, so it reports its card *after* moving
rather than asking first. A move to (x, y) is accepted when (x, y) is walkable
and either:

- one older 4-pixel step from the saved position (earlier cartridges), or
- card-aligned (x and y multiples of 8) and reachable in at most
  `MAX_CARD_STEPS` (4) one-card steps through walkable cards. Steps taken
  while the previous request was in flight arrive as one short walk. An
  off-grid saved position counts from the card holding its top-left corner.

The ROM keeps one move in flight and queues up to four further card steps.
When that queue fills, the hero finishes the current step and waits. The ROM
retries the same target and action after a lost or mismatched reply. An
acknowledgment releases the next batch. Ordinary rosters, including the poll
on return from a menu, never reposition the local hero. Room admission uses
the saved card after login, a gate crossing or an explicit `RELOAD`.
If a move keeps failing, keypad **3** leaves for Character Select without a menu. Re-entering
restores the last saved card.

For other heroes, each roster supplies a destination. The ROM queues the
observed destinations per color slot and animates the walk between them.
It follows walkable cards around corners and places the hero directly at
the reported card if a short route cannot be recovered. A turn that starts
and ends on the same card between polls is invisible to the observer.
The six nearest moving heroes get sprites. Additional movers advance one
background card at a time. A missed reply lets queued steps finish. A valid
roster that omits a hero removes it immediately, and 180 play frames without
a valid roster clear the remote heroes from the screen.

A gate request may also be one card step onto the gate tile. Spawn
points and gate arrivals are card-aligned, so older cartridges stay on the
grid too. Positions saved off the grid by earlier cartridges are snapped by
the ROM on entry: it reports the card under the hero's top-left corner, which
is a legal older-style step.

The ROM validates the complete preview before sending the crossing request.
A truncated or unavailable preview leaves the source room playable. A lost
confirmation reply retries the same crossing. The server keeps palette slots
unique across the 15 active players in the realm.

## Original training grounds routes

Earlier cartridges use the routes below. Entering with an earlier cartridge
returns a hero saved elsewhere to a training grounds spawn.

Area 01 is defined in [training_grounds.yaml](../world/maps/training_grounds.yaml). Hero
positions are the top-left pixel of the 5×7 sprite, x 0–152 and y 0–80,
on a 4-pixel grid.

### `POST /v1/room` and `POST /v1/room/{x}/{y}` (token)

The second form asks to move to (x, y). The server ignores a move that is
more than one 4-pixel step on either axis, off the grid, or into an
unwalkable tile, and keeps the hero where it was. A saved position inside a
wall respawns at the nearest free spot by the `S` tiles.

Reply: one 8-byte record per active hero, the caller first:

| Bytes | Field |
| --- | --- |
| 1 | color slot `A`–`O` (unique among active heroes) |
| 3 | x |
| 3 | y |
| 1 | class digit: `0`–`2` warrior, priest, mage; `3`–`5` a spirit of that class (defeated, walking back to its body); `9` = a hero from an older ROM with no character |

Other replies: `FULL` (15 heroes already present; the ROM retries) and
`NOCHR` (the player has no character yet).

A hero leaves the room ten seconds after its last request.

## Dashboard visibility

The dashboard shell, **Lore**, `GET /v1/armory` and `GET /v1/armory/{name}`
are public. Lore readings ship in the dashboard bundle. Anonymous visitors
do not receive live presence or realm notifications. Overview, Features,
Playtesting and Analytics require Moderator, Admin or Owner access. The
backlog, technical debt, reports and screenshots under `/dashboard/assets/`
also require staff access. Private files return `Cache-Control: private, no-store`.
Browser loads of same-origin images, styles and document links can use the
session cookie without a custom header for these files and the snapshot.
Neither file loads nor snapshot polls renew a session.

`GET /v1/dashboard` returns a staff-only realm-wide snapshot. Each entry in `players`
is an online hero with a numeric `area_id` and coordinates local to that area.
`areas` lists every configured area, including empty ones, with its numeric
`id`, display `name`, tile rows in `map`, and `connections`, the distinct
destination area IDs reachable through its exits. Each entry in `exits` gives the gate's
zero-based tile coordinates (`x`, `y`) and destination area ID (`to`). The dashboard
uses gates on the map edges to align neighboring rooms. A two-way connection appears
in both areas. A door inside a map places its destination in a separate
atlas space with a single line connecting the two doors. The inn and basement
are both detached, with a second line linking the two stair tiles. Each area's
`innkeeper` is null or an object with `name` and card coordinates `x`, `y`.
The top-level `map` still
contains the training grounds layout. The roster uses the same ten-second
presence window as the realm. Valid gate activity refreshes active presence.

## Dashboard authentication

Use same-origin HTTPS and `X-Dashboard: 1` for dashboard session requests and
private APIs. `GET /v1/admin/session` returns `google_client_id`, `password`
(a boolean) and `user` (null or email and role). For Google, POST to
`/v1/admin/challenge` for a five-minute nonce and matching HttpOnly cookie.
Pass the nonce to Google Identity Services, then POST `{"credential":"<ID token>"}`
to `/v1/admin/session`. The server consumes the nonce, verifies the token and
checks the linked staff identity. The response sets a Secure HttpOnly SameSite
Strict cookie. POST to `/v1/admin/logout` to invalidate it. Sessions last up to
eight hours with a 15-minute idle timeout. Session checks do not extend it.

The Owner can GET `/v1/admin/staff` for accounts and recent activity or POST
`{"email":"helper@gmail.com","role":"moderator"}` there. Allowed actions are
`moderator`, `admin` and `revoke`. Owners cannot be changed through this API.
A role change or removal invalidates existing sessions. Insufficient access
returns 403. Database collections at `GET /v1/dashboard/database/{collection}`
require Admin or Owner. On password-only realms, send `Authorization: Bearer
<admin password>` with an empty JSON object to the session POST or directly
to Admin APIs. This method is disabled when Google is configured.

## Beta key administration

`GET /v1/admin/beta-keys` requires Admin or Owner.
It returns `testers` with label, last_used, heroes, revoked_at and revision.
`POST` to the same path with the same authorization and JSON body
`{"labels":["TESTER01","TESTER02"]}` creates up to 100 accounts atomically.
For existing testers send `{"label":"TESTER01","revision":1,"action":"regenerate"}`
or use action `revoke`. Both rotate the player token and preserve heroes.
The response includes updated testers and a one-time `keys` object mapping
labels to new keys. Revocation returns an empty keys object. Responses are
non-cacheable. Missing or wrong credentials return 401, disabled administration
returns 503 and conflicting names or outdated revisions return 409.

When configured, `GET /v1/web/` serves the static web player and its assets.

## Analytics

`GET /v1/admin/analytics?days=N` (N 1-365, default 30) requires Moderator, Admin
or Owner and returns the dashboard's Analytics
report as JSON: `summary` (online, active today/7/30 days, new players, play
hours, session length), `daily`, `hours`, retention `cohorts` (day 1/7/30 and
any return, by first day played), the new-player `funnel`, `stopped` (players
unseen for `lapsed_days`, with level, last room and open quests), `classes`,
`makeup`, `progression` (median play time to each level), `rooms`, `quests`,
`activity`, `items`, `economy`, `wealth`, `clients` (web or desktop) and
`players`, plus `names` to label codes. Days follow `INTV_ANALYTICS_TZ`
(default America/New_York). Responses are non-cacheable; credentials behave as
for beta keys.

Nothing in the game protocol changes: migration 037 records events with
triggers on the game's own tables (`analytics_events`), sessions from the
presence heartbeat (`analytics_sessions`, split by 5-minute gaps or a change of
hero) and seconds per room (`analytics_room_time`). The enter route notes
whether the player uses the web player (requests with an `Origin` header) or a
desktop emulator. Each report folds events older than 180 days into
`analytics_daily` and deletes them; sessions and room time are kept.

## Server probes

- `GET /healthz` returns HTTP 200 and `{"status":"ok"}` when the API is running.
- `GET /readyz` returns HTTP 200 and `{"status":"ready"}` when the validated
  world registry is available and the game can execute a PostgreSQL write check
  on the players table. Readiness failures return HTTP 503. World initialization
  errors during normal startup stop the worker before it serves HTTP requests.

## Monster combat exchange

The combat ROM adds `?fight=1` to both forms of `/v1/play`. The unqualified
routes retain their eight-byte hero records. Earlier realms ignore the query
and the cartridge can still display their static figures and roster.

Copper Bell Basement (13) uses the same roster for its five 1 HP rats.
In that area the ROM draws figure 2 as a rat and plays a short squeak for
each death. No extra bytes are needed. Rats respawn after 60 seconds
when their home card is clear.

A combat reply contains the following fields, in order.

| Width | Field |
| --- | --- |
| 1 | Literal `!` |
| 3 + 3 | Current health and energy in decimal points |
| 3 | Next action serial, wrapping from 999 to 000 |
| 1 | Action result. Zero for a poll, blocked action, or cooldown. Values 1–4 give the clear swing/shot distance, 5 confirms a fish caught, and 6–9 indicate a hit at distance 1–4. |
| 2 per living monster | Column and row, each encoded as ASCII `A` plus its zero-based card index |
| 1 | Literal `!` ending the monster list |
| 8 | Social block (below) |
| 2 + 2 per body | With `&b=1`: the body block (below) |
| 2 + 3 per spot | With `&b=1&n=1`: the harvest spot block (below) |
| 2 | With `&b=1&n=1&k=1`: the combat flag, `~0` or `~1` (below) |
| 2 + 5 per member | With `&b=1&n=1&k=1&p=1`: party vitals (below; 9 per member with `f=1`) |
| 2 + 1 per member | With `&b=1&n=1&k=1&p=1&l=1`: light radii (below) |
| 4 per hero | Color slot A–O, then two bytes encoding x and y as ASCII 33 plus the pixel coordinate divided by four, then the existing class digit. The caller is first. |

The social block is `$` followed by seven characters, each `-` when absent:

| Width | Field |
| --- | --- |
| 3 | Color slots of the caller's party at positions 0, 1 and 2, when present in the room. Everyone sees position 0 blue (1), 1 red (2) and 2 white (7). Outside a party a ROM draws its own hero red and others gray. |
| 3 | The latest quick-chat phrase said in the room within 3 seconds: speaker slot, phrase digit (0 YES, 1 NO, 2 COME HERE, 3 ATTACK, 4 STOP, 5 HEAL ME, 6 PROTECT ME) and a sequence digit that changes with each saying |
| 1 | Slot of a hero whose party invitation (valid 30 seconds) awaits the caller's answer |

With `&b=1` on either combat request, the social block is followed by `*`, a
count digit (0–4) and each body's column and row as ASCII `A` plus its card
index. A body is a spirit's (where it fell) or one left by a hero who returned
to life in the last five minutes, at the body or through the Angel of Rest.
Only heroes in the caller's chapter count, and the realm sends only as many as
fit in the 129-byte mailbox. The ROM draws them in gray.

With `&n=1` as well, the body block is followed by `^`, a count digit (0–6)
and, per harvest spot, its column and row (ASCII `A` plus the card index) and a
kind: `C` a copper node ready to mine (`c` once used, for later), `H` honeyweed,
`W` a skinnable monster's body, which lies where the monster died for five
minutes, and `L` a woodcutter (`l` for the moment after a wolf bites one).
Woodcutters come first. They walk tree to tree on the realm's clock, and
wolves with no hero in reach go after them. They never die. Only spots that fit in the mailbox are sent. `&d=9` on a movement
request acts on the hero's own card: on a spot, the loot notice says which
training it needs (`LEARN MINING FIRST`, `LEARN HERBALISM`, `LEARN SKINNING`);
no gathering profession can be learned yet. It consumes the serial and returns
result 0.

With `&k=1` as well (and room in the mailbox), the spot block is followed by
`~` and `1` while a monster is after the hero (in combat) or `0`. Casting a
line in combat returns result 0 with the loot notice `IN COMBAT`.

With `&p=1` as well (and room in the mailbox), the combat flag is followed by
`%`, a count digit (0–2) and, for each other member of the caller's party in
position order and wherever they are: the position digit (0–2), the first two
letters of the name and health and energy as one digit each, in tenths of the
100-point scale rounded up (`0` only at zero, `9` from 81 up). A spirit's
health is `0`. With `&f=1` as well (v0.2.15 cartridges; `p=2` means the
same) the block starts with `$` instead of `%` and health and energy are three
right-aligned characters each (` 95`, `100`), 9 bytes per member. A realm that
predates `f` sends `%`, which those cartridges skip. With `&w=1` too (v0.2.19
cartridges) the block starts with `#` and carries the first six letters of the
name (space padded): position, 6 letters, health (3), energy (3), 13 bytes per
member. A realm without `w` answers `$`, which those cartridges also read.

`&m=NN` (0-99) on a room poll reports the cartridge's previous FujiNet
exchange in frames (a sixtieth of a second each). The party screen shows it in
milliseconds for each online hero (`--` when unknown or offline), with the
caller's own and the realm's average time to answer a room poll on its last
row (`YOU 133MS SRV 4MS`).

With `&l=1` as well, the party vitals are followed by `*`, the caller's light
radius digit (1-3 cards) and one radius digit per member listed in the party
vitals, in the same order. The light is a dedicated tool slot (below).

#### Tool slots

Items under `world/items/tools/` (`tool_slot: light`, `light_radius` 1-3) never
go in the bag: granting one (vendor, quest reward or loot) puts it in its slot
when it lights farther than the one there, and otherwise does nothing. A vendor
refuses to sell a light that is no better. A hero with an empty light slot
carries the starter torch (radius 1). Character screen page 7, TOOLS, shows
the slots.

#### Special moves

`&u=N` on a movement or poll request (cartridges v0.2.67 on) uses the move on
key slot N: `1` keypad **4**, `2` keypad **2**, `3` keypad **6**, `0` none.
It consumes the serial like an attack. The realm spends the move's energy and
starts its cooldown only when the move goes off; the loot notice names the move
(`POWER STRIKE`) or why it didn't (`NOT ENOUGH ENERGY`, `NOT READY`,
`NOTHING AROUND YOU`, `TOO CLOSE TO CHARGE`, `ONLY THE UNDEAD`,
`BOSSES RESIST IT`). The result digit is as for an attack, except that 10 or
more (`:` onward) means the move carried the hero (result − 10) cards in the
facing direction (Charge, Blink); the cartridge moves its hero there.

Each class learns a move every two levels from its trainer's MOVES option,
which costs 8 × level² copper; level-1 moves are known from the start. A new
move goes on the first empty key. Moves and their numbers are in
`world/skills/`; the realm keeps known moves, keys and cooldowns in
`character_moves`. Rooms the hero enters are kept in `character_visits` for
the map.

Mages and priests spend 10 of their 100 energy on each spell. Energy refills
only out of combat; a caster with less than 10 does not cast and gets the loot
notice `OUT OF ENERGY`.

### `POST /v1/say/{phrase}` and `POST /v1/party/{choice}` (token)

`say` (phrase 0-6) shows a phrase to everyone in the room for 3 seconds.
`party` answers the pending invitation (0 declines, 1 accepts) or leaves the
party (2). A party holds 3 heroes; the inviter takes position 0 and each new
member the first free position. A party left with one member disbands. Both
reply `OK`, or `NOCHR` without a character.

A side button sends a movement request with the current card position,
the hero's facing as `&d=1` (up), 2 (down), 3 (left), or 4 (right),
`&s=NNN` using the advertised serial, and `&t=0` or `&t=1` for the stance
(keypad 5; optional, default 0). With `t=1` a priest's bolt heals the first
other living hero in line by 10 (or the priest, applied to the reply's
health, if no one is in range) and harms nothing, and a mage's bolt does 1
damage instead of 2 and freezes the wolf it hits (no moving or biting) for
2 seconds. Warriors' stance does not change combat yet. The realm resolves the attack from the accepted position.
Retrying the same serial returns its result without dealing damage again.
The local ROM animates the returned path and impact. Clear shots also return
their travel distance in rooms without wolves. Hero movement may cross a wolf
tile; the v0.2.3 ROM no longer tries (a wolf blocks the disc) and turns a side
button toward a wolf in reach when none is in front. Wolf pathfinding treats heroes as solid. Wolves move before a request's new hero card is saved; a wolf that ends up on that card gives way as a hero would, carrying on to the card beyond if free or stepping back (a wolf the hero walked into moves along the hero's path or to a free neighbouring card). Combat snapshots include online
recovery up to 100 points. Health recovers at 0.03 HP per point of Will per second
outside combat, and energy recovers at 5 points per second in all rooms. Up to 28 wolves and
15 heroes fit in one reply. A lethal bite leaves the hero's body where it
fell and sends it as a spirit (0 health, class digit + 3) to the graveyard
(area 6); `RELOAD` then shows it there. Wolves ignore spirits, spirits do not
regenerate, and their attacks and casts only advance the serial. Moving onto
the body's card in its area revives the hero at half health (50). The ROM waits for a validated room response before drawing
wolves. Combat rooms use the living wolves in the response. In Grobers Lake
(area 5), the single wolf's coordinate is the combat tile at the feet of its
double-size sprite. A legacy roster
enables the static figures from the objects layer.

On the first room admission after the ten-second presence timeout, the realm
also restores health for elapsed offline time at the character’s Will rate,
up to 100. It consumes the saved timestamp in that transaction. Energy uses
online time only.


With `&elite=1` on either combat request, Fenris uses a lowercase column
(`a`–`t`) and the same uppercase row as the other wolves. His index can
change as wolves die. The ROM uses the current snapshot to color him gold
and show FENRIS in the player-count field. Omitting the flag keeps all
columns uppercase and the packet length stays the same. Ordinary wolves
respawn 180 seconds after death and Fenris after 600 seconds, once their
home tile is clear. Retried killing blows grant no additional loot or XP.

With `&g=1` on either combat request, a boss (a monster authored `boss: true`,
such as the Crypt Keeper) also uses a lowercase column, and a healer (`role:
healer`) uses a lowercase row (`a`–`k`). Omitting the flag keeps both
uppercase. The ROM colors bosses gold and healers green.

**Instances.** Rooms in a zone whose rules set `instance: true` (the Haunted
Cellar, areas 38-49) are played in copies. Crossing into such a room from
outside the zone puts the hero in the newest live copy held by the hero or a
party member, or in a new one. In an instanced room the roster, the bodies
block and the monsters cover only heroes in the same copy, and each copy saves
its own monsters. A copy stays alive for 30 minutes after a hero last stood
in it; leaving does not end it. No route or reply changes shape.

**Elites.** Monsters authored `elite: true` keep a threat list: damage adds
threat (three times for a warrior's hit), and healing an ally adds half the
heal to the healer's threat on every elite fighting that ally. An elite turns
to whoever leads by more than 10%. Hitting or alerting one monster of a spawn
`pack` brings its whole pack. Casters strike from up to `reach` cards; healers
mend a pack-mate below 70% health; a boss's wail hits every hero in the room.
An elite whose room empties, or which walks home with no one left to chase,
returns to full health with its threat cleared. Elites give twice the kill XP
and bosses four times.

Combat cartridges can add `&audio=1` to both forms of the `?fight=1` request.
The reply then starts with `#` and inserts one byte after the result digit,
before the list of monsters. Subtract ASCII 48 for the room’s cumulative monster
deaths modulo 64. The ROM takes its first validated snapshot as a baseline.
Later increases trigger death sounds, including kills by other heroes. A
retried hit retains its result and death count. With 28 wolves and 15 heroes
the extended reply fills the 129-byte mailbox exactly. The ROM also accepts
the original `!` reply from earlier realms.

With `&order=1` on a combat request, the realm uses the same layout as the
audio reply with a `%` prefix. The serial now covers every movement request,
including a walk with direction 0. An entry poll supplies the next serial.
Ordered polls and moves include `h=NAME` for the selected hero. If that name
doesn't match the active character, the realm replies `RESELECT` and the ROM
returns to Character Select. Gate previews and confirmations also accept
`h=NAME` and reply `BLOCKED` if the active character has changed.
The ROM sends the advertised serial as `s=NNN` on each move. A valid move saves the target,
applies any action and advances the serial modulo 1000 in one transaction.
An acknowledgment must contain the requested coordinates and the next serial.
An exact retry of the last command at its saved position returns the result
again. The realm returns `RELOAD` for a conflicting serial or an illegal
destination so the ROM can fetch the current map and saved position.
Earlier realms answer with their existing roster formats. On those realms
the ROM matches the returned coordinates to its outstanding request.

A shoreline cast uses the movement route and the same action serial as an
attack. Directions 5, 6, 7 and 8 cast north, south, west and east. The realm
checks for a water tile next to the hero's accepted position in the current
bridge phase. All water tiles qualify. Result 5 confirms one saved fish.
The realm adds the targeted water tile's bonus to the map's base chance.
At Grobers Lake this gives 75% on ordinary water and 85% on a bonus tile.
Bait adds ten percentage points and the Fine Pole adds five, capped at
100% overall. Water size affects only the species roll. For a body of N
water tiles connected north, south, east or west, each weight is multiplied
by `(N / 53) ^ (r / 3)`, where r runs from 0 for poor to 5 for legendary.
Maps without a custom table use the Grobers Lake species. Each upgrade multiplies
the relative weights for poor, common, uncommon, rare, epic and legendary
catches by 1, 1.1, 1.1, 1.5, 1.75 and 2 respectively before the species roll.

A miss returns 0 (`NO BITE`) and leaves the last catch, skill and quest
progress unchanged. A valid cast consumes one available bait and starts
a three-second cooldown even on a miss. The ROM animates the float for
240 frames before showing the result. Casting onto land, onto a lowered bridge or
during cooldown returns 0 without using bait. Replaying the same serial
returns its result without repeating the cast. Fishing preserves
out-of-combat health recovery.


Screen footers are blank: the cartridge no longer prints control hints (the
top side button selects, CLEAR goes back). A `0`-`9` or `:`-`>` target digit
names the screen to open (`>` is 14).
