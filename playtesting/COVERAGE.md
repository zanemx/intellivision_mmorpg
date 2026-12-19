# Coverage and evidence boundaries

**Tested gameplay revision** `fbb2757aaaec2176d192354926f0cc5958c25548` · ROM 0.2.0 · local Linux jzIntv, SDL2 and FujiNet.

The dashboard describes one tester playing several ways. The [individual scorecards](sessions/README.md) are separate scenarios, sometimes on the same persistent hero. They cannot estimate the preferences of seven independent people. The opening followed the visible prompts with repository documentation available. Route planning and targeted hunting later used world data and the incoming roster. That exposed enemies outside the visible radius. Navigation and threat visibility judgments use the screen.

## Actual emulator coverage

| Area | Observed on screen or by matching the client's reply |
| --- | --- |
| Training Grounds | Named and created fresh characters, retried a duplicate, backed out of deletion, met Vale, attacked from melee and range, tried the north lock and crossed both leaves. Tested the moat, drawbridge, nightfall and a shared dummy. |
| Finkeep Courtyard | Both routes north and south, fishing from the pool, a miss, a stack of three fish, refused use at full health, canceled stack destruction, switched characters and returned to the same bank. |
| Village Exterior | Elder, Bash, overlapping contracts, return visits, inn door, market, forest, graveyard and courtyard. Two perspectives on a simultaneous collision. |
| Village Market and Trainers Hall | Visited Armorer Hale, Smith Garra and all three class trainers. No equipment purchase or teaching service surfaced there. Tried the keypad and character sheet as alternatives. |
| Copper Bell Inn and basement | Branst's sell preview, sale of a pelt and fangs, home binding, recall, cooldown, later reuse, stairs, edges, return to the village and relaunch. |
| Forest Entrance, Pine Hollow, Briarwood and Fenris Den | Both branches and both approaches to Fenris. Ordinary and elite wolves, timed respawns, drops, aggro, quest counts and the level 5 to 6 change in hostility. |
| Grobers Lake | Reed, fishing prompt, pole and bait purchases, cooking, three uses for perch, multiple deliveries, oversized wolf, simultaneous combat, two races in darkness, a body after restart, and the return on foot. |
| Graveyard | Arrival after death, living entry, spirit movement, blocked exit, re-entry to the corpse room, combat and spirit home restrictions. |
| Title and persistence | All five story pages, back and skip, a full three-character profile, server interruption, emulator restarts, reserved party colors, bag, location, cooldown, XP and quest history. One failure during spirit recovery is documented in PT-014. |

`audit.py` reconciled **13/13 rooms, 29/29 directed gate positions, 10/10 NPCs** across the four authored zones. A gate counts when the same named hero receives a valid roster in its destination within 15 seconds. An NPC counts on contact. Contact alone says nothing about completing all dialogue branches. The test traversed each room and exercised boundaries and interactions. It did not step on every tile or test every combination.

**14/14 unique quests paid to ADA**. The first two were The Gate Trial and Meet the Elder. The village hunts were The Wolf Problem, Bash’s Wolf Hunt and A Village Request. Fishing supported Six Yellow Perch, Perch for the Village and A Perch Census. The middle chain covered The Copper Mines, The Miners’ Return and The Copper Bell. The final three were The Forgotten Ruins, The Mountain Expedition and Hunt for Fenris. See [progression](PROGRESSION_ANALYSIS.md). Repeated deliveries do not increase this count.

### Real clients in a shared room

A second private realm ran separate processes, SD profiles and adapters. Each cohort entered the Training Grounds. All were sent opposing movement inputs. These samples include polls, retries and full-room replies between the cohort start and movement checkpoints. Times are local ASGI processing through response body generation.

| Started | In | Waiting | Moved¹ | Play requests | Median ms | p95 ms | Max ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 2 | 0 | 2 | 54 | 63.29 | 87.32 | 99.21 |
| 5 | 5 | 0 | 5 | 112 | 66.2 | 99.81 | 168.71 |
| 10 | 10 | 0 | 10 | 225 | 72.35 | 151.58 | 244.10 |
| 15 | 15 | 0 | 14 | 422 | 121.84 | 195.98 | 265.37 |
| 20 | 15 | 5 | 14 | 480 | 84.66 | 235.72 | 285.65 |

¹ Distinct profiles issuing movement requests in the measured window. The final cohort had 80 FULL responses, so its lower median does not indicate faster movement. Five waiting emulators entered after five earlier arrivals disconnected and presence expired. The 15-player cap held. Three pairs shared a card in one crowded snapshot. A second launch after a local server restart found all 20 matching identities. Two rejoined and moved, leaving the total number of heroes at 20.

Two real warriors talked to Vale at the same time. Both journals started at zero, one got the dummy credit, and only the hero who turned in passed the gate. Both could fish the same stretch of water. Two warriors at different depths on the bridge were placed on the same card when it rose. They kept separate catches from the same spot. Reconnecting one client left the overlap intact. Three field heroes checked party colors, speech, disconnects and invite selection. Multiple emulator pairs fought the same wolf at the lake. BEA and FDA independently advanced two hunts, collected different rewards, learned Sharp Edge and Gentle Touch, then restarted. Both journals and both modified combat sheets matched their pre-restart screenshots byte for byte.

### Drawbridge timing

Three warriors ran the same cartridge with separate displays. The lab used the normal realm clock. We sampled all three frames at 5 Hz and retained the capture times. The table measures seconds after the clock boundary until the first sample with substantial new bridge or water pixels. The complete redraw can finish later. Timing uncertainty is about one sampling interval.

| 19 Dec UTC | A | B | C | What happened |
| --- | ---: | ---: | ---: | --- |
| 00:35 dusk | 5.98 | 4.38 | 2.39 | C landed on A. B reached the other lane. The counter said 03P over two figures. |
| 00:40 dawn | 9.37 | 8.78 | 2.78 | B opened the bag. A sent the first successful move at +11.40 after four Down presses. |
| 00:55 dusk | 2.56 | 2.76 | 10.16 | Both bank cards were free. No overlap. C still saw planks after the others saw water. |
| 01:00 dawn | 2.76 | 2.56 | 13.76 | C opened the bag. Both walkers reached the south end by +4.79. C received their positions at +5.73. |

In the last case, compare [the walker](../server/dashboard/public/playtesting/finkeep/crossing-a.png) with [the observer](../server/dashboard/public/playtesting/finkeep/crossing-moat.png) just five milliseconds apart. Coordinates agreed while terrain differed. The collision in [PT-001](BUGS.md#pt-001) and clock delay in [PT-021](BUGS.md#pt-021) can occur separately.

### Local faults on real clients

On 19 December at 00:08:41.723, ADA’s move to (80,24) consumed serial 999. A move to (72,24) at 00:08:42.215 used 000 and the reply advertised 001.

FDA walked two tiles while the local server restarted and returned to the intended position. A one-shot 650 ms delay took the affected request to about 721 ms. A malformed response produced a retry of the same movement serial (008) before movement 009. A restart was also tested with a spirit and a body still present. See the [findings](BUGS.md) for specific regressions and evidence.

## Supplemental HTTP simulation

`crowd.py` created its own database. Each synthetic player issued two polls and eight moves over ten synchronized rounds. These times are caller elapsed times, measured separately from the emulator cohorts.

| Clients | In | Waiting | Requests | Matching moves | Median ms | p95 ms | Max ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 2 | 0 | 20 | 16 | 70.05 | 106.27 | 110.40 |
| 5 | 5 | 0 | 50 | 40 | 141.8 | 227.8 | 233.11 |
| 10 | 10 | 0 | 100 | 80 | 258.56 | 447.44 | 477.81 |
| 15 | 15 | 0 | 150 | 120 | 357.66 | 665.85 | 774.60 |
| 20 | 15 | 5 | 200 | 120 | 374.26 | 708.29 | 800.96 |

Checked simultaneous NPC contact, separate dummy journals, two competing casts, idempotent serial retries, unique roster slots and admission after disconnect. A second scratch simulation with the field emulator running also admitted 15/20 and completed all 120 admitted moves. At 20 clients the median was 376.8 ms and p95 was 712.25 ms. A waiting player could again join after presence expired. The server suite also exercises synthetic chapter transitions and other fixtures. No simulated XP or transport requests contributed to a playable hero.

## Build verification

The rebuilt ROM and configuration matched both tracked files byte for byte. The SHA-256 digests were `9e7b9ba2f772ea06bbf0d69e18540154b2a939c48589b126fa3ca059dbad4417` and `08f1dca5904e1968f719dc703ebdf5e8e31f8be3612f85a4c1691afbf604bd05`. Offline validation loaded 96 definitions. Two independent smoke databases passed 148 server tests each. The dashboard route policy passed. [Report checks](../server/dashboard/test/playtesting.test.mjs) verify links, score completeness, historical comparisons and the first hunt totals.

## Outside this run

No public traffic, public data changes, deployment, console hardware, Android, human focus group, audio quality evaluation or direct WoW session. Local timings cannot predict Internet or console latency. The SDL2 injection tests the ROM's input mapping and rendered result. It cannot measure how the physical disc feels. No character or item destruction was confirmed.
