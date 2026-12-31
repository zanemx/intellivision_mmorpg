"""Room combat, serialized with movement by the realm's room_presence lock."""
from collections import deque
from dataclasses import dataclass
import random

from instances import store_key
import moves
from inventory import MEAL_DURATION_MS, grant_item, grant_loot, remove_from_stack
from quest_progress import credit_defeat, credit_objective
import tutorial
from world import CARD, COMBAT_MONSTER_IDS
from world_data.schemas.map import WALKABLE

DIRECTIONS = ((0, -1), (0, 1), (-1, 0), (1, 0))
STEP = 0.5
BODY_SECONDS = 300
CASTERS = (1, 2)  # priests and mages spend energy on every spell
ENERGY_REST_MS = 5000  # counted as combat for energy after the hero's last attack
COMBAT_ENERGY_PERCENT = 25  # energy comes back this fast in combat
CASTER_MELEE = (1, 2)  # a caster out of energy strikes a touching enemy for 1-2
SPELL_ENERGY = 10  # a skinnable wolf's body lies this long
WARRIOR_ENERGY = 5  # a warrior's strike; special moves will cost more
HERE = 9  # direction: act on the hero's own card (harvest a node or a body)
DUMMY_HEALTH = 6
DUMMY_RESPAWN_SECONDS = 15
FISHING_LEVEL_CHANCE = 0.20
FISHING_COOLDOWN = 3.0
FISH_CAUGHT = 5  # The unused result between attack distances and confirmed hits.
FULL_HEALTH = 100
DAMAGE = 2           # each hit; an ice bolt does half and freezes its wolf
ICE_DAMAGE = 1
FREEZE_SECONDS = 2
HOLY_HEAL = (3, 4)   # a holy priest's bolt heals 3 or 4
HOLY_DAMAGE = (HOLY_HEAL[1] + 3) // 4  # a heal hitting an enemy does 25% of it, rounded up (1)
HEALTH_RECOVERY_PERCENT = 30  # At 100%, each point of Will gives 1 HP per 10 seconds.
BAIT_BONUS = 10
POLE_BONUS = 5
REFERENCE_WATER_TILES = 53  # The authored species weights describe Grobers Lake.
WARRIOR_THREAT = 3   # a warrior's hit counts three times on an elite's threat list
HEAL_THREAT_PERCENT = 50  # healing an ally draws this share of it as threat
THREAT_SWITCH_PERCENT = 110  # an elite changes target only to someone this far ahead
HEAL_BELOW_PERCENT = 70  # a healer mends a pack-mate below this share of its health
ELITE_XP, BOSS_XP = 2, 4  # kill XP multipliers
BLEED_EVERY = 3.0   # a bleed (Rend) or a Renew ticks this often
JUMPED = 10         # result 10 + n: a Charge or Blink moved the hero n cards the way it faces
AROUND = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy)


def fishing_weights(world, entries, upgrades, water_tiles):
    # Keep the catch odds independent of the cartridge's color codes.
    multipliers = {"common": 1.1, "uncommon": 1.1, "rare": 1.5, "epic": 1.75, "legendary": 2}
    # Rare is three ranks above poor. Its relative weight scales directly
    # with the size of the water body. Higher ranks scale more steeply.
    per_rank = (water_tiles / REFERENCE_WATER_TILES) ** (1 / 3)
    weights = []
    for entry in entries:
        item = world.items[entry.item_id]
        size_factor = per_rank ** max(0, item.rarity_rank - 1)
        weights.append(entry.chance_percent * size_factor * multipliers.get(item.rarity, 1) ** upgrades)
    return weights


@dataclass
class Wolf:
    home: tuple[int, int]
    pos: tuple[int, int]
    health: int
    target: int | None
    next_step: float
    next_bite: float
    deaths: int = 0
    next_move: float = 0
    monster_id: str = "forest_wolf"
    body: tuple[int, int] | None = None  # where a skinnable wolf's body lies
    body_until: float = 0
    came_from: tuple[int, int] | None = None  # this request's last step, not saved
    threat: dict = None  # elites: character id -> threat
    next_cast: float = 0  # a healer's next heal or a boss's next wail
    pack: int | None = None
    slow_until: float = 0   # Frost Bolt: each step takes twice as long
    hold_until: float = 0   # Polymorph, Shackle Undead: still until then, or until hit
    bleed_until: float = 0  # Rend: one damage every BLEED_EVERY seconds until then
    bleed_next: float = 0
    bleed_by: int | None = None

    def __post_init__(self):
        if self.threat is None:
            self.threat = {}


def parse_threat(text):
    return {int(cid): int(value) for cid, value in (pair.split(":") for pair in text.split(",") if pair)}


def format_threat(threat):
    return ",".join(f"{cid}:{value}" for cid, value in sorted(threat.items()) if value > 0)


@dataclass
class Hero:
    pos: tuple[int, int]
    level: int
    health: int
    player: int
    shield: int = 0  # Power Word: Shield soaks this much damage first


def kill_experience(hero_level, monster_level):
    difference = monster_level - hero_level
    percent = 100 + (5 * min(4, difference) if difference >= 0 else 20 * difference)
    return (45 + 5 * monster_level) * max(0, percent) // 100


def paths(start, floor, blocked):
    """Distance and first step along each shortest four-way path."""
    routes = {start: (0, start)}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        distance, first = routes[cell]
        for dx, dy in DIRECTIONS:
            dest = (cell[0] + dx, cell[1] + dy)
            if dest in floor and dest not in blocked and dest not in routes:
                routes[dest] = distance + 1, dest if distance == 0 else first
                queue.append(dest)
    return routes


def route(start, goal, floor):
    """The cards of a shortest four-way walk from start to goal (both included)."""
    came = {start: None}
    queue = deque([start])
    while queue and goal not in came:
        cell = queue.popleft()
        for dx, dy in DIRECTIONS:
            dest = (cell[0] + dx, cell[1] + dy)
            if dest in floor and dest not in came:
                came[dest] = cell
                queue.append(dest)
    if goal not in came:
        return [start]
    walk = [goal]
    while walk[-1] != start:
        walk.append(came[walk[-1]])
    return walk[::-1]


WOODCUTTER_CHOP = 6.0  # seconds chopping at each station
WOODCUTTER_STEP = 1.0  # seconds per card walking between them
WOODCUTTER_REACH = 4   # a free wolf goes after a woodcutter this close
WOODCUTTER_HURT = 0.6  # seconds a bite shows on the woodcutter


def radius(hero_level, wolf_level):
    return max(0, min(5, 3 + wolf_level - hero_level))


def recover_meter(value, fraction, elapsed_ms, points_per_ten_seconds):
    """Keep sub-point progress exact regardless of how often the ROM polls."""
    if points_per_ten_seconds <= 0 or value >= 100:
        return min(value, 100), 0
    total = fraction + max(0, elapsed_ms) * points_per_ten_seconds
    gained, remainder = divmod(total, 10000)
    value = min(100, value + gained)
    return value, remainder if value < 100 else 0


def recover_health(health, fraction, start_ms, now_ms, will, meal_will, meal_until):
    # Scale the clock endpoints, not each poll's duration. Adjacent intervals
    # then add up exactly and saved fractions still mean 1/10,000 of an HP.
    def health_clock(ms):
        return ms * HEALTH_RECOVERY_PERCENT // 100

    # A delayed poll or logout can straddle the start or end of a meal.
    bonus_ms = health_clock(min(now_ms, meal_until)) - health_clock(max(start_ms, meal_until - MEAL_DURATION_MS))
    if bonus_ms > 0 and meal_will:
        health, fraction = recover_meter(health, fraction, bonus_ms, meal_will)
    return recover_meter(health, fraction, health_clock(now_ms) - health_clock(start_ms), will)


class Forest:
    def __init__(self, db, world, area, area_id, now, chapter=1, instance=0):
        self.healed = None  # who a holy bolt healed this turn (see attack)
        self.leveled = None  # who a kill just raised a level (see attack)
        self.db = db
        self.chapter = chapter
        # Each chapter, and each party's copy of an instance, keeps its own
        # wolves and dummies under its own room key (instances.store_key).
        self.store = store_key(area_id, chapter, instance)
        self.instance = instance if area.instance_zone else None
        self.world = world
        self.room = world.maps[area.map_id]
        self.area_id = area_id
        self.wolves = []
        self.dummy_tiles = area.dummy_tiles
        self.fishing_bonuses = area.fishing_bonuses
        self.water_sizes = area.layout.water_sizes
        self.quests_to_complete = []
        self.heroes = {}
        self.bystanders = set()
        self.defeated_players = set()
        self.floor = {(x, y) for y, row in enumerate(area.layout.rows) for x, tile in enumerate(row)
                      if tile in WALKABLE and (x, y) not in area.npcs}
        homes = {(pos.x, pos.y): group.monster_id for group in self.room.monster_spawns
                 if group.monster_id in COMBAT_MONSTER_IDS for pos in group.positions}
        packs = {(pos.x, pos.y): group.pack for group in self.room.monster_spawns for pos in group.positions}
        if not homes or not world.zones[self.room.zone_id].rules.combat_allowed:
            return
        saved, effects = {}, {}
        for (hx, hy, x, y, hp, target, step, bite, deaths, move, bx, by, until, threat, cast,
             slow, hold, bleed, bleed_next, bleed_by) in db.execute("""
                     SELECT home_x,home_y,x,y,health,target,next_step,next_bite,death_count,next_move,
                            body_x,body_y,body_until,threat,next_cast,
                            slow_until,hold_until,bleed_until,bleed_next,bleed_by
                     FROM forest_wolves WHERE area_id=%s""", (self.store,)):
            saved[(hx, hy)] = ((x, y), hp, target, step, bite, deaths, move,
                               (bx, by) if bx is not None else None, until or 0, threat, cast)
            effects[(hx, hy)] = dict(slow_until=slow, hold_until=hold, bleed_until=bleed,
                                     bleed_next=bleed_next, bleed_by=bleed_by)
        for home, monster_id in homes.items():
            state = saved.get(home, (home, world.monsters[monster_id].max_health, None, now, 0))
            body, until = state[7:9] if len(state) > 7 else (None, 0)
            threat, cast = (parse_threat(state[9]), state[10]) if len(state) > 9 else ({}, 0)
            self.wolves.append(Wolf(home, *state[:7], monster_id=monster_id, body=body, body_until=until,
                                    threat=threat, next_cast=cast, pack=packs.get(home), **effects.get(home, {})))
        for cid, x, y, level, hp, player, active, shield in db.execute("""
            SELECT c.character_id,p.x,p.y,LEAST(c.level, c.chapter * 10),c.health,c.player_id,r.combat,c.shield
            FROM characters c JOIN player_positions p USING (player_id)
            JOIN room_presence r USING (player_id)
            WHERE p.area_id=%s AND c.active AND c.corpse_area IS NULL AND c.chapter=%s
                  AND (%s::int IS NULL OR c.instance_id = %s)
        """, (area_id, chapter, self.instance, self.instance)):
            tile = x // CARD, y // CARD
            if active:
                self.heroes[cid] = Hero(tile, level, hp, player, shield)
            else:
                self.bystanders.add(tile)

    def occupied(self):
        return {w.pos for w in self.wolves if w.health > 0}

    def woodcutter_cells(self, now):
        """Where each woodcutter is: chopping at a station, then walking to the
        next one. Worked out from the clock, so every hero sees the same."""
        cells = []
        for index, woodcutter in enumerate(self.room.woodcutters):
            stations = [(pos.x, pos.y) for pos in woodcutter.stations]
            legs = [route(a, b, self.floor | {a, b}) for a, b in zip(stations, stations[1:] + stations[:1])]
            cycle = sum(WOODCUTTER_CHOP + (len(leg) - 1) * WOODCUTTER_STEP for leg in legs)
            t = (now + index * 7.3) % cycle
            for leg in legs:
                if t < WOODCUTTER_CHOP:
                    cells.append(leg[0])
                    break
                t -= WOODCUTTER_CHOP
                walk = (len(leg) - 1) * WOODCUTTER_STEP
                if t < walk:
                    cells.append(leg[int(t / WOODCUTTER_STEP)])
                    break
                t -= walk
            else:
                cells.append(stations[0])
        return cells

    def woodcutter_hurt(self, index, cell, now):
        """A wolf beside this woodcutter bit within the last WOODCUTTER_HURT seconds."""
        return any(w.health and w.target == -(index + 1)
                   and abs(w.pos[0] - cell[0]) + abs(w.pos[1] - cell[1]) <= 1
                   and now - (w.next_bite - 1) < WOODCUTTER_HURT for w in self.wolves)

    def add_threat(self, wolf, cid, amount):
        """An elite (and its pack) remembers who hurt it; others just turn on them."""
        if not self.world.monsters[wolf.monster_id].elite:
            wolf.target = wolf.target or cid
            return
        wolf.threat[cid] = wolf.threat.get(cid, 0) + amount
        if wolf.target not in self.heroes:
            wolf.target = cid
        for mate in self.pack_of(wolf):
            if mate.health and cid not in mate.threat:
                mate.threat[cid] = 1
                if mate.target not in self.heroes:
                    mate.target = cid

    def pack_of(self, wolf):
        return [w for w in self.wolves if w is not wolf and wolf.pack is not None and w.pack == wolf.pack]

    def acquire(self, wolf, routes, now=0):
        if self.world.monsters[wolf.monster_id].elite:
            present = {cid: value for cid, value in wolf.threat.items() if cid in self.heroes}
            if present:
                top = max(present, key=lambda cid: (present[cid], -cid))
                current = present.get(wolf.target, 0)
                if wolf.target not in present or present[top] * 100 > current * THREAT_SWITCH_PERCENT:
                    wolf.target = top
                return
        if wolf.target in self.heroes:
            return
        candidates = []
        for cid, hero in self.heroes.items():
            reach = radius(hero.level, self.world.monsters[wolf.monster_id].level)
            route = routes.get(hero.pos)
            if reach and route and route[0] <= reach:
                candidates.append((route[0], cid))
        if not candidates and self.room.woodcutters:
            # With no hero in reach, a wolf goes after a nearby woodcutter (a
            # negative target), who can be hurt but never dies.
            for index, cell in enumerate(self.woodcutter_cells(now)):
                around = [routes[c][0] for c in ((cell[0] + dx, cell[1] + dy) for dx, dy in DIRECTIONS) if c in routes]
                if cell == wolf.pos or (around and min(around) + 1 <= WOODCUTTER_REACH):
                    candidates.append((min(around, default=0) + 1, -(index + 1)))
        wolf.target = min(candidates)[1] if candidates else None
        if wolf.target is not None and wolf.target > 0 and self.world.monsters[wolf.monster_id].elite:
            self.add_threat(wolf, wolf.target, 1)  # noticed: the pack comes too

    def advance(self, now):
        # Active presence expires in ten seconds. Never replay an offline backlog.
        for wolf in self.wolves:
            if wolf.target not in self.heroes:
                wolf.target = None
            if not self.heroes and not self.bystanders and wolf.health:
                wolf.pos = wolf.home
                wolf.next_step = now
                if self.world.monsters[wolf.monster_id].elite:  # an empty room resets the fight
                    wolf.health, wolf.threat = self.world.monsters[wolf.monster_id].max_health, {}
            wolf.next_step = max(wolf.next_step, now - 10)
            self.bleed(wolf, now)
        while self.wolves:
            wolf = min(self.wolves, key=lambda w: w.next_step)
            tick = wolf.next_step
            if tick > now:
                break
            spec = self.world.monsters[wolf.monster_id]
            # Keep ordinary wolves on half-second ticks. A 1.75s stride
            # needs quarter-second ticks or it rounds up to two seconds.
            wolf.next_step += 0.25 if spec.move_seconds % STEP else STEP
            occupied = self.occupied() - {wolf.pos} if wolf.health else self.occupied()
            if not wolf.health:
                solid = occupied | self.bystanders | {h.pos for h in self.heroes.values()}
                if wolf.home not in solid:
                    wolf.pos, wolf.health = wolf.home, spec.max_health
                continue
            if tick < wolf.hold_until:
                continue  # a sheep or a shackled ghost does nothing
            routes = paths(wolf.pos, self.floor, set())
            self.acquire(wolf, routes, tick)
            hero = self.heroes.get(wolf.target)
            if hero and spec.heal and tick >= wolf.next_cast and self.mend(wolf, spec, routes):
                wolf.next_cast = tick + spec.heal_seconds
                continue
            if hero and spec.wail and tick >= wolf.next_cast:
                wolf.next_cast = tick + spec.wail_seconds
                for cid in list(self.heroes):
                    self.hurt(cid, spec.wail)
                hero = self.heroes.get(wolf.target)
            if hero and hero.pos in routes and routes[hero.pos][0] <= spec.reach:
                if tick >= wolf.next_bite:
                    wolf.next_bite = tick + spec.attack_seconds
                    self.bite(wolf, hero)
                continue
            if hero is None and spec.elite and wolf.pos == wolf.home and wolf.health < spec.max_health:
                wolf.health, wolf.threat = spec.max_health, {}  # back home: the fight is off
            goal = hero.pos if hero else wolf.home
            woodcutters = self.woodcutter_cells(tick) if self.room.woodcutters else []
            if wolf.target is not None and wolf.target < 0:
                cell = woodcutters[-wolf.target - 1]
                if abs(cell[0] - wolf.pos[0]) + abs(cell[1] - wolf.pos[1]) <= 1:
                    if tick >= wolf.next_bite:
                        wolf.next_bite = tick + 1  # the woodcutter flinches (woodcutter_hurt)
                    continue
                # Head for a free card beside the woodcutter.
                beside = [c for c in ((cell[0] + dx, cell[1] + dy) for dx, dy in DIRECTIONS)
                          if c in self.floor and c not in occupied]
                goal = min(beside, key=lambda c: routes.get(c, (99,))[0], default=wolf.home)
            if goal == wolf.pos or tick < wolf.next_move:
                continue
            blocked = occupied | self.bystanders | set(woodcutters) | {h.pos for h in self.heroes.values() if h is not hero}
            route = paths(wolf.pos, self.floor, blocked).get(goal)
            if route:
                wolf.came_from, wolf.pos = wolf.pos, route[1]
                wolf.next_move = tick + spec.move_seconds * (2 if tick < wolf.slow_until else 1)

    def make_room(self, cid, tile, from_tile=None):
        """The hero now stands on card `tile`. Wolves move before the hero's
        new card is saved, so one can end up there. It gives way just as a hero
        walking into a wolf would: a wolf that stepped in carries on to the card
        beyond if that is free, otherwise steps back; a wolf the hero walked
        into moves on along the hero's path, or to a free neighbouring card."""
        if cid in self.heroes:
            self.heroes[cid].pos = tile
        for wolf in self.wolves:
            if not wolf.health or wolf.pos != tile:
                continue
            taken = self.occupied() | self.bystanders | {h.pos for h in self.heroes.values()}
            if wolf.came_from:
                ahead = (tile[0] - wolf.came_from[0], tile[1] - wolf.came_from[1])
                choices = [(tile[0] + ahead[0], tile[1] + ahead[1]), wolf.came_from]
            else:
                choices = []
                if from_tile and from_tile != tile:
                    sign = lambda v: (v > 0) - (v < 0)
                    ahead = (sign(tile[0] - from_tile[0]), sign(tile[1] - from_tile[1]))
                    choices.append((tile[0] + ahead[0], tile[1] + ahead[1]))
            choices += [(tile[0] + dx, tile[1] + dy) for dx, dy in DIRECTIONS]
            spot = next((c for c in choices if c in self.floor and c not in taken), None)
            if spot:
                wolf.pos = spot

    def mend(self, wolf, spec, routes):
        """A healer mends the most hurt pack-mate in reach (or itself). True if it did."""
        hurt = [w for w in [wolf, *self.pack_of(wolf)] if w.health
                and w.health * 100 < self.world.monsters[w.monster_id].max_health * HEAL_BELOW_PERCENT
                and (w is wolf or routes.get(w.pos, (99,))[0] <= 4)]
        if not hurt:
            return False
        patient = min(hurt, key=lambda w: w.health * 100 // self.world.monsters[w.monster_id].max_health)
        patient.health = min(self.world.monsters[patient.monster_id].max_health, patient.health + spec.heal)
        return True

    def hurt(self, cid, amount):
        hero = self.heroes.get(cid)
        if hero is None:
            return
        target = next((w for w in self.wolves if w.target == cid), None)
        if target is not None:
            self.bite(target, hero, amount)
        else:
            hero.health = max(1, hero.health - amount)
            self.db.execute("UPDATE characters SET health=%s WHERE player_id=%s AND active", (hero.health, hero.player))

    def bite(self, wolf, hero, amount=None):
        amount = self.world.monsters[wolf.monster_id].attack if amount is None else amount
        if hero.shield and amount:
            soaked = min(hero.shield, amount)
            hero.shield, amount = hero.shield - soaked, amount - soaked
            self.db.execute("UPDATE characters SET shield=%s WHERE player_id=%s AND active", (hero.shield, hero.player))
        hero.health = max(0, hero.health - amount)
        if hero.health == 0:
            # The body stays where the hero fell; the spirit rises in the
            # graveyard and must walk back to touch it.
            self.defeated_players.add(hero.player)
            graveyard = self.world.maps["graveyard"]
            spawn = graveyard.spawn_points["spirit_rise"]
            self.db.execute("UPDATE player_positions SET x=%s,y=%s,area_id=%s WHERE player_id=%s",
                            (spawn.x * CARD, spawn.y * CARD, graveyard.area_id, hero.player))
            defeated = wolf.target
            del self.heroes[defeated]
            for other in self.wolves:
                if other.target == defeated:
                    other.target = None
            self.db.execute("""UPDATE characters SET health=0, energy=0, corpse_area=%s,
                corpse_x=%s, corpse_y=%s, corpse_touch_ms=NULL WHERE player_id=%s AND active""",
                            (self.area_id, hero.pos[0] * CARD, hero.pos[1] * CARD, hero.player))
        else:
            self.db.execute("UPDATE characters SET health=%s WHERE player_id=%s AND active",
                            (hero.health, hero.player))

    def strike_dummy(self, pos, cid, now):
        # The caller holds the room lock. A retry never applies the same strike twice.
        row = self.db.execute("""SELECT health,respawn_at FROM training_dummies
                                 WHERE area_id=%s AND x=%s AND y=%s""", (self.store, *pos)).fetchone()
        if row and row[0] == 0 and row[1] > now:
            return False
        health = row[0] if row and row[0] > 0 else DUMMY_HEALTH
        remaining = max(0, health - 2)
        self.db.execute("""INSERT INTO training_dummies (area_id,x,y,health,respawn_at)
                           VALUES (%s,%s,%s,%s,%s) ON CONFLICT (area_id,x,y) DO UPDATE
                           SET health=excluded.health,respawn_at=excluded.respawn_at""",
                        (self.store, *pos, remaining, 0 if remaining else now + DUMMY_RESPAWN_SECONDS))
        if remaining == 0:
            self.quests_to_complete.extend(credit_objective(self.db, self.world, cid, f"break_dummy/{self.room.id}"))
        return True

    def attack(self, pos, cid, hero_class, hero_level, direction, now, stance=0, damage=None):
        """One swing (warrior, the next card) or bolt (casters, up to four).

        Stances (keypad 5): a holy priest's bolt heals the first other hero
        in line (or the priest, if no one is), and an enemy or dummy in the
        way takes 25% of the heal as damage; an ice mage does half damage
        and freezes the wolf it hits for FREEZE_SECONDS.
        """
        dx, dy = DIRECTIONS[direction - 1]
        holy = hero_class == 1 and stance == 1
        ice = hero_class == 2 and stance == 1
        distance = 0
        for _ in range(1 if hero_class == 0 else 4):
            pos = pos[0] + dx, pos[1] + dy
            if pos in self.dummy_tiles:
                return distance + 6 if self.strike_dummy(pos, cid, now) else distance
            if pos not in self.floor:
                break
            distance += 1
            if holy:
                ally = next((other for other, hero in self.heroes.items() if other != cid and hero.pos == pos), None)
                if ally is not None:
                    hero = self.heroes[ally]
                    healed = random.randint(*HOLY_HEAL)
                    hero.health = min(FULL_HEALTH, hero.health + healed)
                    self.heal_threat(cid, ally, healed)
                    self.db.execute("UPDATE characters SET health=%s WHERE character_id=%s AND corpse_area IS NULL",
                                    (hero.health, ally))
                    return distance + 5
            wolf = next((w for w in self.wolves if w.health and w.pos == pos), None)
            if wolf is None:
                continue
            if damage is None:
                damage = HOLY_DAMAGE if holy else ICE_DAMAGE if ice else DAMAGE
            self.damage_wolf(wolf, cid, damage, now, hero_level, WARRIOR_THREAT if hero_class == 0 else 1)
            if ice and wolf.health:
                wolf.next_move = max(wolf.next_move, now + FREEZE_SECONDS)
                wolf.next_bite = max(wolf.next_bite, now + FREEZE_SECONDS)
            return distance + 5  # 6..9 means a confirmed hit at distance 1..4.
        if holy:
            self.healed = cid
        return distance

    def damage_wolf(self, wolf, cid, damage, now, hero_level, threat=1):
        """Hurt a monster for one hero; a kill gives that hero its XP, loot and quests.
        A hit ends a hold (a sheep or a shackled ghost wakes)."""
        if wolf.hold_until > now:
            wolf.hold_until, wolf.next_move, wolf.next_bite = 0, now, now
        wolf.health = max(0, wolf.health - damage)
        if wolf.health:
            self.add_threat(wolf, cid, damage * threat)
            return
        wolf.slow_until = wolf.hold_until = wolf.bleed_until = 0
        # Recovery starts at the kill, including when a different hero
        # lands the final hit between two polls by the wolf's target.
        if wolf.target is not None and wolf.target > 0:
            self.db.execute("""UPDATE room_presence SET health_after_ms=%s, health_fraction=0 WHERE player_id IN
                (SELECT player_id FROM characters WHERE character_id=%s)""", (int(now * 1000), wolf.target))
        wolf.target = None
        spec = self.world.monsters[wolf.monster_id]
        wolf.next_step = now + spec.respawn_seconds
        wolf.deaths += 1
        if spec.skinnable:
            wolf.body, wolf.body_until = wolf.pos, now + BODY_SECONDS
        self.db.execute("""
            SELECT analytics_log(player_id, character_id, 'kill', %s,
                                 jsonb_build_object('monster', %s::text))
            FROM characters WHERE character_id=%s""", (self.area_id, wolf.monster_id, cid))
        reward = kill_experience(hero_level, spec.level) * (BOSS_XP if spec.boss else ELITE_XP if spec.elite else 1)
        wolf.threat = {}
        if reward:
            # No XP in an earlier chapter (see chapters.py).
            gained = next(iter(self.db.execute("UPDATE characters SET experience=experience+%s"
                                               " WHERE character_id=%s AND level <= chapter * 10"
                                               " RETURNING level", (reward, cid))), None)
            if gained and gained[0] > hero_level:
                self.leveled = cid  # the trigger refilled health and energy
        grant_loot(self.db, self.world, cid, self.world.loot_tables[spec.loot_table_id])
        self.quests_to_complete.extend(
            credit_defeat(self.db, self.world, cid, wolf.monster_id, self.room.zone_id, self.room.id))
        # A named kill also advances Forest Wolf hunts.
        if wolf.monster_id == "fenris":
            self.quests_to_complete.extend(
                credit_defeat(self.db, self.world, cid, "forest_wolf", self.room.zone_id, self.room.id))

    def heal_threat(self, healer, patient, amount):
        """Healing draws the attention of every elite fighting the patient."""
        for wolf in self.wolves:
            if wolf.health and (wolf.target == patient or patient in wolf.threat):
                self.add_threat(wolf, healer, max(1, amount * HEAL_THREAT_PERCENT // 100))

    def cast_line(self, cid, now, target):
        tackle = dict(self.db.execute("""
            SELECT item_id,quantity FROM character_inventory WHERE character_id=%s
            AND item_id IN ('fishing_bait','fine_pole','fishing_rod') FOR UPDATE""", (cid,)))
        bait = tackle.get("fishing_bait", 0)
        pole = "fine_pole" in tackle
        problem = self.fishing_problem(cid, tackle)
        if problem:
            # Say why at the lower left, through the loot notice.
            self.db.execute("""UPDATE characters SET fish_ready=%s,
                loot_notice_id=nextval('quest_notices_notice_id_seq'), loot_message=%s WHERE character_id=%s""",
                            (now + FISHING_COOLDOWN, problem, cid))
            return 0
        chance = self.room.fishing_chance_percent + self.fishing_bonuses.get(target, 0)
        if bait:
            remove_from_stack(self.db, cid, "fishing_bait", bait, 1)
            chance += BAIT_BONUS
        if pole:
            chance += POLE_BONUS
        if random.random() * 100 >= min(chance, 100):
            self.db.execute("UPDATE characters SET fish_ready=%s WHERE character_id=%s", (now + FISHING_COOLDOWN, cid))
            return 0
        self.catch_fish(cid, now, self.water_sizes[target], int(bool(bait)) + int(pole))
        return FISH_CAUGHT

    # What each harvest spot needs. No gathering profession can be learned yet.
    HARVEST_TRAINING = {"copper_node": "LEARN MINING FIRST", "honeyweed": "LEARN HERBALISM",
                        "wolf_body": "LEARN SKINNING"}

    def harvest_spots(self, now):
        """[(x, y, kind)]: the room's gathering nodes and skinnable bodies."""
        # Woodcutters come first so they always fit in the mailbox.
        spots = [(*cell, "woodcutter_hurt" if self.woodcutter_hurt(index, cell, now) else "woodcutter")
                 for index, cell in enumerate(self.woodcutter_cells(now))] if self.room.woodcutters else []
        spots += [(node.at.x, node.at.y, node.kind) for node in self.room.harvest_nodes]
        spots += [(*w.body, "wolf_body") for w in self.wolves if w.body and w.body_until > now]
        return spots

    def harvest(self, cid, pos, now):
        """A side button on the hero's own card: for now each spot says which
        training it needs, through the loot notice."""
        kind = next((kind for x, y, kind in self.harvest_spots(now)
                     if (x, y) == pos and kind in self.HARVEST_TRAINING), None)
        if kind:
            self.db.execute("""UPDATE characters SET loot_notice_id=nextval('quest_notices_notice_id_seq'),
                loot_message=%s WHERE character_id=%s""", (self.HARVEST_TRAINING[kind], cid))

    def in_combat(self, cid):
        """A monster is after this hero (it gives up, or the hero leaves the room)."""
        return any(w.health and w.target == cid for w in self.wolves)

    def fishing_problem(self, cid, tackle):
        """Why this hero can't fish now: untrained (Reed teaches it), no rod, or in combat."""
        if self.in_combat(cid):
            return "IN COMBAT"
        trained, = self.db.execute("SELECT fishing_trained FROM characters WHERE character_id=%s",
                                   (cid,)).fetchone()
        if not trained:
            return "TRAIN TO FISH"
        if "fine_pole" not in tackle and "fishing_rod" not in tackle:
            return "NEED A FISHING ROD"
        return None

    def catch_fish(self, cid, now, water_tiles, upgrades=0):
        entries = self.world.loot_tables[self.room.fishing_table_id].entries
        catch, = random.choices(entries, weights=fishing_weights(self.world, entries, upgrades, water_tiles))
        item_id = catch.item_id
        gained = random.random() < FISHING_LEVEL_CHANCE
        self.db.execute("""
            UPDATE characters SET fish_caught = fish_caught + 1, fish_ready = %s,
                fishing_level = fishing_level + %s, last_fish_id = %s, last_fishing_gain = %s
            WHERE character_id = %s""", (now + FISHING_COOLDOWN, int(gained), item_id, gained, cid))
        grant_item(self.db, self.world, cid, item_id, 1)
        credit_objective(self.db, self.world, cid, f"catch/{item_id}")

    def packet(self, player, pos, direction, serial, now, audio=False, ordered=False, command=None, elite=False,
               stance=0, roles=False, use=0):
        row = self.db.execute("""
            SELECT character_id,class,health,energy,attack_serial,attack_ready,attack_result,will,LEAST(level, chapter * 10),
                   vitals_ms,health_after_ms,health_fraction,energy_fraction,fish_ready,meal_will,meal_until_ms,
                   corpse_area
            FROM characters JOIN room_presence USING (player_id) WHERE player_id=%s AND active""",
            (player,)).fetchone()
        (cid, cls, health, energy, expected, ready, previous, will, level, last_ms,
         after_ms, hp_frac, en_frac, fish_ready, meal_will, meal_until, corpse_area) = row
        spirit = corpse_area is not None
        now_ms = int(now * 1000)
        last_ms = now_ms if last_ms is None else last_ms
        healing = not spirit and not any(w.target == cid for w in self.wolves)
        hp = health
        if healing:
            hp_start = max(last_ms, after_ms, int(ready * 1000))
            hp, hp_frac = recover_health(health, hp_frac, hp_start, now_ms, will, meal_will, meal_until)
        else:
            hp_frac = 0
        # Energy comes back at full rate out of combat and at a quarter of it in
        # combat: while a monster is after the hero, and for ENERGY_REST_MS after
        # the hero's own last attack. Spirits get none.
        if spirit:
            en, en_frac = energy, 0
        else:
            calm_from = max(last_ms, after_ms, int(ready * 1000) + ENERGY_REST_MS) if healing else now_ms
            calm_ms = max(0, now_ms - calm_from)
            fight_ms = max(0, min(now_ms, calm_from) - last_ms)
            en, en_frac = recover_meter(energy, en_frac, fight_ms * COMBAT_ENERGY_PERCENT // 100 + calm_ms, 50)
        if hp != health or en != energy:
            self.db.execute("UPDATE characters SET health=%s,energy=%s WHERE character_id=%s", (hp, en, cid))
        if not spirit:
            self.renew_ticks(cid, now)
            hp, = self.db.execute("SELECT health FROM characters WHERE character_id=%s", (cid,)).fetchone()
        self.db.execute("UPDATE room_presence SET vitals_ms=%s,health_fraction=%s,energy_fraction=%s "
                        "WHERE player_id=%s", (now_ms, hp_frac, en_frac, player))
        result = 0
        # An ordered walk consumes the same serial as a combined walk and attack.
        # Polls (direction None) only advertise the next serial.
        if (command is not None or direction) and serial == expected:
            self.leveled = None
            if spirit:
                pass  # A spirit can neither fight nor fish; the serial still advances.
            elif direction == HERE:
                self.harvest(cid, pos, now)
            elif use and direction <= 4:
                # A special move (keypad 4, 2 or 6), aimed the way the hero faces.
                result, spent, message = self.use_move(cid, player, cls, level, pos, direction, now, use - 1, en)
                if spent:
                    en -= spent
                    ready = now + STEP
                    self.db.execute("UPDATE characters SET energy=%s WHERE character_id=%s", (en, cid))
                if message:
                    self.db.execute("""UPDATE characters SET loot_notice_id=nextval('quest_notices_notice_id_seq'),
                        loot_message=%s WHERE character_id=%s""", (message, cid))
                if spent:
                    tutorial.did(self.db, self.world, cid, "use_move")
                hp, = self.db.execute("SELECT health FROM characters WHERE character_id=%s", (cid,)).fetchone()
            elif direction > 4:
                dx, dy = DIRECTIONS[direction - 5]
                target = pos[0] + dx, pos[1] + dy
                if now >= fish_ready and target in self.water_sizes:
                    result = self.cast_line(cid, now, target)
            elif direction and now >= ready and en < (SPELL_ENERGY if cls in CASTERS else WARRIOR_ENERGY):
                # Too tired to cast or swing properly: strike a touching enemy
                # for 1-2, or say so at the lower left when nothing is in reach.
                result = self.attack(pos, cid, 0, level, direction, now, damage=random.randint(*CASTER_MELEE))
                if result < 6:
                    self.db.execute("""UPDATE characters SET loot_notice_id=nextval('quest_notices_notice_id_seq'),
                        loot_message='OUT OF ENERGY' WHERE character_id=%s""", (cid,))
                ready = now + STEP
            elif direction and now >= ready:
                self.healed = None
                en -= SPELL_ENERGY if cls in CASTERS else WARRIOR_ENERGY
                self.db.execute("UPDATE characters SET energy=%s WHERE character_id=%s", (en, cid))
                result = self.attack(pos, cid, cls, level, direction, now, stance)
                if stance:
                    tutorial.did(self.db, self.world, cid, "second_stance")
                ready = now + STEP
                if self.healed == cid:  # a holy bolt with no one else in line
                    healed = random.randint(*HOLY_HEAL)
                    hp = min(FULL_HEALTH, hp + healed)
                    self.heal_threat(cid, cid, healed)
                    self.db.execute("UPDATE characters SET health=%s WHERE character_id=%s", (hp, cid))
            if self.leveled == cid:  # a new level refilled both (migration 046)
                hp, en, self.leveled = FULL_HEALTH, 100, None
            expected = (expected + 1) % 1000
            self.db.execute("""UPDATE characters SET attack_serial=%s,attack_ready=%s,attack_result=%s,
                last_ordered_move=%s WHERE character_id=%s""",
                            (expected, ready, result, command, cid))
        elif direction and (serial + 1) % 1000 == expected:
            # Only a matching action can replay a catch or an attack effect.
            if (direction > 4) == (previous == FISH_CAUGHT):
                result = previous
        self.save()
        # Only opted-in cartridges understand the lowercase Fenris column; with
        # `roles` a boss's column is lowercase too and a healer's row is.
        def named(w):
            return elite and w.monster_id == "fenris" or roles and self.world.monsters[w.monster_id].boss

        def healer(w):
            return roles and self.world.monsters[w.monster_id].role == "healer"
        cells = "".join(chr((97 if named(w) else 65) + w.pos[0])
                        + chr((97 if healer(w) else 65) + w.pos[1]) for w in self.wolves if w.health)
        header = "%" if ordered else "#" if audio else "!"
        deaths = chr(48 + sum(w.deaths for w in self.wolves) % 64) if audio or ordered else ""
        # The result is one character: 0-9, or past 9 (":" on) a jump (JUMPED + cards).
        return f"{header}{hp:03}{en:03}{expected:03}{chr(48 + result)}{deaths}{cells}!"

    # ---- Special moves (keypad 4, 2 and 6; world/skills, moves.py) ----------

    def bleed(self, wolf, now):
        """Rend's ticks since the last request, credited to the hero who cut it
        while that hero is still fighting in the room."""
        while wolf.health and wolf.bleed_until and wolf.bleed_next <= min(now, wolf.bleed_until):
            wolf.bleed_next += BLEED_EVERY
            hero = self.heroes.get(wolf.bleed_by)
            if hero is None:
                break
            self.damage_wolf(wolf, wolf.bleed_by, 1, now, hero.level, WARRIOR_THREAT)
        if wolf.bleed_until and (not wolf.health or wolf.bleed_next > wolf.bleed_until
                                 or wolf.bleed_by not in self.heroes):
            wolf.bleed_until, wolf.bleed_by = 0, None

    def blocked(self, cell, cid=None):
        """A card a hero can't move onto: not floor, or someone stands there."""
        return (cell not in self.floor or cell in self.occupied() or cell in self.bystanders
                or any(h.pos == cell for other, h in self.heroes.items() if other != cid))

    def in_line(self, pos, step, reach):
        """The first live monster along the line within reach, and its distance."""
        cell = pos
        for distance in range(1, reach + 1):
            cell = cell[0] + step[0], cell[1] + step[1]
            if cell not in self.floor:
                return None, 0
            wolf = next((w for w in self.wolves if w.health and w.pos == cell), None)
            if wolf is not None:
                return wolf, distance
        return None, 0

    def hero_in_line(self, cid, pos, step, reach):
        """The first other hero along the line within reach, or the caster."""
        cell = pos
        for _ in range(reach):
            cell = cell[0] + step[0], cell[1] + step[1]
            if cell not in self.floor:
                break
            other = next((o for o, h in self.heroes.items() if o != cid and h.pos == cell), None)
            if other is not None:
                return other
        return cid

    def around(self, pos):
        return [w for w in self.wolves if w.health and (w.pos[0] - pos[0], w.pos[1] - pos[1]) in AROUND]

    def heal_hero(self, healer, cid, amount):
        hero = self.heroes.get(cid)
        if hero is not None:
            hero.health = min(FULL_HEALTH, hero.health + amount)
        self.db.execute("""UPDATE characters SET health=LEAST(%s, health + %s)
                           WHERE character_id=%s AND corpse_area IS NULL""", (FULL_HEALTH, amount, cid))
        self.heal_threat(healer, cid, amount)

    def jump(self, cid, player, pos, step, cards):
        """Move the hero `cards` along the line (Charge, Blink); the cartridge
        follows when it reads the result JUMPED + cards."""
        new = pos[0] + step[0] * cards, pos[1] + step[1] * cards
        if cid in self.heroes:
            self.heroes[cid].pos = new
        self.db.execute("UPDATE player_positions SET x=%s, y=%s WHERE player_id=%s",
                        (new[0] * CARD, new[1] * CARD, player))
        return JUMPED + cards

    def use_move(self, cid, player, hero_class, level, pos, direction, now, slot, energy):
        """The move on key `slot`, aimed the way the hero faces. Returns
        (result, energy spent, message for the lower left or None)."""
        found = moves.on_key(self.db, self.world, cid, hero_class, slot)
        if found is None:
            return 0, 0, "NO MOVE ON THAT KEY"
        move, ready = found
        if now < ready:
            return 0, 0, None  # still waiting; a held key repeats, so say nothing
        if energy < move.energy:
            return 0, 0, "NOT ENOUGH ENERGY"
        step = DIRECTIONS[(direction or 4) - 1]
        result, problem = getattr(self, "move_" + move.effect)(move, cid, player, level, pos, step, now)
        if problem:
            return 0, 0, problem
        self.db.execute("UPDATE character_moves SET ready_at=%s WHERE character_id=%s AND move_id=%s",
                        (now + move.cooldown_seconds, cid, move.id))
        return result, move.energy, move.name.upper()[:20]

    def move_strike(self, move, cid, player, level, pos, step, now):
        wolf, _ = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN REACH"
        self.damage_wolf(wolf, cid, move.damage, now, level, WARRIOR_THREAT)
        return 6, None

    def move_charge(self, move, cid, player, level, pos, step, now):
        # Monsters notice heroes about 3 cards away, so Charge closes a gap
        # rather than waiting for a fight to start: anything but a neighbour.
        wolf, distance = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN LINE"
        if distance < 2:
            return 0, "TOO CLOSE TO CHARGE"
        cards = distance - 1
        if any(self.blocked((pos[0] + step[0] * n, pos[1] + step[1] * n), cid) for n in range(1, cards + 1)):
            return 0, "THE WAY IS BLOCKED"
        self.damage_wolf(wolf, cid, move.damage, now, level, WARRIOR_THREAT)
        wolf.next_move = max(wolf.next_move, now + move.seconds)
        wolf.next_bite = max(wolf.next_bite, now + move.seconds)
        return self.jump(cid, player, pos, step, cards), None

    def move_taunt(self, move, cid, player, level, pos, step, now):
        wolf, _ = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN LINE"
        if self.world.monsters[wolf.monster_id].elite:
            wolf.threat[cid] = max(wolf.threat.values(), default=0) + 10
        wolf.target = cid
        return 0, None

    def move_area_stun(self, move, cid, player, level, pos, step, now):
        hit = self.around(pos)
        if not hit:
            return 0, "NOTHING AROUND YOU"
        for wolf in hit:
            self.damage_wolf(wolf, cid, move.damage, now, level, WARRIOR_THREAT)
            wolf.next_move = max(wolf.next_move, now + move.seconds)
            wolf.next_bite = max(wolf.next_bite, now + move.seconds)
        return 0, None

    def move_bleed(self, move, cid, player, level, pos, step, now):
        wolf, _ = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN REACH"
        wolf.bleed_until, wolf.bleed_next, wolf.bleed_by = now + move.seconds, now + BLEED_EVERY, cid
        self.add_threat(wolf, cid, WARRIOR_THREAT)
        return 6, None

    def move_interrupt(self, move, cid, player, level, pos, step, now):
        wolf, _ = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN REACH"
        self.damage_wolf(wolf, cid, move.damage, now, level, WARRIOR_THREAT)
        wolf.next_cast = max(wolf.next_cast, now + move.seconds)
        return 6, None

    def move_frost_bolt(self, move, cid, player, level, pos, step, now):
        wolf, distance = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN LINE"
        self.damage_wolf(wolf, cid, move.damage, now, level)
        wolf.slow_until = now + move.seconds
        return 5 + distance, None

    def move_blast(self, move, cid, player, level, pos, step, now):
        wolf, distance = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN REACH"
        self.damage_wolf(wolf, cid, move.damage, now, level)
        return 5 + distance, None

    def move_area_freeze(self, move, cid, player, level, pos, step, now):
        hit = self.around(pos)
        if not hit:
            return 0, "NOTHING AROUND YOU"
        for wolf in hit:
            self.damage_wolf(wolf, cid, move.damage, now, level)
            wolf.next_move = max(wolf.next_move, now + move.seconds)
            wolf.next_bite = max(wolf.next_bite, now + move.seconds)
        return 0, None

    def move_blink(self, move, cid, player, level, pos, step, now):
        cards = 0
        while cards < move.reach and not self.blocked(
                (pos[0] + step[0] * (cards + 1), pos[1] + step[1] * (cards + 1)), cid):
            cards += 1
        if not cards:
            return 0, "NO ROOM TO BLINK"
        return self.jump(cid, player, pos, step, cards), None

    def hold(self, wolf, now, seconds):
        wolf.hold_until = now + seconds
        wolf.next_move = max(wolf.next_move, wolf.hold_until)
        wolf.next_bite = max(wolf.next_bite, wolf.hold_until)
        wolf.target = None

    def move_polymorph(self, move, cid, player, level, pos, step, now):
        wolf, _ = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN LINE"
        if self.world.monsters[wolf.monster_id].boss:
            return 0, "BOSSES RESIST IT"
        self.hold(wolf, now, move.seconds)
        return 0, None

    def move_shackle(self, move, cid, player, level, pos, step, now):
        wolf, _ = self.in_line(pos, step, move.reach)
        if wolf is None:
            return 0, "NOTHING IN LINE"
        if not self.world.monsters[wolf.monster_id].undead:
            return 0, "ONLY THE UNDEAD"
        self.hold(wolf, now, move.seconds)
        return 0, None

    def move_heal(self, move, cid, player, level, pos, step, now):
        self.heal_hero(cid, self.hero_in_line(cid, pos, step, move.reach), move.heal)
        return 0, None

    def move_shield(self, move, cid, player, level, pos, step, now):
        target = self.hero_in_line(cid, pos, step, move.reach)
        if target in self.heroes:
            self.heroes[target].shield = move.heal
        self.db.execute("UPDATE characters SET shield=%s WHERE character_id=%s", (move.heal, target))
        return 0, None

    def move_holy_sphere(self, move, cid, player, level, pos, step, now):
        self.heal_hero(cid, cid, move.heal)
        for other, hero in list(self.heroes.items()):
            if other != cid and (hero.pos[0] - pos[0], hero.pos[1] - pos[1]) in AROUND:
                self.heal_hero(cid, other, move.heal)
        for wolf in self.around(pos):
            self.damage_wolf(wolf, cid, move.damage, now, level)
        return 0, None

    def move_renew(self, move, cid, player, level, pos, step, now):
        target = self.hero_in_line(cid, pos, step, move.reach)
        self.db.execute("""UPDATE characters SET renew_until=%s, renew_next=%s, renew_heal=%s
                           WHERE character_id=%s""", (now + move.seconds, now + BLEED_EVERY, move.heal, target))
        self.heal_threat(cid, target, move.heal)
        return 0, None

    def renew_ticks(self, cid, now):
        """Renew heals the hero it was cast on at each tick since the last request."""
        until, next_tick, heal = self.db.execute(
            "SELECT renew_until, renew_next, renew_heal FROM characters WHERE character_id=%s", (cid,)).fetchone()
        ticks = 0
        while until and next_tick <= min(now, until):
            next_tick += BLEED_EVERY
            ticks += 1
        if ticks:
            self.heal_hero(cid, cid, ticks * heal)
        if until and (ticks or next_tick > until):
            done = next_tick > until
            self.db.execute("UPDATE characters SET renew_next=%s, renew_until=%s WHERE character_id=%s",
                            (next_tick, 0 if done else until, cid))

    def save(self):
        for w in self.wolves:
            body = w.body or (None, None)
            self.db.execute("""INSERT INTO forest_wolves
                (area_id,home_x,home_y,x,y,health,target,next_step,next_bite,death_count,next_move,
                 body_x,body_y,body_until,threat,next_cast,slow_until,hold_until,bleed_until,bleed_next,bleed_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (area_id,home_x,home_y) DO UPDATE SET
                x=excluded.x,y=excluded.y,health=excluded.health,target=excluded.target,
                next_step=excluded.next_step,next_bite=excluded.next_bite,death_count=excluded.death_count,
                next_move=excluded.next_move,body_x=excluded.body_x,body_y=excluded.body_y,
                body_until=excluded.body_until,threat=excluded.threat,next_cast=excluded.next_cast,
                slow_until=excluded.slow_until,hold_until=excluded.hold_until,bleed_until=excluded.bleed_until,
                bleed_next=excluded.bleed_next,bleed_by=excluded.bleed_by""",
                (self.store, *w.home, *w.pos, w.health, w.target if w.target and w.target > 0 else None,
                 w.next_step, w.next_bite, w.deaths, w.next_move,
                 *body, w.body_until, format_threat(w.threat), w.next_cast,
                 w.slow_until, w.hold_until, w.bleed_until, w.bleed_next, w.bleed_by))
