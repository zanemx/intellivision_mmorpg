# Paralellia playtesting

The first report covers levels 1–5 through Hunt for Fenris. Two later checks are grouped separately under Follow-up.

Open **Playtesting** on the [local dashboard](http://127.0.0.1:28743/dashboard#playtesting) for the illustrated route, interactive XP and time chart, scorecards, findings, multiplayer evidence and the Classic comparison. A running game server can serve a checked-in report to signed-in staff without the QA harness or any lab data.

The loopback lab generates a separate local administrator password on each start.
For the field lab, sign in using the contents of the ignored file
`playtesting/state/local/dashboard-28743.key`. The audience lab uses port 28744
and its own key. The automated checks read these files directly. Keep the keys
out of reports and use disposable databases for both labs.

[Status](STATUS.md) · [Sessions](sessions/README.md) · [Bugs](BUGS.md) · [Coverage](COVERAGE.md) · [Player feedback](GAMEPLAY_FEEDBACK.md) · [Progression](PROGRESSION_ANALYSIS.md) · [Recommendations](RECOMMENDATIONS.md) · [Plan](TEST_PLAN.md)

## A private Linux lab

Run from the repository root as an ordinary user. Follow the [Linux client instructions](../client/README.md#one-time-linux-setup) for FujiNet-enabled jzIntv, firmware and SDL2. Install the [server requirements](../server/README.md#start-it) into `server/.venv`. Put PostgreSQL's `initdb`, `pg_ctl`, `psql` and `createdb` on PATH. The controller scripts use Python 3.11+ with Pillow and PyYAML. Video also uses ffmpeg with libx264.

Use a clean build or the bundled ROM. A rebuild needs IntyBASIC and as1600. These commands assume the usual sibling checkouts. Save unrelated ROM changes before building.

```sh
git status --short
git rev-parse HEAD
python3 tools/build_rom.py --intybasic ../IntyBASIC --as1600 "$PWD/../sdk1600/bin/as1600"
sh playtesting/harness/lab.sh setup
sh playtesting/harness/lab.sh serve
```

Keep the server in its own terminal. The cluster under `playtesting/state/local` listens only on a private Unix socket. The field server binds to 127.0.0.1 on 28743. Its observer times requests and records selected replies. The launcher requires a PLAYTEST realm list, uses a private XDG data root, disables the desktop panel and provides a separate loopback FujiNet backend to each emulator. The normal desktop launcher defaults to a public realm. Use the harness for these tests.

In another terminal, start the optional read-only progress log with `server/.venv/bin/python playtesting/harness/watch.py`. The server, progress observer and recorder can be stopped with Ctrl+C. Check readiness and launch a hero in a separate terminal.

```sh
curl -fsS http://127.0.0.1:28743/readyz
python3 playtesting/harness/session.py start scout
python3 playtesting/harness/play.py -p scout '+2 @title e:.22:.7 @story c:.25:1.3 @realm'
python3 playtesting/harness/session.py check scout
```

Open `playtesting/state/local/scout/latest.png` after each command. `@title` also writes `playtesting/screenshots/title.png`. Press Enter on PLAYTEST. Pick a free name at creation and confirm Create. Existing identities see character selection. Read the screen before confirming a choice. A blind repeat of Enter can confirm an irreversible option.

| Input | jzIntv action |
| --- | --- |
| `u d l r` | Disc directions. Walk into an NPC to talk. |
| `e c` | Enter and Clear. Clear also skips the story. |
| `2 4 6 8` | Attack up, left, right, down |
| `1 3 5 7 9 0` | Journal, pause, stance or spell, character sheet, bag, chat and party |
| `r:.36:.5` | Hold right 0.36 seconds, then wait 0.5 |
| `2:.15:.7*3` | Three attack presses with a pause between them |
| `+2 @gate` | Wait two seconds, then save a named frame |

The test-only SDL2 shim reads the displayed pixels and queues physical key equivalents. It never reads or writes cartridge memory. `session.py check` checks the launcher lock, SDL heartbeat and frame capture. A responsive SDL loop can still be stuck on a connection screen. Inspect the frame, recent HTTP replies and the launch log too. The route driver stops on stale rosters, failed crossings, unexpected deaths or repeated lack of progress.

### Record, resume and reset

```sh
python3 playtesting/harness/record.py scout 30
python3 playtesting/harness/record.py scout 30 --also guest
python3 playtesting/harness/record.py scout 55 --fps 30 --when-xp ADA 11145 --timeout 600
python3 playtesting/harness/session.py restart scout
python3 playtesting/harness/session.py fresh scout
python3 playtesting/harness/session.py stop scout
```

Record in a separate terminal. Video contains the ROM image with no audio. The default is 8 fps. Use `--also` to record other running clients concurrently. The third example waits for at least 11,145 XP on ADA, then records a 55-second sample at 30 fps. For a turn-in, add `--perch 6` to require six fish as well. Each clip has a JSON file with capture timestamps.

Restart keeps the same SD identity. **Fresh** creates and starts a new suffixed profile, prints the name and leaves all existing saves alone. Use the printed name to stop it. To repeat a known sequence, copy the relevant JSON lines from `playtesting/logs/scout.jsonl` to an ignored trace, verify the starting screen and run the following.

```sh
python3 playtesting/harness/session.py replay scout --trace playtesting/logs/route.jsonl --preserve-idle
```

Replay reproduces key order, holds, waits and optionally pauses between commands. It cannot force random loot, wall-clock light, server timing, other players or monster positions. Use a fresh profile and an unused name for creation runs. Keep profile directories, key files, request logs and videos private. Set aside any local state needed to reproduce a finding. Stop clients and both servers before `sh playtesting/harness/lab.sh stop-db`. A subsequent setup reuses this lab.

### Assisted routes and independent checks

`trail.py` reads the checked-in terrain and the same combat rosters sent to the ROM, including enemies hidden at night. Its decisions are assisted. It sends only keys. Room IDs represent adjacent gates, coordinates are open floor cards, `one` stops after one ordinary kill, `ordinary` skips Fenris and `hunt` engages the room. Add `--melee` for a warrior. The following example assumes a caster named ADA at the open training gate.

```sh
python3 playtesting/harness/trail.py -p scout -n ADA 2 3 4 one '@first-hunt'
python3 playtesting/harness/audit.py
python3 playtesting/harness/duration.py playtesting/logs/scout.jsonl
```

For a ranged hero at level 6 in Forest Entrance, `circuit.py scout ADA --level 7 --rounds 1` runs at most one four-room circuit, waiting for respawns. For a hero facing north from card (6,6) at Grobers Lake, `fish.py scout ADA 6 --casts 60` casts until six perch or the budget. After the unique quests, `reed.py scout ADA --deliveries 1` can also complete the dialogue with Reed. Check the saved frame and the current perch count before resuming. Never start two drivers on the same profile.

Run `python3 playtesting/harness/progress.py ADA` to read recorded XP changes, or append `--profile scout` to include completed delivery samples. The first row begins at the first observer reading. Check for gaps before treating an XP change as one reward. For the next report, enter elapsed seconds since the first input in each progression row. The dashboard derives the time spent on each level and the cumulative XP from those rows.

## Shared play

For paired input, run two profiles and use `python3 playtesting/harness/together.py 'scout=r:.15:.6 @right' 'guest=l:.15:.6 @left'`. Check the frames for both heroes. To simulate a single bad reply, put the word `delay` or `invalid` into `playtesting/state/local/fault-ADA` and make one move with ADA. The field observer consumes the flag on the next matching ordered play request, delays the reply by 650 ms or replaces its bytes with question marks. Server state can already have advanced. Verify the retry and the final position.

For the lake fight with BEA on (15,8) and FDA on (14,8), wait for a natural respawn while both recover and use the following command. Check that both are level 1, with room for several 20 HP bites. Use `--first warrior` to swap their order on the next run. The driver stops if the warrior has less than 81 HP when the wolf appears. A live fight can still kill a test character.

```sh
python3 playtesting/harness/lake.py --warrior drift BEA --caster edge FDA --first caster --prefix retest --video
```

For real emulator cohorts, start `sh playtesting/harness/lab.sh audience` in another terminal. It creates a separate local database and binds to port 28744. Use the reserved bench profiles only on this realm. Check CPU and memory before increasing the cohort. Start with two, then repeat the start and move steps for 5, 10, 15 and 20.

```sh
python3 playtesting/harness/players.py start 2 | tee -a playtesting/logs/bench.log
python3 playtesting/harness/players.py move 2 | tee -a playtesting/logs/bench.log
python3 playtesting/harness/metrics.py
python3 playtesting/harness/players.py stop 20
```

To replay the bridge check, start the first three bench players. Position A and B with the controller in the two bridge lanes at (9,9) and (10,9). Keep C on the bank at (11,7) as a control. Move C to (9,7) instead to test an occupied landing. Run `python3 playtesting/harness/bridge.py dusk` to observe their return at nightfall. Separate any overlapping heroes and verify that A and B are on the north bank at (9,7) and (10,7).

Run `python3 playtesting/harness/bridge.py dawn` for four timed steps on A while B opens the bag. Use `cross` on a different dawn for two walkers and one observer. Each run waits for the next matching natural change at least 20 seconds away and saves 55 seconds of frames at 5 fps per emulator. Compare `state/local/phase-<timestamp>/index.jsonl` offsets with the key logs and audience responses. The first visible plank can arrive before the redraw has finished.

For supplemental **HTTP simulation**, run `server/.venv/bin/python playtesting/harness/crowd.py`. It uses a fresh local database and the repository's test server. It cannot target a remote host. The instrumented realm measures ASGI processing. The simulation measures the caller's elapsed request time. Keep these samples separate.

## Adding another report

1. Record the tested gameplay commit, scope and elapsed time in [status](STATUS.md). Check the existing [bug IDs](BUGS.md) first. Copy only reviewed images into a new folder under [dashboard evidence](../server/dashboard/public/playtesting/). Use a short lowercase report ID with dashes.
2. Prepend a report to [reports.json](../server/dashboard/public/playtesting/reports.json), newest first. Reuse a session ID when repeating a comparable test. Mark the seven standard perspectives with `"playStyle": true` for the side-by-side comparisons. Leave the field off for focused tests. Mark work outside the main route with `"followup": true`. Use the ordered categories at the top of that file. Each rating is a number from 0 to 10 or `null` with a reason. The dashboard shows the change from the most recent matching session on a different commit.
3. Each report owns its open findings, captions, route and measured cohorts. The build hash applies to every issue and session. Keep IDs stable across retests, retain historical reports and document any resolved issue in the new coverage notes. Reference every screenshot by its basename. Omit raw credentials, request bodies and invitation handles.
4. Regenerate the Markdown and run the checks below. The server serves reports as static files. Rebuild the checked-in dashboard bundle whenever its JavaScript source changes. Open `/dashboard#playtesting` and check narrow and wide layouts, links, scorecards, filters and the evidence viewer.

```sh
python3 playtesting/harness/export.py
python3 playtesting/harness/export.py --check
python3 -m unittest discover -s playtesting/harness
sh playtesting/harness/lab.sh smoke
npm --prefix server/dashboard test
npm --prefix server/dashboard run build
git diff --check
```

Smoke tests create a new local database on every run. The generated bug ledger reflects the newest report. The session index includes every report. Edit the JSON source and regenerate to avoid drift.

For browser verification with Playwright available to Node, run `node playtesting/harness/dashboard.cjs` while the local lab is serving. Set `CHROME_BIN` to an installed Chrome executable to use it. This checks widths from 320 to 1366 px, report navigation, screenshots, scorecards, issue search, retry behavior and a temporary earlier-build comparison in the browser.
