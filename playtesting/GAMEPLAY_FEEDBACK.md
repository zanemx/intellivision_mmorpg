# Would I keep playing?

**Through the hunt for Fenris, yes.** Breaking a dummy opened a real gate. I wanted to know where the road went. Later I wanted to return to the den because I had already seen the huge gold wolf. Bash’s reward felt like a natural stopping point. I could not find another story hook.

This is a single tester’s account of play on `fbb2757`. The [scorecards](sessions/README.md) separate play styles and follow-up tests. Several use the same heroes so I could revisit places with an established save. The scores are judgments tied to those moments. A high stability score on the introduction cannot erase a failure on a later return.

## Where the game worked

| Moment | What I saw | Why I would keep it |
| --- | --- | --- |
| The first three shots | [Vale paid 10 gold and 20 XP](../server/dashboard/public/playtesting/finkeep/reward.png). The north gate opened. | The reward changed where I could go. There was no need to interpret a new stat. |
| One wolf, three jobs | The [journal](../server/dashboard/public/playtesting/finkeep/shared-kill.png) advanced three counters. | It made me want to collect work before leaving town. That planning felt worthwhile. |
| A stop at the water | My pole and bait cost 27 gold. The catch fed the village, settled a census and supplied a meal. | The trip connected three people. Catching a fish gave me a decision about who should get it. |
| Two points of light | On the [dwarf](../server/dashboard/public/playtesting/finkeep/dwarf-dark.png) I saw eyes on the far bank. On the [human](../server/dashboard/public/playtesting/finkeep/human-dark.png) that patch was black. | A tiny graphical difference conveyed danger and made character choice matter. |
| The gold wolf | The named target took nine hits. A claw came from the kill and [Bash’s separate reward](../server/dashboard/public/playtesting/finkeep/boss-pay.png) gave me something to wear. | The quest made a return trip to a familiar room exciting. |

## Where I lost the thread

**The middle of level 4.** After The Copper Bell I had 2,945 of the 4,800 XP needed for level 5. The village offered no new errand. The journal stayed empty over 39 kills on this route. The first shared counter had been a pleasant surprise. The same attacks for the copper shipment, the ruins and the expedition made the different stories harder to remember. Reed’s repeatable delivery was an alternative, with no visible connection to the next milestone.

**The first purchase.** The two market vendors talked about a lack of coin while I had gold to spend. Reed sold useful tackle and Branst gave me a reason to revisit the inn. The armor reward was satisfying to inspect, but equipping it changed neither an ordinary bite nor a Fenris bite. Spending two talent points on Spark also left the attack count unchanged. Learning Sharp Edge raised BEA’s damage rate to 19. Three new wolves still took three hits each. See [PT-002](BUGS.md#pt-002), [PT-007](BUGS.md#pt-007) and [PT-012](BUGS.md#pt-012).

**Playing as a team.** It felt good to put the warrior in front and fire through the gap from behind. A priest could not help a hurt teammate recover, even after spending a point on Gentle Touch. After three hits each, the warrior had taken 60 damage and earned zero XP. On the next kill I reversed the attack order and the entire 66 XP went to the warrior. That made timing the last shot more attractive than taking the dangerous position. [Cooperation scorecard](sessions/finkeep-cooperation.md)

**The walk back.** The gray graveyard told me immediately that I had died. It was harder to find the body from another room. Returning without a disconnect and turning west right away let me escape. Returning after a restart gave me as little as four health. One bite undid the whole walk. [Recovery scorecard](sessions/finkeep-recovery.md)

## A 20-column world

Sixteen colors, small figures and few words can carry a surprising amount of meaning. The quest markers, color change on death, outline of Fenris and eyes in the dark all communicated without another screen. The keypad made aimed attacks precise after Vale explained them. A melee hero needed to stand closer than a caster. A missed attack made that distinction clearer than character creation did.

The same constraints made long names, competing HUD messages and dense party menus expensive. At eight video samples per second I could find the level 5 banner in just one sample before a quest message took over. Both messages need time to be read. Chat and party controls also need to take exclusive ownership of the disc and Enter while open.

## Vanilla World of Warcraft starting zones

This comparison uses documented Classic leveling routes to examine the vanilla opening. It does not compare the time taken by human players. I played the Paralellia side in jzIntv.

| Design question | Finkeep and Wolf Forest | Northshire Abbey | Valley of Trials |
| --- | --- | --- | --- |
| What starts the journey? | Vale’s dummy unlocks the road. | A short introduction leads to kobold and wolf work. | A handoff at the Den leads to boars and the named scorpion Sarkoth. |
| What makes an old place worth revisiting? | A second purpose for the lake catch and a later bounty on Fenris. | Milly’s harvest sends players back into Defias territory for grapes. The manifest leads upstairs in the abbey. | A trainer visit, apples and sleeping peons add other things to notice while hunting. |
| Who gives a reason to move on? | Bash gives the named hunt. Afterward Reed remains available, with no new named route found. | Garrick Padfoot’s bounty pays near the abbey and the next road points toward Goldshire. | The early circuit sends the player back to the Den and out toward other threats. |

For the human sequence see [Judgement’s Northshire route](https://www.warcrafttavern.com/wow-classic/guides/alliance-leveling-guide). The orc and troll sequence follows [Nightfall’s Valley of Trials route](https://www.warcrafttavern.com/wow-classic/guides/horde-leveling-guide). Both are routes a player can choose. Their exact order is optional.

I would borrow Northshire’s change of activity. Send the player into Branst’s existing cellar to inspect a shipment and bring the answer to the Elder. The trip would give the cellar a purpose and bring the player back to a giver before the journal goes quiet. A single marked object, a direction and a short return line fit this display. Keep the compact roads and automatic loot.
