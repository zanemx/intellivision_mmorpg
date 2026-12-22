# Playtesting status

**19 December 2026 · Closed at 01:07 UTC · Levels 1–5**

- The last tested gameplay commit was `fbb2757aaaec2176d192354926f0cc5958c25548`, ROM 0.2.0. Both rebuilt files matched the shipped hashes.
- ADA earned level 5 in **34m 03s** at 4,817 XP. Bash paid for Fenris at **41m 25s** with 6,171 lifetime XP, 525 gold and 96 silver. All 14 different quests were complete. The [dashboard](http://127.0.0.1:28743/dashboard#playtesting) route and XP chart end here.
- [19 completed sessions](sessions/README.md) include seven play styles, ten focused checks and two separate follow-ups. Total controller time was **2h 04m 40s** in 2h 51m 29s elapsed across the lab. This includes key holds and requested waits. Simultaneous intervals count once. The opening used about 26m 39s of controller time on ADA.
- [Coverage](COVERAGE.md) reached 13/13 rooms, 29/29 directed gates, 10/10 NPCs and 14/14 distinct quests through jzIntv. Two independent cohorts reached 20 clients, one using emulators and one using HTTP. The room admitted 15. Five waiting emulators entered as spaces opened.
- [21 open findings](BUGS.md) include **0 P0 · 2 P1 · 14 P2 · 5 P3**. Selecting a stale invitation can leave your party ([PT-011](BUGS.md#pt-011)). Reconnecting as a spirit can reduce revival health to 4 or 13 HP instead of 50 ([PT-014](BUGS.md#pt-014)). After the copper jobs, the route needed 39 more kills to reach level 5.
- Verification included 148 server tests on two separate runs, 19 harness checks, 11 dashboard tests and a Chrome review across 15 widths. No gameplay fixes, progression grants or public realm traffic.
- **Stopped.** No active test or blocker. The lab retains its isolated SD profiles, database and private traces. Two [follow-ups](PROGRESSION_ANALYSIS.md#follow-up-outside-the-opening-route) reached level 7 before testing stopped. The last ADA save is at Grobers Lake with 13,775 XP. No chapter change or cast against a stale bridge prompt was tested.
- **Next on a new build** recheck the two P1 failures and the level 4 journal gap with fresh level 1–5 characters.
