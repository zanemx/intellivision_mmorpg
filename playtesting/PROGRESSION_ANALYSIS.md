# What actually moved the XP bar

**ADA · human mage · Quick · ROM 0.2.0**

The first key was at 22:15:41 UTC on 18 December. The 22:49:44 level 5 checkpoint was about 34 minutes later. This elapsed time includes observation, other sessions, reconnects and menu checks. Later hunts used map data and the roster to aim controller inputs. This is a reproducible balance sample, not a speedrun or an estimate of human completion time.

## From a fresh slot to all 14 quests

| Playing at | Kills | Combat XP | Quest XP | Distinct turn-ins | Running XP | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 6 | 396 | 30 | 2 | 426 | Level 2 |
| 2 | 9 | 584 | 340 | 4 | 1,350 | Level 3 |
| 3 | 19 | 1,157 | 220 | 3 | 2,727 | Level 4 |
| 4 | 40 | 1,920 | 170 | 2 | 4,817 | Level 5 |
| 5 through Bash | 15 | 574 | 780 | 3 | 6,171 | All unique quests paid |
| **Total** | **89** | **4,631** | **1,540** | **14** | **6,171** | **525 gold · 96 silver** |

The row assigns the whole reward to the level at which it was earned. The [HUD evidence](../server/dashboard/public/playtesting/finkeep/hud-224841-14.png) shows the level 5 crossing. The eighteenth confirmed forest hit at 22:20:54.765 UTC removed the sixth wolf. That places the first level change about 5m 13s after the first input. The database observer started at 1,104 XP. Earlier XP was reconciled from controller actions, quest rewards, level thresholds and kill history.

### Why the middle felt long

The first wolf advanced three counters. At level 4, The Miners’ Return and The Copper Bell paid 170 XP after one more kill. At 22:37:19 the journal was empty with 2,945 XP. At 48 per kill, 38 more kills would leave 4,769. The 39th reached 4,817 at 22:49:44. The interval of about 12m 26s included an inn visit and a client restart. This route used 37 ordinary wolves and two larger lake wolves. A player who returned to Reed could also repeat a delivery.

Combat supplied 92% of the level 4 interval. The remaining three unique quests required level 5. The Forgotten Ruins and The Mountain Expedition then tracked the same packs, eight and twelve kills respectively. Finishing the latter opened Hunt for Fenris. The kill paid 70 XP, dropped an epic material and put the hunt at 1/1. [Bash paid separately](../server/dashboard/public/playtesting/finkeep/boss-pay.png). Two earlier visits to Fenris before accepting the hunt did not pre-complete it.

### What the economy rewarded

- Vale paid 10 gold and 20 XP. The following introduction paid 5 and 10. The market’s two empty stalls left Reed as the first working purchase found.
- Reed’s Fine Pole and bait cost 25 and 2 gold. The balance went from 125 to 98. Fishing once in the courtyard and then 56 times at Grobers Lake gave 49 catches in total, including nine perch, three Moonfin Char and two Gilded Sturgeon. Fishing reached level 9. A single random sample cannot establish drop odds.
- Six perch went to Reed and three to the Elder. Bash also accepted the census. A minnow could become a meal. The same bank supported multiple distinct decisions.
- Selling one pelt and seven fangs at the inn changed 348 gold to 385. Selling and a restart left the saved inventory consistent. Silver has its own stack.
- Gray Pants changed the in-game armor value from 0 to 1. Ordinary bites still took two health and Fenris still took five. The Armory omitted the item bonus. See [PT-007](BUGS.md#pt-007) and [PT-012](BUGS.md#pt-012).

The final payment came at 22:57:07 UTC, 41m 25s after creation started. That ends the level 1–5 route and the dashboard chart.

## Follow-up outside the opening route

These additional observations are separate from the opening results. The two scorecards cover [the change in wolf behavior](sessions/finkeep-after.md) and [later reward rates](sessions/finkeep-routes.md).

A second Six Yellow Perch run finished after 53 casts, with 52 catches. [Reed paid again](../server/dashboard/public/playtesting/finkeep/repeat-paid.png), taking 6,637 XP and 525 gold to 6,757 XP and 585 gold. The number of distinct completed quests stayed at 14. In Briarwood at 23:18:23 the mage reached level 6 with 7,619 XP. The next wolf raised it to 7,643. A previously aggressive level 3 wolf stayed calm on the adjacent square until attacked.

### What the later levels asked for

Between levels 6 and 7, 143 ordinary wolves paid 24 XP each and three Fenris kills paid 56 XP each. That is exactly 3,600 XP. The level changed in Briarwood at 00:01:06 UTC on 19 December, 42m 43s after reaching level 6. The route included 13 circuits with waits for ordinary packs and an earlier check of hostility. There was no new quest directing the route. The three-hit ordinary kills had become routine, with no benefit from the learned damage ranks visible in hit count.

At 30 fps, [LEVEL UP](../server/dashboard/public/playtesting/finkeep/seven-hud.png) was visible for seven samples. The next [loot notification](../server/dashboard/public/playtesting/finkeep/seven-next.png) replaced it approximately 233 ms after it appeared. XP survived. The next kill paid just 12 XP and the [sheet](../server/dashboard/public/playtesting/finkeep/seven-sheet.png) read 31 / 4500.

### Two ways to play at level 7

| Sample | XP | Time | XP/hour in sample | What I counted |
| --- | ---: | ---: | ---: | --- |
| First two level 7 deliveries | 240 | 6m 06s | 2,361 | 74 casts, 66 catches and 120 gold. Each sample starts on the bank and includes the return to that spot. |
| All 15 completed deliveries | 1,800 | 47m 32s | 2,272 | Includes the first two. 563 casts, 516 catches and 900 gold. The median was 37 casts, with a range of 24–51. |
| Five forest circuits | 744 | 16m 04s | 2,780 | 55 ordinary kills and two Fenris kills. The interval starts with the first pack and ends at the last kill, including waits between packs. |

These are observed rates, with time rounded for display. All samples used assisted controller input. Travel between the lake and the forest is excluded. Catch randomness and the initial spawn state matter. The circuits paid 174, 132, 132, 132 and 174 XP. [Fenris returned on circuit five](../server/dashboard/public/playtesting/finkeep/fenris-seven-a.png). Attack serials 597–607 at 00:24 UTC included nine confirmed hits. The final hit moved lifetime XP from 12,125 to 12,167. After the final ordinary wolf the total was 12,215.

The 15 deliveries and 58 kills at level 7 paid 1,800 and 756 XP respectively. The kill count includes one before the circuits. The last save had 13,775 XP, 1,485 gold, 623 fish caught and fishing level 123. An unfinished delivery is excluded from the timing sample.
