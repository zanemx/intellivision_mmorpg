# Test plan

Start with [status](STATUS.md). Compare HEAD and dirty files with the last tested revision. Check recent findings before assigning IDs. Use a private checkout or branch, isolated profiles, the local PLAYTEST database and the separate crowd realm. Leave other sessions and real player data alone.

## Per build

1. Read the launch, world and controller notes. Inspect both authored definitions and the code that consumes them. Rebuild with the ROM builder, record hashes and verify the two local health probes.
2. Validate world references, route policy and server tests on a fresh database. Build and test the dashboard. Run the harness tests and verify the generated Markdown.
3. Capture a new player's first actions before using a route planner. Check the visible objective, first reward, blocked and open gates, first level and what the player thinks comes next.
4. Exercise the scenarios below, starting with changed behavior. Capture the screen before, during and after each anomaly. Record the player, time, location, inputs, response, effect and reproduction count.
5. Keep controller runs separate from protocol runs. Use the database read-only to reconcile XP, position, quest state and inventory. Never grant levels, change the clock, inject loot, or alter character state to get through a test.
6. Give each meaningful play session a separate card. Use 0–10 with an observation per category and N/A when the session cannot support a rating. Compare like sessions on distinct builds. Update tracking files and verify all links and assets before closing.
7. Stop only the lab processes you own. Preserve the profiles and progress for resumption. With no new build or useful case left, leave the lab quiet.

## Role scenarios

| Perspective | Test | Evidence that matters |
| --- | --- | --- |
| New player | Character creation, Vale, first attacks, path to the Elder, quest journal | First hint, marker, exact reward and unlocked road |
| Casual | Attack too early, decline an offer, approach danger, die and return | Forewarning, frustration, recovery and saved state |
| Explorer | Try the gates, both banks, indoor stairs, stalls, trainers, inn and boundaries | Distinct routes, environmental changes, landmarks and dead ends |
| Completionist | Accept every unique contract, track counters, compare early and late boss kills, revisit givers | Unlock moments, ready versus paid, and tasks left |
| Min-maxer | Compare reaches, bites, XP and time, perks, gold, food, vendor and armor effects | Measurable change per action, with denominators |
| Adversarial | Rush inputs, cancel destructive prompts, use occupied names, exercise delayed and malformed responses on loopback | No unwanted action, crash, replayed reward or position snap |
| Returning | Relaunch, restart the realm, re-enter and compare sheet, party, position, timers and inventory | Persistent state and expected time-based drift |

## Shared play

- Start two actual clients. Check speaker attribution, identity, colors, head-on movement, shared combat, competing actions, journal independence and fishing. Add a third, relaunch one member, and compare each screen.
- On the audience realm, raise the total to 5, 10, 15, then 20. Check admitted and waiting counts, simultaneous movement, p50/p95, disconnect recovery and a full party list. While selecting an invitation, disconnect a player sorted earlier and then the intended recipient.
- Repeat bounded simultaneous interactions in a new scratch database with HTTP clients. Measure loopback elapsed time separately from server-side processing. Do not infer Internet performance from either.
- Revisit PT-011 first on any party change. Include the three-player sequence with two already in a party. Check that no choice ever acts on a different recipient or leaves a party without intent.

## Progression boundaries

The current scope ends at level 5. Record the first level 5 frame and the time of Bash’s last reward separately. Reconcile combat, unique quests and repeatable XP. A level 5 character can complete the Fenris hunt without entering the next level. Keep subsequent experiments outside the opening scores.
