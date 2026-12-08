# Feature backlog

## Ideas

- Let heroes practice a basic attack on the training dummies outside Finkeep. Swing in real time; the server rolls hits and damage from the character's stats.
- Let players inspect their hero’s starting stats from the in-game character screen, with pages for stats, gear and inventory, and talents. Gear and inventory share a page, with a fixed line naming the highlighted item and its stats shown in place of the hero's.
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

## 1. Core World Engine

- [ ] Centralized World Registry
- [ ] YAML-based world definitions
- [ ] World content loader
- [ ] Pydantic schema validation
- [ ] Cross-reference validation
- [ ] Permanent unique content IDs
- [ ] World content versioning
- [ ] In-memory content caching
- [ ] Dynamic server-side content updates
- [ ] Separation of world definitions and persistent state

## 2. NPC System

- [ ] Data-driven NPC definitions
- [ ] NPC names and descriptions
- [ ] NPC sprites
- [ ] NPC world positioning
- [ ] NPC interaction detection
- [ ] Context-sensitive dialogue
- [ ] Branching dialogue trees
- [ ] NPC quest indicators
- [ ] NPC movement patterns
- [ ] NPC merchants
- [ ] NPC skill trainers
- [ ] NPC healers
- [ ] NPC reputation system
- [ ] NPC spawning and respawning

## 3. Quest System

- [ ] Data-driven quest definitions
- [ ] Quest acceptance and turn-in
- [ ] Quest prerequisites
- [ ] Level requirements
- [ ] Quest chains
- [ ] Branching quests
- [ ] Multiple quest objectives
- [ ] Repeatable quests
- [ ] Daily quests
- [ ] Main storyline quests
- [ ] Side quests
- [ ] Shared multiplayer quests
- [ ] Persistent player quest progression
- [ ] Quest journal
- [ ] Quest abandonment
- [ ] Duplicate reward prevention

### Quest objective types

- [ ] Kill enemies
- [ ] Collect items
- [ ] Deliver items
- [ ] Discover locations
- [ ] Speak to NPCs
- [ ] Defeat bosses
- [ ] Escort NPCs
- [ ] Learn skills
- [ ] Reach a character level
- [ ] Complete another quest

### Quest rewards

- [ ] Experience
- [ ] Gold
- [ ] Weapons
- [ ] Armor
- [ ] Consumables
- [ ] Skills
- [ ] Reputation
- [ ] Access to new locations
- [ ] Unlock additional quests

## 4. Character System

- [ ] Player accounts
- [ ] Character creation
- [ ] Character selection
- [ ] Character classes
- [ ] Character levels
- [ ] Experience progression
- [ ] Persistent character statistics
- [ ] Health
- [ ] Mana
- [ ] Stamina
- [ ] Strength
- [ ] Dexterity
- [ ] Intelligence
- [ ] Vitality
- [ ] Character death
- [ ] Character respawning

## 5. Skill Tree System

- [ ] YAML-based skill definitions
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

- [ ] Centralized item registry
- [ ] Data-driven item definitions
- [ ] Unique item instances
- [ ] Item descriptions
- [ ] Item sprites
- [ ] Item rarity
- [ ] Item durability
- [ ] Item level requirements
- [ ] Item class requirements
- [ ] Item attribute modifiers
- [ ] Item upgrades
- [ ] Item stacking
- [ ] Item value
- [ ] Item trading
- [ ] Item crafting

### Item categories

#### Weapons

- Swords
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

- Health potions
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

- [ ] Persistent player inventories
- [ ] Inventory capacity
- [ ] Equipment slots
- [ ] Equip and unequip items
- [ ] Use consumables
- [ ] Drop items
- [ ] Pick up items
- [ ] Item stacking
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
- [ ] Experience rewards
- [ ] Loot drops

## 9. World and Exploration

- [ ] Overworld map
- [ ] Individual zones
- [ ] Towns and villages
- [ ] Forests
- [ ] Caves
- [ ] Dungeons
- [ ] Castles
- [ ] Indoor locations
- [ ] Zone transitions
- [ ] Collision detection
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

- [ ] Persistent online world
- [ ] FujiNet connectivity
- [ ] Player authentication
- [ ] Player sessions
- [ ] Player position synchronization
- [ ] Nearby player visibility
- [ ] Shared enemy encounters
- [ ] Cooperative combat
- [ ] Player parties
- [ ] Party experience sharing
- [ ] Party loot sharing
- [ ] Player messaging
- [ ] Guilds
- [ ] Friends list
- [ ] Online player list
- [ ] Disconnect recovery
- [ ] Server-side gameplay validation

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

- [ ] Title screen
- [ ] Login screen
- [ ] Character selection screen
- [ ] Overworld navigation
- [ ] Side-scrolling encounters
- [ ] Player sprite rendering
- [ ] NPC sprite rendering
- [ ] Enemy sprite rendering
- [ ] Other player rendering
- [ ] Dialogue interface
- [ ] Quest acceptance interface
- [ ] Quest journal
- [ ] Inventory interface
- [ ] Equipment interface
- [ ] Skill tree interface
- [ ] Character statistics screen
- [ ] Merchant interface
- [ ] Health and resource indicators
- [ ] Controller navigation
- [ ] Network connection indicators
- [ ] Compact network protocol
- [ ] Sprite and memory optimization
- [ ] Sound effects
- [ ] Background music

## 14. Backend and Infrastructure

- [ ] Python FastAPI game server
- [ ] REST API
- [ ] Compact Intellivision network endpoints
- [ ] SQLite development database
- [ ] PostgreSQL production database when needed
- [ ] Database migrations
- [ ] Session management
- [ ] Server-side game engines
- [ ] Persistent player storage
- [ ] Automated backups
- [ ] Structured logging
- [ ] Server health monitoring
- [ ] Docker deployment
- [ ] Cloud hosting
- [ ] Staging environment
- [ ] Production environment
- [ ] CI/CD pipeline
- [ ] Automated integration testing
- [ ] Multiplayer load testing
- [ ] Content deployment pipeline

## 15. World Studio — Developer Tools

Eventually, I'd build a separate web-based application for creating and managing the game world.

- [ ] World overview dashboard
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
- [ ] Server event monitoring
