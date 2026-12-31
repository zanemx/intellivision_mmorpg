# World content

`world/` is the home for Paralellia’s data-driven world definitions. YAML
is the primary format. Keeping these files alongside `server/` and
`client/` lets authors edit world content independently of server logic and
client implementation. The ROM fetches its playable maps from the server,
which builds them from these definitions at startup.

## Add a definition

The loader discovers YAML files in supported categories automatically, including
files in nested item directories.

1. Pick the category in the [directory guide](#directory-guide). Copy a nearby
   YAML file of the same type, give it a new permanent `snake_case` ID, and
   name the file after that ID. Keep one definition per file.
2. Fill in its fields and link it to the definitions that use it. For example,
   a monster selects a loot table, and each entry in that table selects an item.
   The [schemas](../server/world_data/schemas/) give the accepted fields and types.
3. [Validate the whole world](#validating-world-relationships). Restart the
   local realm to publish the changes. For a playable map, open the dashboard
   atlas and walk its gates in the emulator.

For example, to define a healing item, create `world/items/consumables/field_tonic.yaml`
with this content.

```yaml
id: field_tonic
name: Field Tonic
heal_amount: 4
```

To include it in the Forest Wolf's potential drops, append this list entry
under `entries` in [its loot table](loot_tables/forest_wolf.yaml). The monster
already references that table through `loot_table_id`.

```yaml
  - item_id: field_tonic
    quantity: 1
    chance_percent: 10
```

The realm uses the Forest Wolf's level, health, attack, and authored spawn
positions during combat. Defeating wolves advances the accepted wolf quest.
Each kill rolls the entries independently and adds successful drops to the killer’s inventory.

## Definitions and game state

Each YAML file contains one definition. Its `id` is permanent, human-readable
and written in `snake_case`. Its filename is the ID followed by `.yaml` or `.yml`.
The `name` is display text and may change. IDs are unique within each
top-level category. All item subdirectories share the same item ID space.
For example, the Forest Wolf monster and its loot table can both use
`forest_wolf` because their categories differ.

The server loads and validates static definitions in memory at startup.
PostgreSQL stores player identities, characters, saved positions, inventory quantities and quest progress.

## Content conventions

- Use `*_id` for one reference and `*_ids` for a list. The field identifies
  the target category. A map's `zone_id` assigns it to a zone. Each zone
  owns the gameplay rules shared by its maps.
- Maps own terrain, arrival points, transitions and monster spawn positions.
  Each NPC owns its placement through `map_id` and `position`. Monsters
  reference loot tables, and loot entries reference items. In a loot entry,
  `chance_percent` is the chance from 0 to 100 of dropping its `quantity`.
- Classes list starting items and available skills by ID. Health, damage,
  defense and healing values are whole points. The initial combat stats,
  starting equipment and potion drop chance are provisional.
- Each class has one talent tree in `talents/<class>.yaml` (`warrior`,
  `priest`, `mage`): three `paths` (up to 11 letters each) and up to fifteen
  talents, one per `path` (0-2) and `tier` (1-5). Tier 1 is the bottom of the
  ladder; a talent needs a rank in the talent below it on the same path.
  `bonuses` are per rank (one or two stats, see `server/world_data/schemas/talent.py`),
  `icon` picks one of the realm's boxed 8x8 icons, and names fit two lines of
  eleven letters. Heroes earn one point per level-up.

### Add a playable map

The live ROM starts heroes in **Training Grounds** (area 1). Its north gate
opens for each hero who turns in The Gate Trial to Drillmaster Vale, and so
does its east gate to the **Crafters' Yard** (area 18). The drawbridge ends at
a south gate with no transition, so bumping it shows GATE CLOSED.
The north gate leads into **Village Exterior** (area 3). The village road
runs north to **Finkeep Courtyard** (area 2), whose north side is the castle.
The courtyard's west and east gates lead to the **West Fields** (area 16) and
the **East Pasture** (area 17), and the gate in its northeast corner goes out
through the town wall to the **Castle Backlands** (area 14). The backlands
open wide onto **Forest Entrance** (area 4) in Wolf Forest to the west,
**Grobers Lake** (area 5) to the east and the **Old Mine Road** (area 15) to
the north, where the silver mine's mouth is still boarded shut.
The village's west gate leads to the **Graveyard** (area 6), where defeated
heroes rise as spirits and the Angel of Rest can return them to life. The
cartridge draws its inner walls as headstones, crosses and four statues. Its
north wall opens onto the West Fields. The village's east gate leads to the
**Village Market** (area 10), with a weapon smith and an armorer, and on to
the **Trainers Hall** (area 11), with the warrior, priest and mage trainers.
The market opens north onto the East Pasture and its south gate leads to the
Crafters' Yard.
The courtyard's north doors open into **Finkeep Castle** (areas 19-33): the
Gatehouse, Great Hall, Throne Room, Arcane Study, Workshop, Dining Hall,
Physician's Ward, Kitchen and Guardroom on the ground floor, and, up the
stairs from the Great Hall and the Guardroom, the Upper Gallery, the two
guard towers, the Royal Quarters, the Guest Rooms and the Barracks. Stairs in
the Kitchen lead down to the **castle cellars** (areas 34-37, zone
`castle_cellars`): Cellar Stairs, Larder, Grain Store (cellar rats) and Wine
Cellar. The Wine Cellar's iron door opens onto the **Haunted Cellar** (areas
38-49, zone `haunted_cellar`), an instance: twelve rooms in a ring, walked all
the way round, with the Crypt Keeper halfway and the Grey Lady at the end.
Her chamber's west door leads out into the Larder; the Larder's east door
does not open from its side. [The Finkeep layout](../docs/finkeep-layout.png) shows the
whole plan, including the castle rooms still to come.

The door under the bell in Village Exterior leads into
[The Copper Bell Inn](maps/copper_bell_inn.yaml) (area 12).
Its south door returns to the steps outside. The southeast stairs lead down
to the [Copper Bell Basement](maps/copper_bell_basement.yaml) (area 13).
The inn stays in the noncombat starting village. The basement has its own
[combat zone](zones/copper_bell_basement.yaml) and five one-hit
[Cellar Rats](monsters/cellar_rat.yaml). Each drops one copper and respawns
after 60 seconds once its home tile is free. The cartridge uses the same
GRAM card for rats in area 13 and wolves elsewhere.

The cartridge and dashboard
draw the inn over 24 village tiles, including the walkable step at (14, 4).
Keep the facade art aligned with the terrain when changing that footprint.

The north and west gates at Forest Entrance lead to **Pine Hollow** (area 7)
and **Briarwood** (area 8). West from Pine Hollow or north from Briarwood
leads to **Fenris Den** (area 9). Each of the four maps belongs to
`wolf_forest`, so wolf hunts progress throughout the loop.

Each quoted terrain row is 20 tiles wide. The 11 rows fit below the ROM's
status bar. Tile coordinates start at zero in the top left. Ground (`.`),
flagstone (`:`), and spawn markers (`S`, drawn as flagstone) are walkable.
Walls (`#`), trees (`T`), water (`~`), fountains (`F`), doors (`d`),
gates (`g`), and training dummies (`X`) block movement.
Run drawbridge tiles (`B`) south from a walkable bank. The Training Grounds
use two columns starting at an odd x coordinate so the rails face outward.
In daylight the deck is walkable. At night the south end rises and the
remaining tiles become water. Keep spawn points and NPCs off the deck.

All water tiles (`~`) are fishable, including water exposed by a raised bridge.
Maps default to the [Grobers Lake table](loot_tables/grobers_lake.yaml).
Set `fishing_loot_table_id` to stock a map with a different mix of fish.
Create a named table under `loot_tables/` with one entry per species, each
with quantity 1. The chances must total 100%. A successful cast draws exactly
one entry. Set the fish item's `rarity` to `poor`, `common`, `uncommon`, `rare`, `epic` or
`legendary` for its inventory color. The older `fishable_water` flag is ignored.
The server counts water tiles connected by shared edges, separately for
day and night. Grobers Lake's 53 tiles give the listed weights. For each
rarity step above poor, multiply the weight by the cube root of
`(connected water tiles / 53)`. Even a single water tile can yield a legendary fish.
Set `fishing_chance_percent` on the map for the base chance of a bite (0–100,
default 75). The loot table describes species odds after a bite. Bait and
the Fine Pole improve both the bite chance and the relative weight of rarer fish.

Use `fishing_spots` to give individual water tiles a better bite chance.
Coordinates start at zero in the top left and point to the water the hero
faces. Each spot must be unique and have a free bank directly north, south,
east or west. The ROM draws all water alike.

```yaml
fishing_chance_percent: 75
fishing_spots:
  - {at: {x: 6, y: 5}, bonus_percent: 10}
```

This Grobers Lake spot raises the base chance to 85%. Bonuses add 1–100
percentage points, with the total capped at 100% after bait and pole bonuses.
Spots leave species weights and skill gains unchanged.

A map can list open `edges`, `{north, south, east, west}` naming the
neighbouring map. Heroes walk off any walkable card of that edge and arrive at
the same spot along the neighbour's opposite edge, so a field can be open along
most of a side. The neighbour must name this map back on its opposite edge,
and the two edges must line up card for card: where one has a tree or wall on
the edge, so must the other.

A map can list up to two `woodcutters`, each `{stations: [{x, y}, ...]}` (two
or more walkable tiles, usually beside trees). A woodcutter chops for six
seconds at each station, then walks to the next at a card a second, round and
round. A wolf with no hero in reach goes after a woodcutter within four cards
and bites; the woodcutter flinches (red) but never dies. A `defeat` objective
can add `map_id` to count kills in one room only (A Village Request: two
wolves in Briarwood, where the woodcutters work).

A map can list up to four `signs`, each `{at: {x, y}, text: "Village"}`
(20 printable characters at most), on walkable tiles off gates and harvest
nodes. Put one beside a road that leads out of the room, naming the room it
leads to: walking over it shows the name in the message stack.

A map can list `harvest_nodes`, each `{at: {x, y}, kind: copper_node}` or
`kind: honeyweed`, on distinct walkable tiles off the gates. A monster with
`skinnable: true` leaves its body where it died for five minutes. Heroes stand
on a node or body and press a side button; until gathering professions exist,
the realm tells them which training they need.

Heroes must learn fishing from an NPC with `fishing_trainer: true` (**Learn
fishing**, 10 copper). A quest with `requirements: {trained: [fishing]}` is
offered only to heroes who have trained. Heroes carry a `fishing_rod` or the `fine_pole` to cast. An NPC with
`buys_fish: true` (**Sell fish**) pays each fish's `sell_price`; the
`fishmonger` role can also sell `wares`, such as the used rod.
Set `fishing_shop: true` on an NPC to sell packs of five Fishing Bait and
single Fine Poles. The item definitions set the price per purchase. To add
a cooking menu, list the resulting consumable IDs under `recipe_ids` on the
NPC. Each recipe uses one `ingredient_id` and grants one dish. The dish
defines its instant `heal_amount` and five-minute `will_bonus`. See
[Fisherman Reed](npcs/lake_fisherman.yaml) and [Perch Chowder](items/consumables/perch_chowder.yaml).

Start from [Forest Entrance](maps/forest_entrance.yaml). Set `zone_id` to an
existing [zone](zones/) and pick an unused integer `area_id` from 1 to 99 to
publish the map to the ROM and dashboard atlas. Area 1 is the starting room.
Saved positions use these numbers, so keep assigned numbers stable.
Omit `area_id` for a draft. Each published map needs an `S` tile.
When a hero needs a spawn, the server tries free cards nearest the center
of the spawn markers. Named `spawn_points` specify arrivals separately.

Each transition identifies one source tile (`at`), a destination map
(`to_map_id`), and a named arrival on that map (`to_spawn_id`). The ROM
previews a crossing when the hero bumps a linked door or gate. Link both
tiles for a two-tile gate, and give every ROM destination an `area_id`.
An unlinked door stays closed. To lock a transition per hero, set its
`required_quest_id` to the quest that opens it. Set it on both tiles of a double
gate. The return transition can be left unrestricted so existing heroes can
reach the trainer.

For a reachable round trip, edit both maps. In [Village Exterior](maps/village_exterior.yaml),
the north gate targets `forest_entrance` and its walkable `from_village` spawn.
In [Forest Entrance](maps/forest_entrance.yaml), the south gate targets
`village_exterior` and `from_forest`. Use the same pattern to connect a new
room to an existing route. After restarting, enter the new room, return
through its exit, and check the destinations on the dashboard atlas.
When changing a published route, update the expected connections in
[the realm tests](../server/test_realm.py) and the affected
[gate and arrival checks](../server/test_world_areas.py).

For a detached interior, place the entrance transition on a door inside
the parent map and give the room an exit back to the parent. The dashboard
keeps the outdoor gates aligned and draws a single line between the doors.
The Copper Bell Inn has separate arrivals for the front door (`from_village`),
Return Home (`home`) and stairs (`from_basement`). The basement uses the same
detached layout, with the inn as its parent. The cartridge draws the hearth,
planks and tables in area 12 and the crates, casks and piers in area 13.

### Place an NPC or monster

Use `role: innkeeper` on a numbered map with a walkable spawn named `home`.
See [Innkeeper Branst](npcs/innkeeper_branst.yaml). The realm supplies the
Home and Sell goods choices, followed by available or active quests such
as [Cellar Rats](quests/cellar_rats.yaml). Each hero saves one inn map ID across chapters.
Changing inns preserves the hero's 10-minute Return Home cooldown.

A quest giver names its first dialogue in `dialogue_id`. A vendor or trainer
needs no dialogue: set `role` to `weapon_vendor`, `armor_vendor` or `trainer`
(with `trainer_class`: `warrior`, `priest` or `mage`) and its menu offers
its services. Vendors show their `greeting` lines (up to three of 20
characters) until Lelia has coin. Trainers will teach new moves, and reset
talents for heroes of their class (free for now). See the
[Warrior Trainer](npcs/warrior_trainer.yaml). Instanced zones set `instance: true` beside
`combat_allowed` (see [haunted_cellar](zones/haunted_cellar.yaml)): each
party plays its own copy. Monsters for them can set `elite: true` (a threat
list and double XP), `boss: true` (four times the XP, a gold figure),
`role: caster` with `reach` (strikes from up to that many cards), `role: healer`
with `heal` and `heal_seconds`, `attack_seconds`, and a boss's `wail` with
`wail_seconds` (damage to every hero in the room). A spawn group's `pack: 1`
(up to 9) makes the room's spawns with that number fight together. See
[the Grey Lady](monsters/grey_lady.yaml). A townsperson with no
dialogue and no role just says its `greeting` (one page, up to three lines of
20 characters), like [King Aldric](npcs/king_aldric.yaml). A `spirit_healer` (the
[Angel of Rest](npcs/graveyard_angel.yaml)) offers **Return to life**, which
revives a spirit where it stands at half health; the cartridge lets spirits
speak to NPCs only in the Graveyard. The cartridge draws NPC figures
for the elder and warrior sprites only, so other sprites need new figure
codes first.

Set the NPC's `map_id` and `position` in [its definition](npcs/village_elder.yaml).
Use a walkable tile clear of other NPCs and named spawn points. Each NPC
occupies one solid card, including NPCs whose artwork is pending.
For monsters, add a `monster_spawns` entry to the map, specifying `monster_id`
and a list of walkable tile coordinates in `positions`. The map examples use
tile coordinates throughout, with `x` from 0–19 and `y` from 0–10.

NPCs, monsters, and classes reference shared artwork with a PNG path relative
to the world root, for example `sprite: assets/sprites/npcs/village_elder.png`.
Use the permanent sprite ID as the filename. The schema also accepts older
snake_case sprite IDs and `null` for pending artwork. Each cartridge sprite
is an 8×8 PNG with one opaque ink and a transparent background. The ROM build
converts each row to eight GRAM bits. The Elder appears at the NPC's tile in
Village Exterior and the wolves at the authored Forest Entrance spawn points.
Wolves return to their home tiles after defeat once the tile is free.
Monster definitions default to `respawn_seconds: 180`. The single
[Fenris](monsters/fenris.yaml) spawn uses 600 seconds. He shares the wolf
sprite, counts for Forest Wolf quests and rolls his [own loot table](loot_tables/fenris.yaml).
The ROM identifies him by name and color. Set `move_seconds` in quarter-second
increments to change the two-second movement interval. The lone Grobers Wolf
uses 1.75 seconds and the cartridge doubles its sprite size in area 5.
The Warrior class uses the Warrior silhouette in
the player's assigned color for both standing and movement. Reuse a supported
sprite path to place another figure with the same appearance. For a new
silhouette, follow the [cartridge artwork instructions](../client/README.md#add-or-update-sprite-artwork).

Emulator screenshots show the [Village Elder beside a Warrior](../docs/screenshots/village-elder.png)
and [three Forest Wolves at Forest Entrance](../docs/screenshots/forest-wolves.png).

### Quests and dialogue

An NPC's `quest_ids` lists the quests it offers. Its `dialogue_id` names
the first conversation. Use `additional_dialogue_ids` for more conversations.
Each dialogue file binds its text and choices to one `quest_id`. Give each
offered quest its own conversation. A turn-in NPC can also bind dialogue for
a quest that another NPC offers.
An NPC named in a `speak_to` objective also needs a conversation bound to that
quest. Put its dialogue ID in the NPC's bindings and write the words the hero
needs to hear in its `active.lines`. Only givers list the quest in `quest_ids`.
Write each dialogue line and choice label as a quoted string of at most 20
printable ASCII characters. Each line occupies one display row. The ROM shows
three lines per page and places the choices on the final offer page. Accepting
a quest saves it for that character and switches the NPC to the active text.

When one class needs different words, give the section `class_lines` keyed by
`warrior`, `priest` or `mage`. Heroes of that class see those lines instead of
`lines`; everyone else sees `lines`. [The Drillmaster's Trial](dialogue/gate_trial.yaml)
reminds warriors to stand beside a dummy and shows the four attack directions.

[The Wolf Problem](quests/wolf_problem.yaml) is a worked example. Its
`defeat` objective names the monster, a combat-enabled zone, and the
required count. The quest names its turn-in NPC and sets the reward to
250 copper (2s 50c) and 100 experience. The [Elder's dialogue](dialogue/village_elder.yaml)
supplies the `offer`, `active`, `turn_in`, and `completed` text for those stages.
Bash stands across the village road and offers [Bash's Wolf Hunt](quests/bash_wolf_hunt.yaml).
His quest also shows how to award items using `rewards.items`. Each entry names
an `item_id` and positive `quantity`.
When both quests are active, each Forest Wolf defeated in Wolf Forest counts
toward both goals. The Elder needs six kills and Bash needs eight.

After turning in The Mountain Expedition, a hero at level 5 or above can take
[Hunt for Fenris](quests/hunt_for_fenris.yaml) from Bash. Only Fenris counts.
Bash pays 500 XP, 2 silver and one pair of [Gray Pants](items/armor/gray_pants.yaml)
on turn-in.

| Objective | Example YAML | When the journal advances |
| --- | --- | --- |
| Break a training dummy | `{type: break_dummy, map_id: training_grounds, count: 1}` | The hero lands the final blow on a standing `X` tile on the named map. |
| Defeat | `{type: defeat, monster_id: forest_wolf, zone_id: wolf_forest, count: 6}` | The hero defeats the named monster in the named zone. |
| Speak to an NPC | `{type: speak_to, npc_id: bash}` | The hero reads the final active dialogue page for this quest at Bash. One conversation completes the objective. |
| Collect | `{type: collect, item_id: mud_minnow, count: 2, include_owned: true}` | Each new matching item acquired after acceptance counts, including fishing, loot and quest rewards. Set `include_owned: true` to also credit items in the bag at acceptance. The hero keeps the items, and spending them preserves progress. |
| Catch | `{type: catch, item_id: yellow_perch, count: 6}` | Each successful fishing cast that lands the named species after acceptance adds one. The hero keeps the fish. |
| Deliver | `{type: deliver, item_id: yellow_perch, count: 3}` | The journal uses the hero's current inventory, including items owned before acceptance. Spending or discarding items reduces readiness. |

| Practice | `{type: practice, action: open_bag}` | The hero does the named thing once after acceptance. The actions are listed in [`server/tutorial.py`](../server/tutorial.py). Spending a talent, learning a move and setting a Home also count if already done. |

[The Gate Trial](quests/gate_trial.yaml) uses a `break_dummy` and a `practice`
objective and the standard NPC turn-in. At 2/2, Vale shows a gold question mark. Turning in
the quest pays 50 copper and 20 XP and satisfies both north gate tiles'
`required_quest_id`. Emulator views show the
[barred gate after the kill](../docs/screenshots/training-gate-closed.png),
[Vale’s reward](../docs/screenshots/training-gate-reward.png), and the
[open gate after turn-in](../docs/screenshots/training-gate-open.png).

### New player lessons

Set `tutorial: true` on a quest that teaches the game. Its journal page then
repeats the giver's `active` lines, so the player can reread the instructions.
Each finished `practice` step shows `LESSON: n OF m DONE` at the lower left.
Players may never have tried an MMO: explain the idea before the button, and
avoid genre words such as "aggro" or "tank" without saying what they mean.

Vale's lessons run in order through `completed_quest_ids`:
[Welcome to Lelia](quests/training_basics.yaml), [Pack and Gear](quests/pack_and_gear.yaml),
The Gate Trial and Meet the Elder. `skips_tutorial: true` on
[Vale](npcs/drillmaster.yaml) adds **Skip training** between lessons. It marks
the tutorial quests that NPC gives as completed, without rewards. In the
village the Elder gives [Stronger Together](quests/stronger_together.yaml) and
[A Warm Bed](quests/a_warm_bed.yaml), and Innkeeper Branst gives
[Market Day](quests/market_day.yaml) and [New Tricks](quests/new_tricks.yaml).
No later quest should require a village lesson, so experienced players can
leave them alone.

Turning in the trial unlocks [Meet the Elder](quests/meet_the_elder.yaml)
at Vale. A quest with just one `speak_to` objective aimed at its turn-in NPC
completes on the final page of that conversation and pays its reward once.

For quests with only defeat or break-dummy objectives, `complete_on_defeat: true`
pays the reward and saves completion on the final qualifying blow.

[The Copper Bell](quests/copper_bell.yaml) follows The Miners' Return. The Elder
offers the quest and pays for Bash's answer. [Bash's conversation](dialogue/copper_bell_foundry.yaml)
supplies that answer. [A Minnow Census](quests/minnow_census.yaml) opens at Bash
after A Village Request. Bash counts up to two Mud Minnows already in the bag.
[Fisherman Reed](npcs/lake_fisherman.yaml) offers [Six Yellow Perch](quests/six_yellow_perch.yaml)
from level 1 on the lake's west bank. His quest uses the Yellow Perch in the
lake's fishing loot table. Reed offers another run after each paid turn-in.

After the first turn-in of Six Yellow Perch, Reed offers [Perch for the Village](quests/perch_for_the_village.yaml).
For a delivery, set a positive integer `count`, reference an existing `item_id`,
and bind dialogue for the quest on its `turn_in_npc_id`. The giver and recipient
may be different NPCs. The final reward page consumes all required quantities
and pays the hero in the same transaction. The hero keeps any surplus.

Set the top-level `repeatable: true` on a quest to enable this behavior.
The default is `false`. A hero who still meets the requirements can speak to
the giver again and accept a fresh journal entry. Each entry starts at zero
and can earn the full reward once. A previous turn-in continues to satisfy
other quests' prerequisites while the hero repeats or abandons a later run.

For example, [Bash](npcs/bash.yaml) has these bindings:

```yaml
dialogue_id: bash
additional_dialogue_ids: [copper_mines, mountain_expedition]
quest_ids: [bash_wolf_hunt, copper_mines, mountain_expedition]
```

His [Copper Mines conversation](dialogue/copper_mines.yaml) uses five offer
lines across two pages. Write the `active`, `turn_in`, and `completed` lines
in the same file. For an NPC with several conversations, rewards begin on a
separate page. Reopening the conversation selects a quest before awarding any reward.

#### Quest requirements

Set `requirements.min_level` to the minimum character level for a quest.
Use an unquoted YAML integer of 1 or higher. Omitting `requirements` or
writing `requirements: {}` gives the quest a minimum level of 1 and no
prerequisites. Unknown keys, an explicit `null`, and levels such as
`"3"`, `3.0`, or `true` fail validation.
The load error identifies the source file and the invalid field.

[The Copper Mines](quests/copper_mines.yaml) declares level 3 in its definition.

```yaml
id: copper_mines
name: The Copper Mines
description: Clear the forest road for a crew bound for the copper mines.
requirements:
  min_level: 3
objectives:
  - type: defeat
    monster_id: forest_wolf
    zone_id: wolf_forest
    count: 6
turn_in_npc_id: bash
rewards:
  copper: 250
  experience: 100
```

To add a follow-up, list the permanent quest IDs under
`requirements.completed_quest_ids`. The list defaults to empty. The hero must
meet the minimum level and collect the turn-in reward for **every** listed
quest. Prerequisites can come from different NPCs. Each ID must exist and
appear only once in the list. A quest cannot require itself or form a cycle.

For example, the Village Elder offers [The Miners' Return](quests/miners_return.yaml)
once a level 3 hero turns in The Copper Mines to Bash. A hero who turned it in
before the follow-up was added can take the quest as well.

```yaml
requirements:
  min_level: 3
  completed_quest_ids: [copper_mines]
```

The realm checks the active character's requirements at the start of a
conversation and again on acceptance. The NPC discusses the following in order.

1. A quest ready to turn in here.
2. An active quest with a conversation objective to finish here.
3. The highest-minimum-level quest among eligible offers and unfinished journal
   entries. At the same minimum level, an unfinished entry comes first.
4. A completed quest, or a short greeting if there is nothing to discuss.

When several quests apply, the cartridge offers a paged list in that order.
The map marker represents the first conversation on the list.

Ties use the NPC's dialogue order. Already accepted quests can still progress
and turn in if their requirements change. For a hero with an empty journal,
Bash offers his wolf hunt at levels 1–2, The Copper Mines at 3–4, and The
Mountain Expedition at 5 and up. The Elder offers The Wolf Problem first
at
level 1 once the lessons are done or left in the journal, A Village Request after it, and The Forgotten Ruins from level 5.

The cartridge draws a marker one map card above a quest NPC. Leave a visible
map card above their head, clear of another NPC and the top-row gauges. A gold
`!` means the selected conversation offers a quest. A gray `?` means work
remains. A gold `?` marks the NPC who can pay the reward. After turn-in the
marker reflects the next conversation. These markers follow each hero's own
journal. When a level gain or a turn-in satisfies the last requirement for a
new quest, a brief HUD notice names the giver.

## Validating a definition

The Pydantic models validate one definition at a time. The server package
name `world_data` keeps these models independent of the live realm's
`server/world.py`. See the [schema package](../server/world_data/schemas/).

Use the model for the file's category. For example, `WeaponDefinition`,
`ArmorDefinition`, and `ConsumableDefinition` correspond to the three
populated item directories. The directory determines the item type.
All money in world files is copper (100 copper = 1 silver, 100 silver = 1
gold). An optional `price` is what a vendor or the fishing shop charges. Set
`sell_price` to the copper an innkeeper pays per unit. Omit it to keep an item
out of the sale menu. The Fine Pole and quest items cannot have a
`sell_price`. A consumable restores `heal_amount` health, `energy_amount`
energy or both (at least one is required). A loot table's `copper_min` and
`copper_max` set the coin every kill drops; its `entries` are optional extra
items. A vendor NPC (`role: weapon_vendor`, `armor_vendor` or `potion_vendor`)
lists the item IDs it sells under `wares`; each needs a positive `price`. The realm also reserves units due for active deliveries.
Loot chances may include fractional percentages
from 0 through 100, inclusive.

Each model accepts its declared fields and checks their types. Names and
descriptions must contain text when supplied. IDs start with a lowercase
ASCII letter and use lowercase letters, digits and single underscores
between words. Quest objectives support `break_dummy`, `defeat`,
`speak_to`, `collect`, `catch`, `deliver` and `practice`. Counts and
quantities must be positive. Map validation checks the dimensions, terrain
symbols and walkability of local placements. Two transitions cannot start
on the same tile, and each monster spawn position must be distinct.

Validated definitions and their nested models are frozen. Sequences become
tuples and the map's named spawn points support read-only lookup. The schemas
check ID spelling. The world validator checks those IDs against the registry.

## Loading world content

`WorldLoader(world_path).load()` reads the directory and returns a fresh
`LoadedContent` snapshot. The default path is this repository's `world/`.
Relative paths start at the repository root. Pass an absolute path to load
content from another checkout or a temporary directory.

Run this example from the repository root to print each NPC and its source.

```sh
server/.venv/bin/python - <<'PY'
from server.world_data.loader import WorldLoader

content = WorldLoader("world").load()
for source, npc in content.npcs.items():
    print(npc.name, source)
PY
```

The snapshot exposes `zones`, `maps`, `npcs`, `quests`, `dialogue`, `monsters`,
`items`, `classes`, `skills`, `talents`, and `loot_tables`. Each is a read-only mapping
from absolute source path to a validated definition, ordered by source path.
Use `.values()` to iterate over the models. Two files with the same content
ID remain separate entries.

The loader discovers YAML recursively. For items, the first directory below
`items/` selects the schema. Weapons, armor, and consumables have specialized
models. Accessories, materials, and quest items use the shared `ItemDefinition`.
Nested folders can organize files within any supported category.

The world root must exist. Category directories may be absent or empty.
Discovery ignores README files, `.gitkeep`, and other non-YAML files, and
follows the ordinary directory tree without traversing directory symlinks.
YAML files in unsupported locations, including reserved directories such as
`shops/`, produce an error.

Each file must contain one YAML mapping with unique keys. A parsing, schema,
or filesystem error aborts the load and raises `WorldLoadError`. Its `path`
identifies the failing file or directory. YAML syntax and duplicate-key errors
include the line and column when the parser provides them. Schema errors
identify the invalid fields. Cross-file references are preserved as IDs.

## Looking up definitions by ID

`WorldRegistry(content)` indexes the loader's snapshot in memory. It exposes
the same ten category names as `LoadedContent`. Each category is a read-only
mapping from permanent ID to the original typed definition. Nested fields
retain the schemas' immutability.

Run this example from the repository root.

```sh
server/.venv/bin/python - <<'PY'
from server.world_data.loader import WorldLoader
from server.world_data.registry import WorldRegistry

content = WorldLoader().load()
world = WorldRegistry(content)
print(world.npcs["village_elder"].name)
print(world.quests["wolf_problem"].name)
print(world.monsters["forest_wolf"].name)
print(world.items["iron_sword"].name)
print(dict(world.counts))
PY
```

Subscript lookup raises `KeyError` for a missing ID. Use
`world.items.get("unknown_item")` for an optional lookup. Iterate with
`world.npcs.values()` in loader order or use `len(world.npcs)` for the size
of a category. The read-only `world.counts` mapping includes empty categories
with a count of zero. For diagnostics, `world.sources["items"]["iron_sword"]`
returns the source path captured during loading.

A duplicate ID within a category raises `DuplicateWorldIdError` during
construction. The error identifies the category, ID, and both source paths.
All item subcategories share the `items` index. Separate categories can reuse
an ID, as the monster and loot table do with `forest_wolf`. Each registry
has independent indexes. Construction and lookups use only the loaded
snapshot and leave cross-file references as IDs.

## Validating world relationships

With the [server dependencies](../server/README.md#start-it) installed,
run this from the repository root. It checks the authored world and compiles
the numbered maps just as the realm does at startup. It runs offline.

```sh
PYTHONPATH=server server/.venv/bin/python - <<'PY'
from world import build_areas
from world_data.initialization import initialize_world

world = initialize_world("world")
areas = build_areas(world)
print(f"Validated {sum(world.counts.values())} definitions and {len(areas)} playable maps.")
PY
```

`initialize_world()` loads the files, indexes IDs, and calls
`WorldValidator(world).validate()`. The validator uses the in-memory registry and returns
`None` on success. It checks the following relationships.

| Definition | Checks |
| --- | --- |
| Map | The owning zone, each destination map, the named arrival on that destination, and every monster named in a spawn group exist. |
| NPC | Check the map, walkable placement, and all referenced quests and dialogues. Each dialogue concerns a distinct quest the NPC offers, receives for turn-in, or participates in as a conversation target. |
| Dialogue | The conversation's bound quest exists. |
| Quest | Prerequisite chains are acyclic. All referenced quests, NPCs, items and monsters exist. Defeat objectives require a combat zone, and conversation targets need dialogue for the quest. |
| Monster | Its loot table exists. |
| Character class | All starting items and available skills exist. |
| Loot table | Each entry names an existing item. |

Map ownership comes from `map.zone_id`. Coordinate bounds and local spawn
placement are already enforced when the loader validates individual files.
The current schemas express quest rewards as copper, experience and optional items.

On failure, `WorldValidationError.issues` is a tuple of issues, each with
`category`, `definition_id`, `source`, `field`, and `message`. Printing the
exception groups issues by definition in category and ID order. Indexed field
paths identify the exact list entry. A missing transition destination, for
example, produces an error on `to_map_id`. Its arrival can be checked once
the destination exists.

Run the world tests from the repository root.

```sh
server/.venv/bin/python -m unittest discover -s server -p 'test_world_*.py'
```

## Directory guide

| Directory | Purpose |
| --- | --- |
| `zones/` | Logical regions with shared gameplay rules. One zone may contain multiple maps. See [Wolf Forest](zones/wolf_forest.yaml). |
| `maps/` | Playable layouts with terrain, spawn points, and gates. See [Forest Entrance](maps/forest_entrance.yaml). |
| `assets/sprites/` | Shared PNG artwork grouped under `npcs/`, `monsters/`, and `classes/`. |
| `npcs/` | NPC placements, dialogues, and quests. See the [Village Elder](npcs/village_elder.yaml). |
| `quests/` | Level and completed-quest requirements, objectives, turn-in NPCs, and rewards. See [The Miners' Return](quests/miners_return.yaml). |
| `dialogue/` | Conversation text and choices. See the [Elder's dialogue](dialogue/village_elder.yaml). |
| `monsters/` | Enemy stats, sprites, and loot table references. See the [Forest Wolf](monsters/forest_wolf.yaml). |
| `items/` | Item definitions grouped by the categories below. |
| `items/weapons/` | Weapons with an attack value. See the [Iron Sword](items/weapons/iron_sword.yaml). Weapons and armor also take `level`, `durability` and stat `bonuses`. Every item takes a 16x16 `icon` (16 rows of 16 `#` or `.`) drawn in its rarity color on the Gear page and in the bag. |
| `items/armor/` | Armor with a defense value and a `slot` (head, chest, legs, feet, hands or neck). See [Leather Armor](items/armor/leather_armor.yaml). |
| `items/accessories/` | Equippable accessories such as rings and amulets. |
| `items/consumables/` | Consumables with a healing amount. See the [Health Potion](items/consumables/health_potion.yaml). |
| `items/materials/` | Resources used as crafting ingredients. |
| `items/quest_items/` | Items associated with quest objectives. |
| `classes/` | Class health, artwork, starting items, and skills. See the [Warrior](classes/warrior.yaml). |
| `skills/` | Skill definitions. See [Power Strike](skills/power_strike.yaml). |
| `talents/` | One talent tree per class. See the [Warrior tree](talents/warrior.yaml). |
| `spells/` | Reserved for future spell definitions. |
| `loot_tables/` | Possible item drops, quantities, and percentage chances. See the [wolf loot table](loot_tables/forest_wolf.yaml). |
| `shops/` | Reserved for future shop definitions. |
| `crafting/` | Reserved for future recipes. |
