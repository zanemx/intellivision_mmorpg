# Crowded room

20 ROM clients · AC + BC · 2026-12-18 · ROM 0.2.0 · `fbb2757aaaec2176d192354926f0cc5958c25548`

We entered the Training Grounds in stages. After the room drained, two warriors took Vale’s trial together and fished the moat. Both could catch fish. Only the last attacker got the dummy credit.

| Category | /10 | Reason |
| --- | ---: | --- |
| First-time player experience | N/A | The opening sequence was scripted for load. |
| Controls | 7 | Grouped inputs produced movement. The earliest directional presses were harder to verify in the crowd. |
| Navigation | N/A | Most clients stayed in one room. |
| Visual readability | 4 | 15P and ROOM FULL were clear. At spawn I could not follow individual heroes in the pile. |
| Combat | 5 | BC’s first hit helped AC finish the dummy. BC received no credit. |
| Quest design | 6 | Separate counters protected progression. The wait for another dummy was unclear. |
| Exploration | N/A | No exploration route in this session. |
| Progression | 7 | Only the warrior who had turned in could cross the gate. |
| Reward satisfaction | 6 | Both players could fish at the same time. The shared kill rewarded one player. |
| World immersion | N/A | This session focused on shared actions. |
| Multiplayer experience | 6 | All five waiting clients entered automatically. Identifying one player among stacked sprites was difficult. |
| Stability | 9 | All twenty clients survived the staggered admission test. No cohort request returned an HTTP error. |
| Performance | 7 | Local play p95 rose from 87 ms at two clients to 236 ms at twenty, including retries. |
| Desire to continue | N/A | The stopping condition was the end of the load test. |

## Captures

- [The HUD reads 15P in the crowded Training Grounds.](../../server/dashboard/public/playtesting/finkeep/packed.png)
- [AC waits with ROOM FULL / RETRYING.](../../server/dashboard/public/playtesting/finkeep/room-full.png)
- [AC enters automatically after a place opens.](../../server/dashboard/public/playtesting/finkeep/accepted-15.png)
- [AC landed the final hit. The Gate Trial reads 1/1.](../../server/dashboard/public/playtesting/finkeep/ac-journal.png)
- [BC hit the same dummy first but stayed at 0/1.](../../server/dashboard/public/playtesting/finkeep/bc-journal.png)
- [A Reed Darter for AC on the first cast.](../../server/dashboard/public/playtesting/finkeep/ac-catch.png)
- [At the next square BC gets NO BITE.](../../server/dashboard/public/playtesting/finkeep/bc-catch.png)

[All sessions](README.md) · [Findings](../BUGS.md) · [Coverage](../COVERAGE.md)
