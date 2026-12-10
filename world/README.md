# World content

`world/` is the home for Paralellia’s data-driven world definitions. YAML
is the primary format. Keeping these files alongside `server/` and
`client/` lets authors edit world content independently of server logic and
client implementation. The ROM fetches its playable maps from the server,
which builds them from these definitions at startup.

## Definitions and game state

Each YAML file contains one definition. Its `id` is permanent, human-readable
and written in `snake_case`. Its filename is the ID followed by `.yaml` or `.yml`.
The `name` is display text and may change. IDs are unique within each
top-level category. All item subdirectories share the same item ID space.
For example, the Forest Wolf monster and its loot table can both use
`forest_wolf` because their categories differ.

The server loads and validates static definitions in memory at startup. A database
will store dynamic game state, including each player's progression, inventory,
and quest progress. For example, an item definition belongs in `items/`,
while the quantity a player owns belongs in the database.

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

### Maps and sprites

The live ROM starts heroes in **Training Grounds** (area 1). Its north gate
leads to **Finkeep Courtyard** (area 2). Walk around the fountain and
through the north doors to reach **Village Exterior** (area 3). Follow
the village road north to **Forest Entrance** (area 4) in Wolf Forest.
Each south gate takes the hero back to the preceding room.

Each quoted terrain row is 20 tiles wide. The 11 rows fit below the ROM's
status bar. Tile coordinates start at zero in the top left. Ground (`.`),
flagstone (`:`), and spawn markers (`S`, drawn as flagstone) are walkable.
Walls (`#`), trees (`T`), water (`~`), fountains (`F`), doors (`d`),
gates (`g`), and training dummies (`X`) block movement.

Assign a permanent integer `area_id` from 1 to 99 to publish a map to the
ROM. Saved positions use these numbers, so keep assigned numbers stable.
Leave the field out for a draft. Each published map needs an `S` tile.
When a hero needs a spawn, the server tries free cards nearest the center
of the spawn markers. Named `spawn_points` specify arrivals separately.

Each transition identifies one source tile (`at`), a destination map
(`to_map_id`), and a named arrival on that map (`to_spawn_id`). The ROM
previews a crossing when the hero bumps a linked door or gate. Link both
tiles for a two-tile gate, and give every ROM destination an `area_id`.
An unlinked door stays closed. The village and forest use placeholder
layouts. A monster spawn marks a possible placement for one monster.

NPCs, monsters, and classes reference shared artwork with a PNG path relative
to the world root, for example `sprite: assets/sprites/npcs/village_elder.png`.
Use the permanent sprite ID as the filename. The schema also accepts older
snake_case sprite IDs and `null` for pending artwork. Each cartridge sprite
is an 8×8 PNG with one opaque ink and a transparent background. The ROM build
converts each row to eight GRAM bits. The Elder appears at the NPC's tile in
Village Exterior and the wolves at the authored Forest Entrance spawn points.
These are stationary figures. The Paladin uses the Warrior silhouette in
the player's assigned color for both standing and movement.

Emulator screenshots show the [Village Elder beside a Paladin](../docs/screenshots/village-elder.png)
and [three Forest Wolves at Forest Entrance](../docs/screenshots/forest-wolves.png).

Restart the realm after editing YAML. The ROM fetches the updated layout
on re-entry and the dashboard atlas lists the current playable areas.

### Quests and dialogue

An NPC's `quest_ids` lists the quests it offers. Its `dialogue_id` selects
the conversation, whose `quest_id` binds the text and choices to that quest.
Write each dialogue line and choice label as a quoted string of at most 20
printable ASCII characters. Each line occupies one display row.

For *The Wolf Problem*, speaking to the Elder presents the `offer` and its
accept and decline choices. Accepting starts the objective. The `active`
lines serve as a reminder while hunting. After three Forest Wolves are
defeated in Wolf Forest, returning to the quest's `turn_in_npc_id` gives
the `turn_in` lines and awards the quest's 50 gold and 100 experience.
Later visits use the `completed` lines. These sections are dialogue for
each stage. Acceptance, kill counts and reward collection are per-player
state for the future database.

## Validating a definition

The Pydantic models validate one definition at a time. The server package
name `world_data` keeps these models independent of the live realm's
`server/world.py`. See the [schema package](../server/world_data/schemas/).

Use the model for the file's category. For example, `WeaponDefinition`,
`ArmorDefinition`, and `ConsumableDefinition` correspond to the three
populated item directories. The directory determines the item type.
An optional `price` is a nonnegative whole amount in gold. Omit it when
an item has no listed price. Loot chances may include fractional percentages
from 0 through 100, inclusive.

Each model accepts its declared fields and checks their types. Names and
descriptions must contain text when supplied. IDs start with a lowercase
ASCII letter and use lowercase letters, digits and single underscores
between words. The current quest objective type is `defeat`. Counts and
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
`items`, `classes`, `skills`, and `loot_tables`. Each is a read-only mapping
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

Run this example from the repository root to validate the authored world.

```sh
server/.venv/bin/python - <<'PY'
from server.world_data.loader import WorldLoader
from server.world_data.registry import WorldRegistry
from server.world_data.validator import WorldValidator

world = WorldRegistry(WorldLoader().load())
WorldValidator(world).validate()
print(f"Validated {sum(world.counts.values())} definitions.")
PY
```

`validate()` works entirely against the in-memory registry and returns
`None` on success. It checks the following relationships.

| Definition | Checks |
| --- | --- |
| Map | The owning zone, each destination map, the named arrival on that destination, and every monster named in a spawn group exist. |
| NPC | The assigned map, dialogue, and offered quests exist. The NPC occupies a walkable tile. Its dialogue concerns a quest the NPC offers or receives for turn-in. |
| Dialogue | The conversation's bound quest exists. |
| Quest | The turn-in NPC exists. Each defeat objective names an existing monster and a zone that allows combat. The giver and turn-in NPC may differ. |
| Monster | Its loot table exists. |
| Character class | All starting items and available skills exist. |
| Loot table | Each entry names an existing item. |

Map ownership comes from `map.zone_id`. Coordinate bounds and local spawn
placement are already enforced when the loader validates individual files.
The current schemas express quest rewards as gold and experience. Quest and
skill prerequisites, skill ranks, direct zone connections, and item
restrictions have no fields in this format, so prerequisite cycles and rank
limits cannot occur in a registered definition.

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
| `zones/` | Logical regions with shared gameplay rules. One zone may contain multiple maps. |
| `maps/` | Physical playable environments, including terrain, collision data, spawn points, and transitions between maps. |
| `assets/sprites/` | Shared PNG artwork grouped under `npcs/`, `monsters/`, and `classes/`. |
| `npcs/` | Non-player character definitions. |
| `quests/` | Quest definitions, including objectives and rewards. |
| `dialogue/` | Conversation text and dialogue choices. |
| `monsters/` | Monster definitions, including their base attributes. |
| `items/` | Item definitions grouped by the categories below. |
| `items/weapons/` | Weapons characters can wield. |
| `items/armor/` | Protective equipment characters can wear. |
| `items/accessories/` | Equippable accessories such as rings and amulets. |
| `items/consumables/` | Items used up by an action, such as drinking a potion. |
| `items/materials/` | Resources used as crafting ingredients. |
| `items/quest_items/` | Items associated with quest objectives. |
| `classes/` | Playable character classes and their defining traits. |
| `skills/` | Skills characters can learn or use. |
| `spells/` | Spell definitions and their effects. |
| `loot_tables/` | Groups of possible item drops and their relative chances. |
| `shops/` | Shop definitions, including the goods each shop offers. |
| `crafting/` | Recipes describing ingredients and the items they produce. |
