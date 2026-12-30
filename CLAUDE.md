# Working in this repo

Paralellia is a fantasy MMORPG for the Intellivision, played online
through FujiNet. Read `README.md`, then `docs/PROTOCOL.md` before changing
anything that crosses the network.

## Who owns what

- **Server (`server/`)**: Roger. Changes are welcome but go through a pull
  request he reviews.
- **Client (`client/`) and game design**: Caleb, working with Claude.
  Caleb's design document lives at `docs/GDD.docx` once added; he is its
  only editor.
- **Game content (`world/`)** is shared. Start with the [world authoring guide](world/README.md#add-a-definition)
  before adding maps, NPCs, quests, items, or artwork.

## Adding world content

- Put each static definition in its supported directory under `world/`. Use a
  same-type definition as a template. Name the new file after its permanent
  `snake_case` ID and reference other definitions by ID. Keep per-player state
  in the server's persistence layer.
- For a playable room, assign an unused permanent `area_id`, keep area 1 as
  the starting room, and link an existing reachable gate to a named walkable
  arrival. Author the reverse transition for a return route. The dashboard
  atlas picks up numbered maps automatically.
- Place NPCs in their own YAML and monster spawns in map YAML. Reusing a
  cartridge sprite only needs a reference. For new art, follow the
  [client artwork instructions](client/README.md#add-or-update-sprite-artwork)
  and commit the rebuilt ROM pair.
- Run the [world validation command and tests](world/README.md#validating-world-relationships).
  For a playable change, restart the test realm, verify readiness, and check
  the affected map in the dashboard and emulator.

## Rules

- Work on a branch and open a pull request. Never push to `main`.
- Any change to a route or reply format updates `docs/PROTOCOL.md` in the
  same pull request.
- Put every game endpoint under `/v1/`, including new features. The two
  unversioned probes are `GET /healthz` and `GET /readyz`. Get Roger's
  explicit approval before introducing a new API version or a compatibility
  route. If a proposed change would break an existing ROM, explain what
  players would experience and ask Roger before changing the protocol.
- Check the route policy locally with `server/.venv/bin/python -m unittest
  discover -s server -p test_api_routes.py` from the repo root.
- Run realm integration tests against a new, disposable PostgreSQL database.
  Point `INTV_DATABASE_URL` at it, run `server/migrate.py`, then set
  `PARALELLIA_TEST_DATABASE=1` before running the tests from `server/`.
- Every pull request that changes the ROM raises the patch number of `@@version`
  in `show_splash` (v0.2.1 → v0.2.2). Raise the minor or major number only
  when Caleb or Roger asks. Tell Caleb the new version so he can check the
  splash screen.
- After editing `client/source/*.bas` or a cartridge sprite PNG, rebuild with `tools/build_rom.py`
  (never by calling IntyBASIC directly) and commit the new
  `client/intv-fujinet-controller.bin` and `.cfg` together.
- After a gameplay change, tell Caleb what he should see and give him a
  short emulator test with the buttons to press and the expected result.

## When Caleb pulls the repo

Every successful pull requires a restart of each local game server and ROM
session that was running from this checkout, even if Git says it is already
up to date. If Caleb says he already pulled, do this before testing.

1. Identify this checkout's running servers, ROM windows and launcher-owned
   FujiNet adapters. Record each server's address, port and database, and each
   client's profile, server address and launch options. If nothing was running,
   leave everything stopped.
2. After the pull, close those ROM sessions and stop those server processes,
   including any reload parents. Verify their processes and launcher-owned
   adapters have exited and their listening ports have been released.
   Use the identified processes so other projects and external adapters stay available.
3. Start each previously running server from the pulled checkout with its
   original settings. Wait for `GET /readyz` to return HTTP 200. Then reopen
   each previously running ROM with the same profile and server address,
   using the pulled ROM and its matching `.cfg`.
4. Verify the replacement processes are running and the game windows opened.
   Tell Caleb which commit is running and which servers and profiles restarted.
   Report any restart failure before calling the game ready to test.

## Screen colors

Text color tells players what it is. Follow this on every screen:

- **White (7):** text to read: story, descriptions, names, questions.
- **Yellow (6):** the highlighted choice and screen titles.
- **Red (2):** controls: buttons, disc, keypad keys ("BUTTON: BACK",
  "DISC:MOVE", "CLEAR: BACK").
- **Gray (8):** inactive or empty items, such as an empty character slot.
  Built-in text can't be gray, so use `print_gray` and its GRAM letters.
- **Green (5):** the vine and status lines such as "ONLINE VIA FUJINET".

## Intellivision limits to respect

- The ROM uses JLP RAM. Put new arrays and most new variables in 16-bit
  (`#name`) form so they land in JLP RAM ($8040-$9BFF, about 7,000 words).
  8-bit scratch RAM is 93 of 222 bytes (as IntyBASIC 1.5.1 reports; the
  debounced `CONT.KEY` keypad reader takes 6); keep it for hot scalars.
- `tools/build_rom.py` stops IntyBASIC's startup from clearing JLP RAM past
  $9BFF (doing so erases the FujiNet mailbox) and adds `fujinet = 1` to the
  `.cfg` so the cartridge keeps the mailbox inside JLP's window.
- Code lives at $5000–$6FFF, $A000–$BFFF and $D000–$DFFF (static cartridge ROM),
  plus the character slots and keypad input after the data in the $F000
  window (`ASM ORG $F000`, ending below $FFFF). Story text and the gray
  letters live in the $C040–$CFFF window (`ASM ORG $C040`, part of the JLP
  42K map). Never place anything at $C000–$C03F (it mirrors the STIC) or
  $E000–$EFFF (ECS ROM). Print fixed text of eight or more characters with
  `ASM CALL say_text` followed by `ASM DECLE $200 + position, color`,
  `ASM STRING "TEXT"` and `ASM DECLE 0` (see `say_text`): an unrolled
  `PRINT AT` costs about four words per character, this about one. Free space
  now (v0.2.67): about 24 words at $5000, 41 at $A000 (after the DATA_RETURN
  data), 40 at $C040, 4 at $D000, 46 at $F000, 69 in page 1, 940 in page 2,
  250 in page 3, 98 in page 4, 820 in page 5 and 2,470 in page 6. JLP RAM has
  about 3 words left: check that the last `var_`/`array_` address plus its size
  (RMB) stays at or below $9C00. An array that runs past it overwrites the
  FujiNet mailbox and the title shows FUJINET OFFLINE. Prefer 8-bit variables
  and arrays (scratch RAM) for new small state. New world code can go at
  $5000 or in page 1; new pre-game screens in page 3; anything else in its own
  page of the $7000 window. Page 1 (`ASM ORG $7000:1`; quick chat, parties and
  the server-composed screen viewer) is switched in at startup by writing $7A51 to
  $7FFF and stays in during play. Page 2 (`ASM ORG $7000:2`, about 3,400 words
  free) holds the intro story: `story_entry` writes $7A52 before `GOTO story`, and
  the story leaves through `story_exit`, unpaged code that writes $7A53. The
  story plays once per FujiNet device after connecting (AppKey 4, `STORY_KEY`):
  `characters` jumps to `story_entry` (unpaged, writes $7A52) the first time,
  and `story_exit` returns to `story_seen` in page 3, or to `find_server` after
  REPLAY INTRODUCTION. Page 3
  (`ASM ORG $7000:3`, about 800 words free) holds the title screen (its big
  letters use GRAM 26-38 and 43-61, free until the menus and world redefine them), finding a realm, connecting,
  the character list and hero creation: every `GOTO` into it from unpaged code
  writes $7A53 first, and it leaves only through `slot_screen` ($F000), which
  writes $7A51 so the world and the slot screen's viewer run with page 1.
  Page 4 (`ASM ORG $7000:4`, about 3,000 words free) holds torch light, the
  combat poll's query and fishing text. It is switched in only by small calls
  in unpaged code (`light_block`, `light_check`, `mix_light`, `append_fight`,
  `fish_text`) that write $7A54, call the page-4 procedure and write $7A51
  back. Page-4 code must not draw (draw_cell reaches `spirit_gray` in page 1)
  and asks for a relight through `#relight_due`. It must not make network
  calls either: while `fuji_call` waits it runs `room_frame`, which reaches
  page-1 code. Do the `api_post` in unpaged code and parse the reply in page 4. Put new code that needs no
  page-1 procedure there behind the same kind of call.
  Page 5 (`ASM ORG $7000:5`, $7A55) works like page 4 (same rules): it holds
  `reset_world`, `terrain_art`, `wall_card`, `path_card`, `fire_now` and
  `unbar_40` behind unpaged calls, plus the Intellivoice NPC greetings and the
  music's on/off button (`music_frame`, called by `room_frame` while in the
  world), `find_detour`, `try_corner`, `choose_peer_sprites` and
  `p5_hero_jump` (where Charge or Blink lands the hero; `hero_jump` at $C040
  calls it and redraws) (about 820
  words free). NPC voices: an NPC listed in `client/voices/voices.yaml`
  says its own Inty Voice Lab clip (LPC words in `<npc>.b64`); the rest keep
  the allophone greetings. `tools/build_rom.py` runs `tools/npc_voices.py`,
  which writes the greeting table (included in page 5), `NPC_VOICES`
  (included at the top: a constant used before its CONST becomes a variable)
  and the clips, packed 4,095 words per page into pages 7 to 14 ($7A57,
  $7A58, ...; $7FFF is the page register, so nothing goes there). Page 15
  ($7A5F) holds menu 3's VOICES list (`p15_voice_test`, entered only through
  `voice_test` at $C040, which sets `page_now = 15`; same rules as page 6)
  and its copy of each voice's name, line and clip. Pages 7-10
  hold the 22 clips now, with about 3,200 words free in page 10. Clips play
  through `voice_feed` ($C040), which switches in the clip's page while it
  fills the Intellivoice FIFO and switches `v_back` back in afterwards. To
  add a voice: make the line in Inty Voice Lab (Text to speech, then LPC
  with Coarse 20 ms frames), save the data words as base64 and add the line
  to voices.yaml. The music itself plays from the interrupt (`music_isr`, set
  by `ON FRAME GOSUB` when the title starts) so its tempo never depends on the
  main loop; it and the song data live unpaged at $C040 and use only their own
  variables. It owns PSG channels A and B at half volume; sound effects use
  channel C (noise on C, mixer $1C while noise plays, $38 otherwise). The
  interrupt also plays the short jingles (`#jingle`: 1 a sale's coins, 2 loot,
  3 a quest accepted, 4 a quest done, 5 the trip Home; data at $C040) and ends a side button's
  tick (`m_fx`).
  Page 6 (`ASM ORG $7000:6`, $7A56) holds the server-composed screen viewer
  (stats, party, bag, talents and the map on keypad 8, screens 15-18 composed
  by `server/atlas.py`: `p6_screen_view`, its art loader, `p6_card` and
  `p6_blank_to`). It is entered only through `screen_view` ($C040), which
  writes $7A56 and sets `page_now = 6`; the viewer runs with `in_world` 0 and
  may call unpaged procedures only. The sale screen in page 2 sets
  `page_now = 2` the same way. `api_post` (a small wrapper at $C040 around
  `api_post_raw`) switches page 1 in for every network call and back to
  `page_now` afterwards, because the request builders' trampolines return to
  page 1; `read_map_keys` also returns to `page_now`. Any other trampoline
  returns to page 1, so code in pages 2 and 6 must not call one.
  Keep `DEFINE` source data unpaged (or in page 1 followed at once by
  `WAIT`): the interrupt copies it at vertical blank, possibly while page 4
  or 5 is switched in.
  Code in a page may call unpaged procedures but never another page, and never
  switches its own page (the next instruction would come from the new page).
  The startup write of $7A51 happens
  before anything probes $7000, so the EXEC never sees an empty $7000; keep
  that write ahead of `MODE`. It works in jzIntv. Real FujiNet cartridge
  hardware isn't available yet; keep developing as if bank switching and the
  FujiNet mailbox behave there as they do in jzIntv, and Caleb will test on
  hardware when he has it. A window that overflows runs into the next one without an
  error, so check each window's last address in an as1600 listing (`-l`).
  Code placed after `ASM DATA_RETURN:` is overwritten by the data that
  `ASM ORG DATA_RETURN` puts there.
  Check the `.cfg` after each build: every segment must stay inside these
  ranges. Never put unpaged code at $7000 (the EXEC probes it at boot and the
  game shows a magenta screen) or anything at $9C00–$9F3F (the FujiNet mailbox).
- Don't use `OPTION MAP 2` or higher: its ECS bootstrap hook at $4800
  hangs the bundled Mini EXEC.
- Read controls through `read_pad` (keypad digits from the debounced
  `CONT.KEY`, plus one `#pad_now` snapshot per frame) or `read_input`. Never
  compare raw `CONT1`/`CONT2` codes for keypad keys: a single raw read during a
  press can return a partial code that looks like the disc or a side button.
- Map screens alternate black and the room's `area_ground` color. The $2000
  bit advances the color stack at each light boundary, including across rows.
  The status row (screen row 0) is black and holds your name and (level)
  (0-9), then your health, energy and XP bars (20 pixels each, from pixel 4
  of cards 10, 13 and 16),
  printed by `p4_draw_gauges`. The party's names and bars take map rows 0-3
  at the left. The bars, yours and the party's, share GRAM 26-29
  (2-pixel steps); 30 is the signpost, 31 the woodcutter and 32-33 start your bars at pixel 4 (defined with them on entering a room). Update map artwork through
  `draw_cell` so a lighting change can use the current tile, actor or quest marker.
  `publish_light` applies the changed boundaries together after vertical blank.
  Terrain or heroes in the ground's own color are drawn in black.
  `#xp_cells` (0-10, from the sheet's `XP n / m`) fills the blue XP bar.
- Every `PRINT AT` must stay within its row and below position 240;
  writing past the screen corrupts RAM.
- 8 hardware sprites (0 your hero, always a sprite so it can face left or right (Y bit $0400), 1–2 party members on roads, 3–5 wolves sliding between cards or standing on roads (3–4 at the lake), 5 the lake wolf, 6 the chat "!", 7 bolt or body; other heroes and wolves are cards), 64 GRAM cards (all in use: 26–38 are redefined while
  in the world, so menu art lives at 39 and up; in the world 53–58 are the
  eyes, 59–62 per-room art (inn, Graveyard, drawbridge; in the forest and lake rooms, areas 4–9, the rock mound and honeyweed at 59-60 and the swaying tree's two frames at 61-62) and 63 a spirit's body; see the `DEFINE` calls), 16 colors. Built-in (GROM) text can only use colors 0–7;
  gray text uses the GRAM letters printed by `print_gray`.
