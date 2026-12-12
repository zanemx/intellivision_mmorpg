# Feature backlog

## Ideas

- Let heroes practice a basic attack on the training dummies outside Finkeep. Swing in real time; the server rolls hits and damage from the character's stats.
- Add a shared gear and inventory page and a talents page to the in-game character screen. Keep the highlighted item’s name on a fixed line and show its stats in place of the hero’s.
- Give each player three character slots, each with its own saved area, position and color, and pick one at character select.
- Keep a friends list. A numbered list shows every character on the realm, online or offline; type a number on the keypad and confirm to add a friend.
- Invite an online friend to a party of two. The invitee sees “JOIN name?” and answers yes or no. Party members appear in the status bar and on a party screen with their stats.
- Show the current target, an enemy or a friend, at the right of the status bar.
- Add a map view that marks each party member with a dot in their color.
- Edit rooms from the dashboard: paint tiles, place spawns, link gates, then publish to Git and the live realm so heroes in the room see the change.
- Send tile artwork from the server, as maps are sent now, so new tile types need no new ROM.
- Slide between screens when crossing an edge, and later build overworld zones of two to eight scrolling screens, each with its own tile set.

## Implemented

- ~~Find a realm from the title screen and connect through FujiNet.~~
- ~~Create a named hero with a race, gender, class and specialization.~~
- ~~Play alongside up to 14 other heroes, each with a distinct color visible to everyone.~~
- ~~Walk through the north gate into Finkeep courtyard and return to the training grounds.~~
- ~~Resume in the saved area and position when reconnecting with the same profile.~~
- ~~Use a clickable Intellivision hand controller beside each desktop ROM window.~~
- ~~Follow heroes on the dashboard’s realm atlas and inspect character sheets in its database browser.~~
- ~~Walk up to the Village Elder and push toward him to talk. Accept The Wolf Problem or come back later.~~
- ~~Press 1 to review active quests, their objectives and rewards, or abandon a quest after confirmation.~~
- ~~Press 2 to inspect the hero’s saved attributes and combat stats on the character sheet.~~
- ~~Show distinct standing and walking poses for the Paladin, Priest, and Mage.~~

## 1. Core World Engine

- [x] ~~Centralized World Registry~~
- [x] ~~YAML-based world definitions~~
- [x] ~~World content loader~~
- [x] ~~Pydantic schema validation~~
- [x] ~~Cross-reference validation~~
- [x] ~~Permanent unique content IDs~~
- [x] ~~World content versioning~~
- [x] ~~In-memory content caching~~
- [ ] Dynamic server-side content updates
- [x] ~~Separation of world definitions and persistent state~~

## 2. NPC System

- [x] ~~Data-driven NPC definitions~~
- [x] ~~NPC names and descriptions~~
- [x] ~~NPC sprites~~
- [x] ~~NPC world positioning~~
- [x] ~~NPC interaction detection~~
- [x] ~~Context-sensitive dialogue~~
- [ ] Branching dialogue trees
- [x] ~~NPC quest indicators~~
- [ ] NPC movement patterns
- [ ] NPC merchants
- [ ] NPC skill trainers
- [ ] NPC healers
- [ ] NPC reputation system
- [ ] NPC spawning and respawning

## 3. Quest System

- [x] ~~Data-driven quest definitions~~
- [x] ~~Quest acceptance~~
- [ ] Quest turn-in
- [x] ~~Quest prerequisites~~ (minimum level and completed quests)
- [x] ~~Level requirements~~
- [x] ~~Quest chains~~ (The Copper Mines → The Miners' Return)
- [x] ~~Choose among multiple quests at one NPC~~
- [ ] Branching quests
- [ ] Multiple quest objectives
- [x] ~~Repeatable quests~~ (return to Fisherman Reed for another six-perch tally)
- [ ] Daily quests
- [ ] Main storyline quests
- [ ] Side quests
- [ ] Shared multiplayer quests
- [x] ~~Save accepted quests per character across reconnects~~
- [ ] Persist quest objective progress and completion
- [x] ~~Quest journal~~
- [x] ~~Quest abandonment~~
- [ ] Duplicate reward prevention

### Quest objective types

- [ ] Kill enemies
- [x] ~~Collect items~~
- [x] ~~Catch a specific fish~~ (Fisherman Reed's Six Yellow Perch at Grobers Lake)
- [x] ~~Deliver items~~ (bring Reed's perch to the Village Elder in Perch for the Village)
- [ ] Discover locations
- [x] ~~Speak to NPCs~~
- [ ] Defeat bosses
- [ ] Escort NPCs
- [ ] Learn skills
- [ ] Reach a character level
- [ ] Complete another quest

### Quest rewards

- [x] ~~Experience~~
- [ ] Gold
- [ ] Weapons
- [ ] Armor
- [ ] Consumables
- [ ] Skills
- [ ] Reputation
- [ ] Access to new locations
- [x] ~~Unlock additional quests~~

## 4. Character System

- [x] ~~Player accounts~~
- [x] ~~Character creation~~
- [x] ~~Character selection~~
- [x] ~~Character classes~~
- [x] ~~Character levels~~
- [x] ~~Experience progression~~
- [x] ~~Persistent character statistics~~
- [x] ~~Health~~
- [ ] Mana
- [x] ~~Stamina~~
- [x] ~~Strength~~
- [ ] Dexterity
- [x] ~~Intelligence~~
- [ ] Vitality
- [ ] Character death
- [ ] Character respawning

## 5. Skill Tree System

- [x] ~~YAML-based skill definitions~~
- [ ] Class-specific skill trees
- [ ] Skill points
- [ ] Skill ranks
- [ ] Skill prerequisites
- [ ] Passive abilities
- [ ] Active abilities
- [ ] Ability cooldowns
- [ ] Skill resource costs
- [ ] Skill trainers
- [ ] Skill tree resets
- [ ] Persistent learned skills

## 6. Item System

- [x] ~~Centralized item registry~~
- [x] ~~Data-driven item definitions~~
- [ ] Unique item instances
- [x] ~~Item descriptions~~
- [ ] Item sprites
- [ ] Item rarity
- [ ] Item durability
- [ ] Item level requirements
- [ ] Item class requirements
- [ ] Item attribute modifiers
- [ ] Item upgrades
- [x] ~~Item stacking~~
- [x] ~~Item value~~
- [ ] Item trading
- [ ] Item crafting

### Item categories

#### Weapons

- ~~Swords~~
- Axes
- Maces
- Daggers
- Bows
- Staves
- Spears

#### Armor

- Helmets
- Chest armor
- Gloves
- Boots
- Shields
- Rings
- Amulets

#### Consumables

- ~~Health potions~~
- Mana potions
- Food
- Scrolls
- Temporary buffs

#### Materials

- Ore
- Wood
- Herbs
- Leather
- Gems
- Quest items

## 7. Inventory System

- [x] ~~Persistent player inventories~~
- [ ] Inventory capacity
- [ ] Equipment slots
- [ ] Equip and unequip items
- [x] ~~Use consumables~~
- [ ] Drop items
- [ ] Pick up items
- [x] ~~Item stacking~~
- [ ] Player storage bank
- [ ] Equipment stat calculations

## 8. Combat System

- [ ] Zelda II-inspired side-scrolling combat
- [ ] Melee attacks
- [ ] Ranged attacks
- [ ] Magic attacks
- [ ] Blocking
- [ ] Critical hits
- [ ] Damage calculations
- [ ] Armor calculations
- [ ] Enemy AI
- [ ] Enemy aggression
- [ ] Enemy spawning
- [ ] Enemy respawning
- [ ] Boss encounters
- [ ] Status effects
- [ ] Multiplayer combat
- [ ] Server-authoritative combat validation
- [ ] Combat event generation
- [x] ~~Experience rewards~~
- [x] ~~Loot drops~~

## 9. World and Exploration

- [x] ~~Overworld map~~
- [x] ~~Individual zones~~
- [x] ~~Towns and villages~~
- [x] ~~Forests~~
- [ ] Caves
- [ ] Dungeons
- [x] ~~Castles~~
- [ ] Indoor locations
- [x] ~~Zone transitions~~
- [x] ~~Collision detection~~
- [ ] Discoverable locations
- [ ] Locked locations
- [ ] Level-restricted zones
- [ ] Secret areas
- [ ] Treasure chests
- [ ] Interactive world objects
- [ ] Persistent world changes
- [ ] Server-driven world events

## 10. Economy System

- [ ] Gold currency
- [ ] NPC shops
- [ ] Buying and selling items
- [ ] Merchant inventories
- [ ] Shop restocking
- [ ] Item repair
- [ ] Player-to-player trading
- [ ] Auction house
- [ ] Crafting recipes
- [ ] Gathering professions
- [ ] Player banking
- [ ] Transaction history

## 11. Multiplayer System

- [x] ~~Persistent online world~~
- [x] ~~FujiNet connectivity~~
- [x] ~~Player authentication~~
- [x] ~~Player sessions~~
- [x] ~~Player position synchronization~~
- [x] ~~Nearby player visibility~~
- [ ] Shared enemy encounters
- [ ] Cooperative combat
- [ ] Player parties
- [ ] Party experience sharing
- [ ] Party loot sharing
- [ ] Player messaging
- [ ] Guilds
- [ ] Friends list
- [x] ~~Online player list~~
- [x] ~~Disconnect recovery~~
- [x] ~~Server-side gameplay validation~~

## 12. Internal Event System

A centralized event system allows independent game engines to communicate without becoming tightly coupled.

| Event | Trigger |
| --- | --- |
| `ENEMY_KILLED` | Enemy defeated |
| `ITEM_ACQUIRED` | Item collected |
| `ITEM_REMOVED` | Item lost or consumed |
| `NPC_INTERACTED` | NPC conversation |
| `LOCATION_ENTERED` | Player enters a location |
| `PLAYER_LEVEL_UP` | Character gains a level |
| `QUEST_ACCEPTED` | Quest begins |
| `QUEST_COMPLETED` | Quest rewards claimed |
| `SKILL_LEARNED` | New ability acquired |
| `PLAYER_DIED` | Character dies |
| `ITEM_CRAFTED` | Crafting completed |
| `GOLD_CHANGED` | Currency transaction |

## 13. Intellivision Client

- [x] ~~Title screen~~
- [ ] Login screen
- [x] ~~Character selection screen~~
- [x] ~~Overworld navigation~~
- [ ] Side-scrolling encounters
- [x] ~~Player sprite rendering~~
- [x] ~~NPC sprite rendering~~
- [x] ~~Enemy sprite rendering~~
- [x] ~~Other player rendering~~
- [x] ~~Dialogue interface~~
- [x] ~~Quest acceptance interface~~
- [x] ~~Quest journal~~
- [x] ~~Inventory interface~~
- [ ] Equipment interface
- [ ] Skill tree interface
- [x] ~~Character statistics screen~~
- [ ] Merchant interface
- [ ] Health and resource indicators
- [x] ~~Controller navigation~~
- [x] ~~Network connection indicators~~
- [x] ~~Compact network protocol~~
- [x] ~~Sprite and memory optimization~~
- [ ] Sound effects
- [ ] Background music

## 14. Backend and Infrastructure

- [x] ~~Python FastAPI game server~~
- [x] ~~REST API~~
- [x] ~~Compact Intellivision network endpoints~~
- [ ] SQLite development database
- [x] ~~PostgreSQL production database when needed~~
- [x] ~~Database migrations~~
- [x] ~~Session management~~
- [x] ~~Server-side game engines~~
- [x] ~~Persistent player storage~~
- [x] ~~Automated backups~~
- [ ] Structured logging
- [x] ~~Server health monitoring~~
- [ ] Docker deployment
- [ ] Cloud hosting
- [ ] Staging environment
- [x] ~~Production environment~~
- [x] ~~CI/CD pipeline~~
- [x] ~~Automated integration testing~~
- [ ] Multiplayer load testing
- [x] ~~Content deployment pipeline~~

## 15. World Studio — Developer Tools

Eventually, I'd build a separate web-based application for creating and managing the game world.

- [x] ~~World overview dashboard~~
- [ ] NPC editor
- [ ] Quest editor
- [ ] Visual quest chain editor
- [ ] Dialogue tree editor
- [ ] Item editor
- [ ] Weapon editor
- [ ] Armor editor
- [ ] Monster editor
- [ ] Skill tree editor
- [ ] Map editor
- [ ] Loot table editor
- [ ] Merchant editor
- [ ] Crafting recipe editor
- [ ] Intellivision dialogue preview
- [ ] Content validation
- [ ] YAML generation
- [ ] Git integration
- [ ] Content publishing
- [ ] Player administration
- [ ] Game balancing tools
- [x] ~~Server event monitoring~~
