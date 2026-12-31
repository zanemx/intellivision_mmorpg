# Intellivision MMORPG

**Paralellia**: a homebrew MMORPG for the original Intellivision, played
online through FujiNet. Heroes start in the training grounds outside
Finkeep Castle, in the Kingdom of the Crimson Forest.

The ROM boots to a title screen, asks the server for its list of realms
("find a server"), connects, plays the intro story the first time, and has you create a hero (name, gender,
race, class and specialization) or pick your existing one. You then walk
the Training Grounds and enter Finkeep Courtyard through the north gate.
Drillmaster Vale stands in the center of the Training Grounds, under a gold
**!**. Walk into Vale to start the new player lessons, written for players who
have never tried an online role-playing game:

| Lesson | From | Teaches |
| --- | --- | --- |
| **Welcome to Lelia** | Vale | Quests, XP, and keys **1** (journal), **7** (hero) and **8** (map) |
| **Pack and Gear** | Vale | The bag (**9**), wearing gear, using a potion |
| **The Gate Trial** | Vale | Attacking, energy and stances (**5**), in your class's own words. Opens the north and east gates |
| **Meet the Elder** | Vale | The way to the village |
| **A Warm Bed** | Village Elder, then Innkeeper Branst | Setting a Home, selling goods, what coins are worth |
| **Stronger Together** | Village Elder | Parties, quick chat (**0**), and the tank, healer and damage roles |
| **Cellar Rats** | Innkeeper Branst | The first real fight: which monsters chase you, resting, what happens if you fall |
| **Market Day** | Innkeeper Branst, then Herbalist Wren | Buying from a vendor |
| **New Tricks** | Innkeeper Branst, at level 2 | Talent points, learning a move from a trainer, using it (**4**) |

The lessons and Cellar Rats give enough XP to reach level 2. A line at the
lower left counts each step (**LESSON: 2 OF 3 DONE**), and the quest's page in
the journal repeats the instructions.

**Played before?** Walk into Vale and choose **Skip training**. It finishes
Vale's lessons and opens the gates at once, without their rewards. The village
lessons are ordinary quests you can leave alone.

From the north gate, the village road runs through Finkeep Courtyard to Forest
Entrance. Its east trail leads to Grobers Lake.

From Forest Entrance, head north to **Pine Hollow** or west to **Briarwood**.
Both trails lead to **Fenris Den** in the northwest. Look for the
[gold wolf and FENRIS on the HUD](docs/screenshots/fenris.png).
He has 54 health (27 standard hits), deals 10 damage per bite and returns ten minutes after defeat.
Ordinary wolves take three hits and return after three minutes.

Starting at level 5, turn in **The Mountain Expedition** to Bash to unlock
**Hunt for Fenris**. Accept the hunt before killing Fenris. Return to Bash
for 2 silver (200 copper), 500 XP and Gray Pants (+1 armor). Press **7**, open Inventory,
select the pants and press **ENTER** to inspect them, then **ENTER** to equip.

Lelia's money is copper, silver and gold: 100 copper make a silver and 100
silver a gold. The killing blow automatically puts loot in your bag. Every
wolf drops a few copper, and now and then a pelt, a fang, a potion or a piece
of gear. Fenris drops 1s 50c to 3s and two wolf pelts, with chances for a fang,
a potion, leather armor and his exclusive Fenris Claw. In the
[loot notice](docs/screenshots/wolf-loot.png), `+6C +WOLF FANG +2` means six
copper, a fang and two other item stacks. Press **9** for your bag; your coin
shows in its title.

In the Village Market, Herbalist Wren stands between the weapon and armor
stalls and sells Health Potions and Energy Potions (each restores a quarter of
the pool) for 1 silver each: walk into her and choose **Browse wares**.

In Village Exterior, walk north through the [door under the copper bell](docs/screenshots/copper-bell-door.png)
on the right. Inside [The Copper Bell Inn](docs/screenshots/copper-bell-inn.png),
walk up to Innkeeper Branst in the center aisle to **Sell goods** for coin
or **Set as Home**. Choose **Cellar Rats** and take the southeast stairs to
the [Copper Bell Basement](docs/screenshots/copper-bell-basement.png).
Each [rat](docs/screenshots/cellar-rat.png) falls in one hit. Kill five and return to
Branst for 50 copper and 20 XP.

Each hero can have one Home across all chapters. Setting another replaces it.
While alive and out of combat, press **3**, choose **RETURN HOME** and
confirm the inn's name with **ENTER**. Each hero can teleport home for free
once every 20 minutes. Logging in still restores your last position, and
defeated heroes still go to the graveyard.

In the Training Grounds, the southern drawbridge crosses the moat
[during the day](docs/screenshots/training-bridge-day.png) and
[rises at night](docs/screenshots/training-bridge-night.png).
If you're on the bridge at nightfall, you'll return to the bank.

Up to 15 players share the realm,
each in a distinct color with a class sprite (warrior,
priest or mage). The server saves every step in PostgreSQL, blocks walls,
and restores your area and position on the next launch.

[Download Paralellia for Android](https://github.com/zanemx/intellivision_mmorpg/releases/latest/download/Paralellia.apk) (Android 8 or later). Open the APK on your phone, allow your browser to install it if prompted, and select **FINKEEP** in the game. Each successful push build on `main` updates this link. Install newer APKs over the existing app to keep your heroes.

On a Mac, launch with `python3 client/play.py` instead of `run.sh` (setup
in [client/README.md](client/README.md)). Each desktop ROM window has its own
clickable hand controller on its right. Click a side button to select and hold
the disc to move. Arrow keys and Right Shift also work. On the console, use the
physical controller as usual.

The game opens with a classic Intellivision-style title card, "Part12 Studios
presents LELIA ONLINE" with the version, then the title screen: LELIA ONLINE in
big yellow vine-style letters, centered between the two vines, with moths of many colors drifting across at different
heights and speeds. Any button goes on to **Choose a Server**.

The first time a FujiNet device connects, a short illustrated story plays
before Character Select: the lorefolk who fled to Lelia as the age of reason
spread doubt, the moth that still carries messages between Earth and Lelia,
Crowvel plaguing the Kingdom of the Crimson Forest, and where your journey
begins. The disc or the top button turns each page and disc left goes back; it
can't be skipped the first time. Later visits go straight to Character Select
(the device remembers in FujiNet AppKey 4). **REPLAY INTRODUCTION**, the last
choice on Choose a Server, plays it again. To change the story, edit the pages
in `tools/story.py`, run it, then rebuild the ROM with `tools/build_rom.py`.

Each player has three character slots. On **Character Select**, move with the
disc or press **1**–**3**, press the top button to play a hero or to start a
**+ NEW CHARACTER**, and press **CLEAR** then the top button to delete one.

On every menu the **top side button** selects (ENTER does the same) and
**CLEAR** goes back; the two lower side buttons do nothing yet. Screens no longer
spell out the controls.
Once a hero has reached level 11, **CHOOSE A CHAPTER** follows: every ten
levels opens a new chapter of Lelia, and you only meet heroes in the chapter
you pick. Back in an earlier chapter you play at its top level (10, 20, ...)
with the gear, bag and talents you left there, and earn no XP. Reaching
level 11 in chapter 1 carries you into chapter 2 with a copy of them.
In the world, the disc moves you and the keypad does the rest:

Outside a party your hero is red on your own screen and other heroes are gray.
In a party of three every member sees the same colors: the leader blue, the
second member red and the third white.

No two creatures stand on the same card. Walking into a wolf or another hero
takes you straight through to the card beyond it, if that card is free;
otherwise you stop where you are.

| Key | In the world |
| --- | --- |
| **Top side button** (Right Shift, Space on the web) | Hold it and push the disc to attack that way (up, down, left or right); keep both held to keep attacking at the attack speed. While it is held the disc turns you without walking. A press with the disc centered never attacks (on a harvest spot it gathers). Out of combat, pushing toward water from the shore casts a line instead. Warriors hit the adjacent tile, priests and mages shoot up to four tiles. Enemies block the way. The two lower side buttons are kept free for later uses and don't attack |
| **2** / **4** / **6** | Your class's moves, once a trainer has taught them (each class starts with one on **4**) |
| **8** | Map |
| **1** | Quest journal |
| **3** | **RESUME**, **RETURN HOME** or **CHARACTER SELECT** (**CLEAR** or **3** closes the menu) |
| **5** | Switch stance, shown at the lower left with a tink. Warrior: offensive / defensive (not yet used by combat). Priest: **Shadow** (bolts harm) / **Holy** (bolts heal the first hero in line, or you). Mage: **Fire** (full damage) / **Ice** (half damage, freezes the wolf for 2 seconds). Bolts take the stance's colors |
| **7** | Character screen: summary, attributes, combat, talents, moves, gear and inventory pages |
| **ENTER** | Gates, NPCs, and fishing at a shore |
| **9** | Bag |
| **0** | Quick chat strip on the bottom row: the disc cycles PARTY..., YES, NO, COME HERE, ATTACK, STOP, HEAL ME and PROTECT ME; **ENTER** says it (or opens the party screen); **CLEAR** or **0** closes it |
| **ENTER** (or top side button + disc toward the water) | Fish when facing water from shore, out of combat |

The top row shows your name and (level), then three bars (health in orange,
energy in cyan, progress through the level in blue). Party
members' names and bars sit under your name at the left. When Fenris
appears, the messages announce FENRIS RISES AND ROARS AT YOUR ARRIVAL.

A new level refills your health and energy. Out of a fight a full screen
celebrates it (any button continues); with a monster within three cards the
room stays, the border flashes gold, your name flashes, and the messages say
LEVEL UP!, HEALTH AND ENERGY RESTORED and NEW TALENT POINT over five seconds.

You are **in combat** while a monster is after you; it ends when the monster
gives up or you leave the room. You can't fish in combat (the lower left says
**IN COMBAT**), so a mis-press while fighting at the shore attacks instead.

Each hero starts in the first stance (offensive, shadow or fire). Switching
plays a short tink and shows the stance at the lower left. A noise burst
sounds whenever a bite costs you health.

Every message (stance, realm notices such as quest discoveries, fishing and
chat) appears at the lower left. Up to four stack there, the newest on the bottom row
pushing older ones up; they all clear three seconds after the last one arrives.
While a prompt such as JOIN PARTY? holds the bottom row, the messages sit one
row higher (three at most).

To try parties without another player, run `python3 tools/party_bots.py
--invite YOURHERO` and stand in the village: two bot heroes (ABOT and ZBOT)
invite you, chat, and show in your party vitals. See the script for details.

A quick-chat phrase shows in that stack for everyone in the room, in the
speaker's color (white outside a party), with a bobbing **!** over the
speaker. The party screen lists your party and the heroes in the room: pick
INVITE NAME to invite one or LEAVE PARTY to leave. The invited hero sees
**JOIN PARTY?** in the bottom-left corner: **ENTER** accepts, **CLEAR** declines.
In a party, the upper left (under your H gauge) shows each other member,
wherever they are: their name (up to six letters) in their party color, and
under it their health (red) and energy (blue) side by side, like `100100`. Heroes and wolves
walking over those cards are hidden there.

The party screen (keypad 0, PARTY...) has two tabs; Left and Right switch
between them. **YOUR PARTY** lists the members with their pings, REMOVE NAME
for each other member (party leader only) and LEAVE PARTY. **INVITE** lists the
other heroes in the room who aren't in your party, with their pings; picking
one invites them. Both show, on their last row, your ping and the realm's
average time to answer (`YOU 133MS SRV 4MS`).

At night your torch lights the cards around you, and each party member's
torch lights the cards around them on your screen too. The starter torch
lights one card around you; a Lantern (two) and a Bright Lantern (three) are
upgrades, sold for now by Herbalist Wren. Lights go in a dedicated tool slot,
not the bag: the character screen's last page, TOOLS (keypad 7, then Left),
shows it.

Mages and priests spend 10 of their 100 energy on each spell; energy refills
only out of combat. With less than 10, the lower left says **OUT OF ENERGY**.

Your hero turns to face the way you last walked or attacked, left or right.
In the forest and lake rooms the exits are open trails, without gates.

The bag shows eight items as 16x16 icons in two rows of four, with how many
you carry under each and your coin in the title. The disc moves the arrow, and
the selected item's name and use show below. **ENTER** opens it: choose
**USE** (food and potions), **EQUIP** (gear) or **DESTROY**, which asks once
(**DESTROY ALL 3?**: **ENTER** destroys, **CLEAR** keeps). More than eight
kinds of item continue on a second bag page below the first. **CLEAR** goes
back; at the bag, it closes it.

Copper nodes (an orange **@**) and honeyweed (a yellow **\***) grow in the
forest, and slain wolves leave a gray body for five minutes. Stand on one and
press the top side button with no enemy in reach: for now the lower left tells you
which profession to learn (mining, herbalism or skinning).

Fishing has to be learned: walk into Fisherman Reed at Grobers Lake and
choose **Learn fishing 10c** (it costs 10 copper). His fishing quests, and the
other perch quests, open only after the lesson. You also need a rod in your bag. Fishmonger Tull,
across the lake from Reed, sells a **Used Fishing Rod** for 20 copper and buys
the fish you catch (**Sell fish**). Until then a cast shows **TRAIN TO FISH**
or **NEED A FISHING ROD** at the lower left.

Face any water from shore and press **ENTER** to fish. Try the courtyard
pool or the Training Grounds moat. Bigger bodies of water give you better
odds of catching rarer fish. Most tiles give you a 75% chance to land a
fish. Four unmarked spots at Grobers Lake raise that to 85%.
Fisherman Reed accepts Yellow Perch from any water. Perch you caught before
accepting his quest count, so with six in your bag you can hand them in
right away. Press **5** for
**Professions** to see your fishing level and your latest catch.
Fishing begins at level 1 and each catch has a 20% chance to raise it by one.

Visit Fisherman Reed's **Tackle shop** for bait and a Fine Pole (it also counts as your rod). Together
they raise the catch chance to 90% in ordinary water and 100% at a bonus
spot. Choose
**Cook fish** at Reed to turn a catch into a meal. Eat it from your bag
to restore health and boost Will for five minutes.

[Play in a browser](https://paralellia.73-114-44-177.sslip.io/v1/web/) with an
eight-digit beta key. See the [web player guide](client/web/README.md).

The [protocol guide](docs/PROTOCOL.md) describes how the client and server talk.

## Add game content

Start in the top-level `world/` directory. The [world authoring guide](world/README.md#add-a-definition)
walks through adding an item to a loot table, connecting a playable map, and checking
your changes before restarting the realm. It also links to examples for each content type.

Maps, gates, and placements using existing graphics can ship as YAML alone.
New sprite artwork goes into the cartridge. Follow the [client artwork instructions](client/README.md#add-or-update-sprite-artwork)
when a new figure needs its own appearance.

## Run the client

If you pull an update while playing, ask Claude to restart the running game
servers and ROM windows with the same profiles. The [pull instructions](CLAUDE.md#when-caleb-pulls-the-repo)
also apply when you ran the pull yourself.

From the repo root, join the hosted Paralellia realm on macOS:

```sh
python3 client/play.py
```

On Linux, run `./client/run.sh`. Both launchers use the public realm by default.

The client launcher starts FujiNet (the network adapter), not FastAPI.
Closing the emulator stops only the adapter it started. Use
`./client/run.sh -f1` for fullscreen. The prebuilt ROM and mini firmware
are bundled.

On a new machine, follow [the one-time Linux setup](client/README.md) to install
the FujiNet-enabled emulator and backend. Plain jzIntv does not support FujiNet.

After the ROM joins, your hero appears in the color and position supplied by
the server. A full room displays a retry message until a place opens.
If the server disconnects, the avatar holds its place and retries the pending
step until the server confirms it.

## Try three players on one computer

Use one terminal per client to join the hosted realm. If the default client is
already open, start with Caleb.

| Local player | Launch command |
| --- | --- |
| Your default profile | `./client/run.sh` |
| Caleb | `./client/run.sh --profile caleb` |
| Robert | `./client/run.sh --profile robert` |

Focus a window and use the arrow keys. A hero keeps the same color on every
screen, whichever window you control. Closing a window frees its place in
about ten seconds. Run the same command to return to the saved position.
The server reuses the profile's last color when it is available.

The launcher keeps each profile's credential under
`${XDG_DATA_HOME:-~/.local/share}/intellivision-mmorpg/profiles/`.
Positions live in the server's PostgreSQL database. Use the same profile and
server address each time to resume that player.

## Play from separate computers

On each computer, run the launcher for its operating system from the repo root.
Both launchers join the same hosted realm, FINKEEP. Each computer can use its
default profile. To host a separate realm for development, follow the
[local server instructions](server/README.md#start-it).

## Realm dashboard

Open the [realm dashboard](https://paralellia.73-114-44-177.sslip.io/dashboard) in a browser.
Only **Lore** and **Armory** are public. Visitors start in
[Chronicles of Lelia](https://paralellia.73-114-44-177.sslip.io/dashboard#lore).
Each reading has a shareable link, such as `/dashboard#lore/fenris`. The story
draws on the cartridge introduction, world maps, quests and NPC dialogue.

For signed-in staff, **Overview** joins room maps edge to edge at their gates. Grobers Lake is east of Forest Entrance.
Select **Full screen** to expand the atlas, or select a hero in the roster to highlight their position.
It shows realm-wide player counts, capacity,
and the time since the last successful Git deployment restarted the server.
Select the short commit hash to see what changed.

Choose **Sign in** to use an approved Google staff account. Moderators can read
Overview, Features, Playtesting and Analytics. Admins can also use Database and Beta keys. The Owner can grant,
change and revoke roles in **Staff** at `/dashboard#staff`. Player profiles and
beta keys never grant dashboard access.

The [Database tab](https://paralellia.73-114-44-177.sslip.io/dashboard#database) opens a separate
read-only browser for staff. Choose a collection, page through
ten records at a time, or expand a character to see their stats. Quick links
on Overview lead to [Swagger docs](https://paralellia.73-114-44-177.sslip.io/docs),
[readiness](https://paralellia.73-114-44-177.sslip.io/readyz), and the [dashboard API](https://paralellia.73-114-44-177.sslip.io/v1/dashboard).

The **Features** tab at `/dashboard#features` lets you search the [feature backlog](server/dashboard/public/backlog.md)
and browse one section at a time. Each level-two Markdown heading appears in the section directory.
Technical debt is tracked in [techdebt.md](server/dashboard/public/techdebt.md).
Wrap completed items in `~~double tildes~~` to strike them out.

Open **Armory** at `/dashboard#armory` to see a hero’s cartridge sprite, level
progress, attributes, combat stats, and inventory. Choose **Find character** to
browse saved heroes or search by name. Each character has a shareable profile link.

Open **Analytics** at `/dashboard#analytics` to see who plays and for how long, who comes back, where new players
stop, and how classes, rooms, quests and the economy are used.

Open **Playtesting** at `/dashboard#playtesting` for the latest field report,
emulator screenshots, scorecards, reproducible findings and a comparison with
vanilla World of Warcraft starting zones. The [playtesting guide](playtesting/README.md)
explains how to run the isolated lab and add another report.

## Starting this project with Claude

Open Claude Code in the repo and paste:

> Read the client README and verify the hosted realm’s readiness. From the
> repo root, launch `python3 client/play.py` on macOS or `./client/run.sh`
> on Linux. Preserve my profile. If you cannot open a desktop window, give
> me the launch command. Ask before installing tools or changing source.

The ROM source is in `client/source/`. The mini firmware, source, and license
are in `client/bios/`.
