# Open playtest findings

18–19 Dec 2026 · ROM 0.2.0 · `fbb2757aaaec2176d192354926f0cc5958c25548`

**P0** 0 · **P1** 2 · **P2** 14 · **P3** 5

P0 covers data loss or blocked play, P1 a major failure, P2 gameplay or usability and P3 polish. These are observations on the tested build. None was fixed during playtesting.

- [P1 · PT-011](#pt-011) An invitation can remove you from your own party
- [P1 · PT-014](#pt-014) Reconnecting as a spirit overwrites resurrection health
- [P2 · PT-001](#pt-001) Two heroes can occupy the same card
- [P2 · PT-002](#pt-002) Spark and Sharp Edge improve the sheet but leave damage fixed
- [P2 · PT-006](#pt-006) Level 4 runs out of directions
- [P2 · PT-007](#pt-007) Armory omits worn armor and the warrior’s talent bonus
- [P2 · PT-008](#pt-008) Accepting a party invite also casts a line
- [P2 · PT-009](#pt-009) Cycling chat phrases moves the speaker
- [P2 · PT-010](#pt-010) Party actions scroll out of sight
- [P2 · PT-012](#pt-012) Wearing armor leaves every bite unchanged
- [P2 · PT-013](#pt-013) A loot or quest message cuts off LEVEL UP
- [P2 · PT-015](#pt-015) One idle hero can block an entire exit
- [P2 · PT-016](#pt-016) The bag guide understates how many items will be lost
- [P2 · PT-017](#pt-017) The priest is introduced as a healer but has no healing action
- [P2 · PT-018](#pt-018) All party XP goes to the last hit
- [P2 · PT-021](#pt-021) The same bridge is open for one player and underwater for another
- [P3 · PT-003](#pt-003) Both market vendors say the realm has no coin
- [P3 · PT-004](#pt-004) The fishing guide points to the wrong key
- [P3 · PT-005](#pt-005) Fixed-width labels end mid-word
- [P3 · PT-019](#pt-019) Stance changes have no combat effect and the HUD gives no hint
- [P3 · PT-020](#pt-020) The title and the dashboard spell the game differently

## PT-011

**P1 · An invitation can remove you from your own party**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Party actions and presence
- **Hero** A and D in a party, C nearby. All level 1 warriors.
- **Zone** Training Grounds
- **Frequency** 3/3 changes to an open roster. Two wrong recipients and one unintended party exit.

### Reproduce

1. Bring A, C and D to the same room. Form a party with A and D.
2. On D open 0 → Party. Highlight Invite C and leave the menu open.
3. Quit C and wait for its presence to expire (over ten seconds). With Invite C still selected, press Enter.

**Expected** Invite only the named hero. If that hero left, refresh the list and ask for a new selection.

**Observed** The selection still read INVITE C. Enter replied YOU LEFT THE PARTY and dissolved the pair. In larger groups, selecting B invited BA and selecting C invited D when an earlier name left.

**Likely cause** server/screens.py rebuilds the sorted room_heroes list on submit. party_screen interprets the old index against the new list. An index past the last hero becomes Leave.

**Recommendation** Bind the action to a stable recipient and a separate explicit Leave command. Reject stale choices, refresh the list and cover departures, arrivals and reorderings.

### Evidence

- [With C gone, D still sees INVITE C highlighted above Leave Party.](../server/dashboard/public/playtesting/finkeep/d-still-c.png)
- [Enter removes D from the two-person party.](../server/dashboard/public/playtesting/finkeep/d-after-change.png)
- [Earlier, A highlighted C while B was leaving the room.](../server/dashboard/public/playtesting/finkeep/still-c.png)
- [The reply names D.](../server/dashboard/public/playtesting/finkeep/small-mismatch.png)
- [D’s own screen confirms receipt.](../server/dashboard/public/playtesting/finkeep/d-received.png)

```text
23:08:51 UTC · /screen/7/2/0 · B selected, BA invited
23:09:28 · /screen/7/1/0 · C selected, D invited
23:09:39.004 · /screen/6/0/1 · >INVITE C, LEAVE PARTY below
23:09:55.609 · /screen/7/1/0 · YOU LEFT THE PARTY
```

## PT-014

**P1 · Reconnecting as a spirit overwrites resurrection health**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Character persistence and death recovery
- **Hero** BEA L1 warrior, Will 10, defeated at (144,64), corpse intact
- **Zone** Grobers Lake, east bank
- **Frequency** 2/2 reconnects after presence expired restored 13 or 4 HP. Both uninterrupted returns restored 50.

### Reproduce

1. Let the east-bank wolf defeat the warrior. As a spirit walk back to the lake. Stop one card west of the body.
2. Close the emulator, wait over ten seconds for presence to expire, then reconnect with the same profile.
3. Step right onto the body. Check HP on that first reply, before a bite. Repeat the return without disconnecting.

**Expected** Touching the body should restore half health (50) as specified in docs/PROTOCOL.md. Offline time should not change the revival amount.

**Observed** After a restart in the village, BEA revived at 13 HP. After restarting beside the body, BEA revived at 4 HP. One 20-damage bite immediately sent the hero back. Staying online restored 50 HP on the same card.

**Likely cause** In server/main.py sync_room first writes 50 HP and clears corpse_area. The next offline-recovery block now sees a living hero and writes health computed from the pre-revival value of zero. The shorter wait produced a smaller result.

**Recommendation** Resolve resurrection once, consume any pending offline recovery and start the new health clock at 50. Test reconnects before and after presence expiry and a normal return to the same body.

### Evidence

- [A restarted client shows BEA one step west of the body.](../server/dashboard/public/playtesting/finkeep/spirit-logged.png)
- [The first visible health is 4.](../server/dashboard/public/playtesting/finkeep/short-restore.png)
- [Restarting farther away restored 13 HP.](../server/dashboard/public/playtesting/finkeep/rise-lake.png)
- [The uninterrupted control shows 50 HP at the same spot.](../server/dashboard/public/playtesting/finkeep/normal-risen.png)

```text
Grobers Lake · /play/005/144/064 · HP in first three digits after %
23:26:05.115 UTC · reconnect s=414 → %0131004150
23:26:54.957 · continuous s=462 → %0501004630
23:27:49.808 · offline boundary saved for second reconnect
23:28:04.866 · reconnect s=507 → %0041005080
23:28:07.459 · RELOAD → Graveyard
23:28:46.308 · continuous s=554 → %0501005550 · survived by retreating west
```

## PT-001

**P2 · Two heroes can occupy the same card**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Movement and party rendering
- **Hero** ADA L3 mage and BEA L1 warrior at the crossroads. Warriors A, B and C at level 1 on the drawbridge.
- **Zone** Village Exterior and Training Grounds
- **Frequency** 3/3 simultaneous arrivals in the village. 2/2 nightfalls, first with two players in one lane and then with one already on the bank. No overlap in the separate control with both return cards free.

### Reproduce

1. Form a party. Put ADA above and BEA below the open tile between Bash and the Elder.
2. Press down and up together. Let both clients poll, then move apart and repeat.
3. For the nightfall case, leave two heroes on cards (9,10) and (9,8) in the Training Grounds. Wait for the bridge to rise. Restart one emulator without moving the other hero.
4. Repeat with A waiting at (9,7), C on the left lane (9,9) and B on the right (10,10). Leave all controls idle through the transition.

**Expected** Each hero should finish on a separate walkable card.

**Observed** Both profiles saved (72, 40). The two silhouettes merged, with a different hero on top on each screen. Walking apart restored visibility. With no input at dusk the bridge sent both warriors to (72,56). Reconnecting A kept them stacked. One sideways step by B separated them. In the three-player test the left lane sent C onto A’s occupied spot. B arrived next door. The HUD showed 03P over two visible player figures until C moved.

**Likely cause** In server/main.py, sync_room checks the path but only uses peer positions to choose a spawn. Both clients can see an empty tile before either move arrives. The bridge routine also chooses the first walkable tile due north without reserving distinct destinations.

**Recommendation** Resolve the second arrival under the room lock and return an explicit collision outcome. Keep local movement responsive and test delayed replies. At dusk reserve a free bank tile for each player, including anyone already fishing there.

### Evidence

- [ADA’s view of the merged sprites.](../server/dashboard/public/playtesting/finkeep/meet-a.png)
- [BEA’s view of the same tile.](../server/dashboard/public/playtesting/finkeep/meet-b.png)
- [A and B before nightfall, two spaces apart on the same lane.](../server/dashboard/public/playtesting/finkeep/span-pre-a.png)
- [B is closest to the bank. A is at the far end.](../server/dashboard/public/playtesting/finkeep/span-pre-b.png)
- [After the drawbridge lifts, 02P is visible but there is only one figure on the bank.](../server/dashboard/public/playtesting/finkeep/shore-idle-a.png)
- [A rejoined in the same spot. The bank still shows one figure.](../server/dashboard/public/playtesting/finkeep/shore-rejoin-a.png)
- [After B presses Right, both figures are visible again.](../server/dashboard/public/playtesting/finkeep/two-shore-b.png)
- [Three warriors just before dusk. A is already on the bank. B and C stand on the two different bridge lanes.](../server/dashboard/public/playtesting/finkeep/bridge-bank-before.png)
- [A sees two figures and 03P. A and C share the left spot and B has the right.](../server/dashboard/public/playtesting/finkeep/bridge-stack.png)
- [From B’s side, only one gray figure is visible on the left.](../server/dashboard/public/playtesting/finkeep/bridge-third.png)
- [C moves north from the bank and all three player figures are visible again.](../server/dashboard/public/playtesting/finkeep/bridge-clear.png)
- [In the control case A and B are on different bridge lanes and C stands clear of both landing cards.](../server/dashboard/public/playtesting/finkeep/lanes-before.png)
- [All three figures remain distinct at night. Both return tiles were free.](../server/dashboard/public/playtesting/finkeep/lanes-after.png)

```text
22:30:38.064 BEA → /play/003/072/040 s=240
22:30:38.157 ADA → /play/003/072/040 s=295
Roster A3+2B3+0 · both x72 y40
Repeated 22:30:45 and 22:30:48 UTC
22:50:46 · 15 admitted in the Training Grounds
A + CA (24,32) · C + AA (80,32) · DA + EB (80,24)
19 Dec UTC · audience · two ROM clients
00:14:59.899 · B310A350 · x=72, y=64 and 80
00:15:00.134 and .316 · RELOAD
00:15:02.020 · A3/0B3/0 · both x=72 y=56
00:15:51.933 · B3/0A3/0 after A restarted
00:16:06 · A (72,56), B (80,56) after Right
00:34:59 UTC · A (72,56), B (80,80), C (72,72)
00:35:00.074 · C RELOAD
00:35:00.166 · A3/0B550C3/0
00:35:02.554 · A3/0B5/0C3/0
00:35:35 · A (72,56), B (80,56), C (72,56)
00:55:00.815 · C7/0A3/0B5/0 · all three on separate cards
```

## PT-002

**P2 · Spark and Sharp Edge improve the sheet but leave damage fixed**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Talents and combat
- **Hero** ADA L3 mage with Spark 2/3 and BEA L2 warrior with Sharp Edge 1/3
- **Zone** Pine Hollow and Fenris Den
- **Frequency** Three of three fresh wolves per class took three confirmed hits after learning the talent.

### Reproduce

1. Fight ordinary wolves as a mage, then open 7 → Talents → Enter.
2. Learn Spark twice. Check Combat and attack fresh wolves again.
3. Repeat as a warrior with the first rank of Sharp Edge. Count confirmed hits separately from button presses.

**Expected** A displayed combat bonus should have a documented effect or be marked inactive.

**Observed** The mage gained +4 Magic and the warrior’s damage rate changed from 18 to 19. All six ordinary wolves still took three confirmed hits each.

**Likely cause** server/screens.py adds bonuses to the sheet. Forest.attack in server/combat.py subtracts a fixed two health on every hit.

**Recommendation** Mark inactive bonuses clearly until combat uses them. Add a behavioral check for the first talent point before tuning numbers.

### Evidence

- [Combat lists +4 Magic after two ranks of Spark.](../server/dashboard/public/playtesting/finkeep/combat2.png)
- [The tree records rank 2 and zero remaining points.](../server/dashboard/public/playtesting/finkeep/spark2.png)
- [Before learning Sharp Edge, BEA’s damage rate is 18.](../server/dashboard/public/playtesting/finkeep/edge-before.png)
- [BEA spends the only available point on Sharp Edge.](../server/dashboard/public/playtesting/finkeep/edge-one.png)
- [The combat sheet immediately shows 19 damage rate. Ordinary wolves still take three hits.](../server/dashboard/public/playtesting/finkeep/edge-after.png)
- [BEA reached 8/8 and 2/2 after a third pack.](../server/dashboard/public/playtesting/finkeep/edge-wolves.png)

```text
22:34:43 and 22:34:44 UTC · /screen/8/1/0 → ranks 1, 2
Pine Hollow · confirmed results 9 8 7 / 9 8 8 / 7 6 6
6 HP per ordinary wolf · fixed 2 damage
19 Dec UTC · BEA · confirmed melee hit = result 6
Before · Fenris Den, serials 756, 757, 759 and 767, 768, 770
After · Pine Hollow, serials 800–802, 808–810 and 817–819
XP 479 → 542 → 605 → 668
```

## PT-006

**P2 · Level 4 runs out of directions**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Pacing and quest discovery
- **Hero** ADA L4 mage, 11 quests complete
- **Zone** Village Exterior and Wolf Forest
- **Frequency** 1 full route, both village contacts checked

### Reproduce

1. Finish Vale, the village hunts, the fishing jobs and the two copper follow-ups before level 5.
2. Open the journal and talk to the Elder and Bash again. Check the XP bar on 7.

**Expected** Point to a reachable next goal or say when to return for more work.

**Observed** The journal was empty. Neither contact hinted at the next unlock. The Copper Bell left 1,855 XP to earn. Even 12 kills later, the level bar read 821/2,100. It took 39 kills in total. The level-up finally supplied a clear hint to visit Bash.

**Likely cause** All three remaining quests require level 5. A level 4 hero earns 48 XP per ordinary wolf. The next two jobs send players to the same packs. Reed’s repeatable delivery remained an alternative. The 39 kills describe this route.

**Recommendation** Let the Elder preview the survey at level 4. Give the player a destination or an errand that uses another room before asking for another hunt.

### Evidence

- [The journal has no active quests.](../server/dashboard/public/playtesting/finkeep/empty-four.png)
- [The Elder offers a farewell.](../server/dashboard/public/playtesting/finkeep/elder-four.png)
- [Bash mentions the bells, with no new objective.](../server/dashboard/public/playtesting/finkeep/bash-four.png)
- [After a forest circuit and one lake wolf, the bar was still below halfway.](../server/dashboard/public/playtesting/finkeep/xp-four.png)
- [A few seconds later the HUD points back to Bash.](../server/dashboard/public/playtesting/finkeep/level-five.png)

```text
22:37:19 UTC · 2,945 lifetime XP · 11 complete
22:42:24 · journal → L0
22:42:34 · Elder → Safe travels, hero.
22:42:39 · Bash → Hear those bells? The flock’s out!
22:42:46 · 3,521 lifetime XP · 821/2,100
```

## PT-007

**P2 · Armory omits worn armor and the warrior’s talent bonus**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Dashboard Armory and character sheet
- **Hero** ADA L5 mage in Gray Pants, BEA L1–2 warrior wearing Leather Armor, then Sharp Edge 1/3
- **Zone** Village Exterior and Copper Bell Inn
- **Frequency** 2/2 equipped heroes for armor. BEA’s damage rate also differed after learning Sharp Edge and restarting.

### Reproduce

1. Open a warrior with starter armor or equip Bash’s Gray Pants after the hunt.
2. Use 7 → Combat. Open the same saved hero in the dashboard Armory and refresh.
3. Spend a warrior point in Sharp Edge at level 2, restart and repeat with Damage rate.

**Expected** A saved stat should match the cartridge, with any difference between base and modified values labeled.

**Observed** Both heroes show 1 armor on the cartridge. Both Armory pages and both JSON profiles return 0. ADA’s pants have left the bag and are present in the legs slot. After reconnecting at 768 XP, BEA’s cartridge read 1 Armor and 19 Damage rate. The Armory read 0 and 18.

**Likely cause** The Armory uses character_sheet in server/main.py. The game’s combat page in server/screens.py separately adds worn gear and learned talent bonuses.

**Recommendation** Compute the displayed stats in a shared read path. Compare them for an equipped hero with one learned rank after reconnecting.

### Evidence

- [ADA’s Combat page with 1 armor.](../server/dashboard/public/playtesting/finkeep/armor-after.png)
- [Chrome, ADA’s Armory profile with 0 armor.](../server/dashboard/public/playtesting/finkeep/armory-ada.png)
- [BEA’s Combat page with 1 armor.](../server/dashboard/public/playtesting/finkeep/bea-armor.png)
- [Chrome, BEA’s Armory profile with 0 armor.](../server/dashboard/public/playtesting/finkeep/armory-bea.png)
- [The combat sheet immediately shows 19 damage rate. Ordinary wolves still take three hits.](../server/dashboard/public/playtesting/finkeep/edge-after.png)
- [Chrome Armory at 768 XP shows BEA with 0 Armor and 18 Damage rate. The cartridge still reads 1 and 19 after reconnect.](../server/dashboard/public/playtesting/finkeep/talent-armory-bea.png)

```text
22:57 UTC · ADA slot 2 gray_pants 20/20
22:58 UTC · BEA slot 1 leather_armor 20/20
GET /v1/armory/ADA → armor 0 · XP 6171
GET /v1/armory/BEA → armor 0 · XP 20
Both Combat screens → ARMOR 1
19 Dec 00:10 UTC · BEA relaunch
GET /v1/armory/BEA · level=2 experience=768 armor=0 damage_rate=18
ROM 7 → Combat · ARMOR 1, DAMAGE RATE 19
```

## PT-008

**P2 · Accepting a party invite also casts a line**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Controller input, party and fishing
- **Hero** FDA L1 priest facing the moat, invited by BEA
- **Zone** Training Grounds moat
- **Frequency** 3/3 accepts with holds of 290, 150 and 100 ms. Clear declined without casting.

### Reproduce

1. Face south from the north bank until ENTER TO FISH appears.
2. Have another player invite you. With JOIN PARTY? visible, press Enter once.
3. Wait for the line animation, then leave the party and repeat with a short tap.

**Expected** The invitation should consume Enter. Fishing should require a new press.

**Observed** FDA joined and cast in the same action. The first catch advanced the priest’s fishing level. Two subsequent casts missed.

**Likely cause** In client/source/fujinet-controller.bas, room_frame calls attack_input before step_local. The shore action can queue a shot before try_start_move handles the invitation.

**Recommendation** Give an open invitation priority over the fishing action and require release before casting. Test short taps, held presses and Clear on both banks.

### Evidence

- [The party invitation and fishing prompt are both visible.](../server/dashboard/public/playtesting/finkeep/shore-join2.png)
- [One 150 ms press turned FDA white and cast the line.](../server/dashboard/public/playtesting/finkeep/cast2.png)

```text
22:59:53.652 UTC · POST /party/1
22:59:53.947 · FDA d=6 s=025 · catch
23:00:50.066 · /party/1 then d=6 s=035
23:01:13.521 · /party/0 · no cast
23:01:22.721 · /party/1 then d=6 s=036
```

## PT-009

**P2 · Cycling chat phrases moves the speaker**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Controller input and quick chat
- **Hero** FDA L1 priest in an open lane, BEA in party
- **Zone** Training Grounds
- **Frequency** 6/6 three-tap sequences, including one canceled with Clear. No movement on a resend or single tap.

### Reproduce

1. Stand where both adjacent cards are open. Press 0 for 330 ms and wait 750 ms.
2. Tap Right three times, each held 170 ms with 300 ms between presses. Watch your feet and send with Enter.
3. Repeat to the left. Try Clear instead of Enter and compare the saved position.

**Expected** The disc should select phrases without moving the hero.

**Observed** The priest stepped one card in the direction of the third tap, including on Clear. The speech and party colors were correct. After restarting the ROM the extra step was still saved.

**Likely cause** A room poll overlapped the third press. In fujinet-controller.bas, modal_input polls every 100 frames. fuji_call can run room_frame and step_local while the strip is open. The release guard in chat_done comes later.

**Recommendation** Keep room updates live while suppressing local map input throughout the strip. Check taps on each side of a keepalive and close with both Enter and Clear.

### Evidence

- [FDA starts on the bridge centerline.](../server/dashboard/public/playtesting/finkeep/pre-3.png)
- [The third tap selects HEAL ME.](../server/dashboard/public/playtesting/finkeep/menu-3.png)
- [The message appears and the white priest is one card east.](../server/dashboard/public/playtesting/finkeep/said-3.png)
- [Cycling back to COME HERE also returns FDA to the center.](../server/dashboard/public/playtesting/finkeep/said-4.png)

```text
23:06:05.617 UTC · /play/001 poll during third tap
23:06:06.131 · /say/5 then s=039 x80 → 88
23:06:12.493 · /say/2 then s=040 x88 → 80
23:06:19.180 · s=041 x80 → 88
23:06:31.919 · Clear, no /say, s=042 x88 → 80
```

## PT-010

**P2 · Party actions scroll out of sight**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Party screen layout
- **Hero** A and B, L1 warriors in a party, 15 heroes in room
- **Zone** Training Grounds
- **Frequency** 3/3 selections beyond the sixth visible row had no highlight. Both actions tested on hidden rows executed.

### Reproduce

1. With two heroes in a party, fill the room to 15. Open 0 → Party.
2. Move past the sixth visible invitation. On the eighth choice press Enter.
3. Go back, press Down once more and press Enter again.

**Expected** Each selected target and Leave Party should stay visible. All eligible heroes should be reachable.

**Observed** The cursor disappeared. The eighth choice sent an invite to CB. The ninth left the party. Neither action appeared in the list. The last six names in the room could not be reached.

**Likely cause** server/screens.py limits room_heroes to eight, advertises nine choices with Leave, then slices the whole screen to eleven rows. Two party members leave room for only six visible choices.

**Recommendation** Page the list around the cursor, reserve a fixed Leave row and exclude current members from invitations. Cover all 15 occupants and all party sizes.

### Evidence

- [C is the last visible invitation.](../server/dashboard/public/playtesting/finkeep/bench-next.png)
- [The selection continues but the cursor is gone.](../server/dashboard/public/playtesting/finkeep/bench-missing.png)
- [Enter invited CB, a name absent from the list.](../server/dashboard/public/playtesting/finkeep/bench-invisible.png)
- [One more step reveals no Leave option.](../server/dashboard/public/playtesting/finkeep/roster-leave.png)
- [Enter on the last invisible row left the party.](../server/dashboard/public/playtesting/finkeep/roster-left.png)

```text
23:07:51 UTC · /screen/6/0/5 → INVITE C
23:07:52–54 · /screen/6/0/6 and /7 → W197, no cursor
23:07:54.448 · /screen/7/7/0 → INVITE SENT CB
23:08:04.914 · /screen/6/0/8 → no cursor
23:08:20.245 · /screen/7/8/0 → YOU LEFT THE PARTY
```

## PT-012

**P2 · Wearing armor leaves every bite unchanged**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Gear and incoming damage
- **Hero** ADA L5 mage before and after equipping Gray Pants
- **Zone** Fenris Den and Forest Entrance
- **Frequency** 2/2 unarmored and 4/4 armored Fenris bites dealt five damage. Six armored bites in the forest still dealt two.

### Reproduce

1. At level 5, inspect Combat before equipping leg armor. Let Fenris bite and note the health changes.
2. Finish Hunt for Fenris. Equip Gray Pants and verify Armor 1.
3. Return to the same creature after it respawns. Compare health, then stand beside an ordinary wolf.

**Expected** A defensive reward should protect its wearer or explain the conditions for mitigation.

**Observed** The pants appeared in the legs slot at 20/20. Armor became 1. Fenris still dealt five and the smaller wolf still dealt two. There was no sign of protection.

**Likely cause** Forest.bite in server/combat.py subtracts the monster’s attack from health. The method does not read equipped armor. This also occurs when the ROM shows the bonus correctly.

**Recommendation** Describe whether armor is active. Test damage with and without the first armor reward against the same monster before selecting a mitigation rule.

### Evidence

- [Before the reward, the second bite left 87 HP.](../server/dashboard/public/playtesting/finkeep/fenris-bare.png)
- [Gray Pants in the legs slot, at 20/20 durability.](../server/dashboard/public/playtesting/finkeep/legs-real.png)
- [After equipping the pants, Fenris still takes five per bite.](../server/dashboard/public/playtesting/finkeep/fenris-geared.png)
- [At level 5, standing beside an ordinary wolf costs two HP per bite.](../server/dashboard/public/playtesting/finkeep/bitten-five.png)

```text
22:56:21–22 UTC · before pants · Fenris 97 → 92 → 87 HP
23:06:51–54 · wearing pants · Fenris 94 → 89 → 84 → 79 → 74
23:13:28–33 · ordinary wolf 100 → 98 → 96 → 94 → 92 → 90 → 88
```

## PT-013

**P2 · A loot or quest message cuts off LEVEL UP**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** HUD and progression feedback
- **Hero** ADA crossing levels 5, 6 and 7 at 4,817, 7,619 and 11,219 XP
- **Zone** Pine Hollow and Briarwood
- **Frequency** 3/3 recorded level gains on wolf kills. Samples at 8, 8 and 30 fps.

### Reproduce

1. Earn enough XP for the next wolf to trigger a level. Stay on the map.
2. Kill a wolf that also produces a quest hint or loot notification.
3. Watch the top line at normal speed, then step through the recording.

**Expected** Give the level announcement enough time to read and then show the reward or new destination.

**Observed** LEVEL UP LV5 survived for one sampled frame before QUEST: BASH. LEVEL UP LV6 survived for two before +1 SILVER. Both levels were saved correctly. At level 7 it lasted about 0.23 seconds before a silver and potion drop took over.

**Likely cause** In fujinet-controller.bas draw_hud gives notices priority. room_frame decrements the 120-frame level timer even while a 180-frame discovery notice covers it.

**Recommendation** Queue the second notice or pause the covered banner. Verify both notices are legible on a kill that awards loot and unlocks a quest.

### Evidence

- [Level 5 announcement, 63.750 s into the recording.](../server/dashboard/public/playtesting/finkeep/hud-224841-14.png)
- [The very next sample names Bash.](../server/dashboard/public/playtesting/finkeep/hud-224841-15.png)
- [Briarwood, 45.375 s into the level 6 recording.](../server/dashboard/public/playtesting/finkeep/hud-231738-11.png)
- [Two frames later a silver drop occupies the whole line.](../server/dashboard/public/playtesting/finkeep/hud-231738-13.png)
- [Briarwood, the last frame before the banner. ADA is still level 6.](../server/dashboard/public/playtesting/finkeep/seven-prev.png)
- [Seven consecutive frames at 30 fps show LEVEL UP LV7.](../server/dashboard/public/playtesting/finkeep/seven-hud.png)
- [The next sample reports silver and a health potion.](../server/dashboard/public/playtesting/finkeep/seven-next.png)
- [The next ordinary wolf paid 12 XP. The level 7 sheet now reads 31 / 4500.](../server/dashboard/public/playtesting/finkeep/seven-sheet.png)

```text
8 fps · UTC clip start / offset
22:48:41 +63.750 s · LEVEL UP LV5
22:48:41 +63.875 s · QUEST: BASH
23:17:38 +45.375 and +45.500 s · LEVEL UP LV6
23:17:38 +45.625 s · +1 SILVER
These are sample times, not exact display durations.
19 Dec UTC · 30 fps · first frame #0
00:01:06.4318 · #863 LEVEL UP LV7
00:01:06.6651 · #870 +1S +HEALTH POTION
Seven frames, 233 ms between sampled onsets.
```

## PT-015

**P2 · One idle hero can block an entire exit**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Collision and map transitions
- **Hero** Living BEA L1 warrior, FDA L1 priest or ADA L6 mage at the door
- **Zone** Graveyard east gate and Forest Entrance west gate
- **Frequency** 2/2 occupied thresholds blocked travel. Both crossings worked as soon as the player moved.

### Reproduce

1. Leave FDA on the open card just inside the east gate in the graveyard. As a living BEA, enter the room and stand one card farther west at (136,40).
2. Tap right and then hold it. Have FDA leave and try right again. Repeat at the west exit of Forest Entrance with ADA at (8,32).
3. As a control, approach the occupied graveyard exit as a spirit.

**Expected** A player waiting just inside a gate should not be able to shut down the only road out. A legal approach should allow travel or offer an explicit alternative.

**Observed** A tap and a long press left BEA in place without feedback. The graveyard has no second road. Moving FDA let BEA cross immediately. A spirit could pass FDA. The forest gate behaved the same way for living heroes.

**Likely cause** The pass-through rule in fujinet-controller.bas at begin_move requires the next card after the occupied one to be clear floor. A gate has a tile code above that limit. The spirit branch skips cell_taken.

**Recommendation** Reserve the landing card for arrivals or allow gate activation across one occupied threshold. Keep the destination collision check and test both directions with an idle player.

### Evidence

- [The priest stands between BEA and the only exit.](../server/dashboard/public/playtesting/finkeep/living-block.png)
- [Holding right for 1.4 seconds leaves BEA beside the priest.](../server/dashboard/public/playtesting/finkeep/grave-second-test.png)
- [Once the priest moves, BEA reaches the village.](../server/dashboard/public/playtesting/finkeep/clear-grave.png)
- [A mage parked at the west gate blocks the road to Briarwood.](../server/dashboard/public/playtesting/finkeep/corner-gate.png)
- [The mage moves up one card.](../server/dashboard/public/playtesting/finkeep/step-away.png)
- [The warrior can now cross to Briarwood.](../server/dashboard/public/playtesting/finkeep/through-gate.png)

```text
UTC · BEA · graveyard, FDA at (144,40)
23:23:21 · /cross/004/000/032/008 after ADA stepped away
23:28:18 · spirit /cross/006/152/040/003 with FDA present
23:29:17 · living /play/006/136/040 s=595 · right 0.24s
23:31:56 · right 1.4s · no cross
23:32:11 · FDA gone · /cross/006/152/040/003 → Village Exterior
```

## PT-016

**P2 · The bag guide understates how many items will be lost**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Inventory instructions
- **Hero** BEA L1 warrior, full health, three Reed Darters in one stack
- **Zone** Finkeep Courtyard
- **Frequency** 2/2 visits offered to destroy the entire stack. Both cancellations preserved it.

### Reproduce

1. Catch three of one fish. Follow the inventory section of client/README.md.
2. Press 9, select the stack, choose Destroy and stop at the confirmation.
3. Read the count. Press Clear and verify the bag quantity.

**Expected** Instructions for an irreversible option should match the quantity and the key that cancels.

**Observed** The client guide describes Discard One and Keep Item. The ROM says DESTROY ALL 3 and highlights DESTROY. Enter would confirm. Clear returned all three fish. No item was destroyed.

**Likely cause** The client guide describes the older single-item route. The top-level README and docs/PROTOCOL.md agree with the current icon bag on screens 12 and 13.

**Recommendation** Update the client guide with the stack warning and the Clear key. Consider making Keep the default when the stack contains more than one item.

### Evidence

- [A stack of three Reed Darters before the test.](../server/dashboard/public/playtesting/finkeep/after-bag.png)
- [The warning covers all three fish, with Destroy selected.](../server/dashboard/public/playtesting/finkeep/discard-ask.png)
- [Clear leaves all three fish in the bag.](../server/dashboard/public/playtesting/finkeep/safe-return.png)

```text
23:34:13 UTC · screen/11/0/0 · HEALTH IS FULL
23:34:25 and 23:34:41 · screen/12/0/0 · DESTROY ALL 3 REED DARTER?
Two Clear presses, no screen/13 request · stack x3
```

## PT-017

**P2 · The priest is introduced as a healer but has no healing action**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Character creation, skills and combat
- **Hero** DEE L1 Wise dwarf priest and FDA L1–2 Tough human priest. BEA wounded and in FDA’s party.
- **Zone** Training Grounds, Grobers Lake and Briarwood
- **Frequency** Neither priest had a move. Two trials with the same wounded teammate, before and after learning Gentle Touch.

### Reproduce

1. At creation select Priest. Check the role text and choose a specialization.
2. Open 7 and compare the summary, healing talent and Moves page. Fight alongside a party member.
3. Have the ally take damage. Face them, press 5 to pick a spell, then use the directional attack toward them. Watch both HP displays.
4. At level 2, learn Gentle Touch. Check Combat and Moves. Stand one card east of the wounded warrior, press 5, then 4 three times.

**Expected** Players choosing Healer should see how to heal an ally or when the role becomes available.

**Observed** Creation promises to keep the party up. Moves says NONE YET, while 5 says ONLY ONE SPELL YET. The priest fired through the wounded warrior. BEA went from 40 to 41 HP at the normal passive rate. We found no player-facing healing command. On learning Gentle Touch the sheet added +2 Healing. Moves was still empty and three aimed shots left the wound to passive recovery, 89 to 90 HP.

**Likely cause** Only the warrior has a class file under world/classes. The priest talent tree advertises healing power, but server/combat.py routes the directional input to attack. Its targets are dummies and wolves.

**Recommendation** Describe the current ranged attack at creation and mark unavailable healing clearly. When healing is available, show its target and the key on Moves.

### Evidence

- [Creation calls the priest a healer.](../server/dashboard/public/playtesting/finkeep/dee-priest.png)
- [The dwarf priest has no listed moves.](../server/dashboard/public/playtesting/finkeep/dee-moves.png)
- [The human priest has the same empty list.](../server/dashboard/public/playtesting/finkeep/fda-moves.png)
- [Gentle Touch offers a healing bonus in the talent tree.](../server/dashboard/public/playtesting/finkeep/fda-tree.png)
- [Key 5 reports only one spell.](../server/dashboard/public/playtesting/finkeep/pair-ability.png)
- [The party warrior has 40 HP after the fight.](../server/dashboard/public/playtesting/finkeep/pair-hurt.png)
- [After two aimed presses the warrior has recovered one HP.](../server/dashboard/public/playtesting/finkeep/pair-end.png)
- [FDA learns Gentle Touch, spending one point for +2 Healing.](../server/dashboard/public/playtesting/finkeep/gentle-one.png)
- [Healing is visible on the combat sheet.](../server/dashboard/public/playtesting/finkeep/heal-three.png)
- [The next page after Talents still lists no special moves.](../server/dashboard/public/playtesting/finkeep/heal-five.png)
- [BEA at 89 HP beside the level 2 priest in Briarwood.](../server/dashboard/public/playtesting/finkeep/hurt-late.png)
- [Even after learning Gentle Touch, key 5 only reports one spell.](../server/dashboard/public/playtesting/finkeep/heal-key2.png)
- [After three shots toward the warrior, BEA is at 90 HP.](../server/dashboard/public/playtesting/finkeep/heal-end2.png)

```text
23:41 UTC · FDA and BEA at Grobers Lake
23:41:01.962 · FDA d=4 s=125 · result 4 (no hit)
23:41:02.724 · FDA d=4 s=126 · result 4
BEA 40 → 41 HP over three seconds. Both clients stayed in the same party.
19 Dec UTC · Briarwood, BEA (128,40), FDA (136,40)
00:06:22.680 through 00:06:24.396 · FDA d=3 s=256,257,258 · result 4 on all three
BEA 89 → 90 HP over 4.2 s
```

## PT-018

**P2 · All party XP goes to the last hit**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Cooperative combat and rewards
- **Hero** BEA L1 warrior and FDA L1 priest in one party. Each landed three hits.
- **Zone** Grobers Lake, southeast bank
- **Frequency** 3/3 paired kills paid only the finisher. Swapping the timing reversed the recipient.

### Reproduce

1. Group two level 1 heroes. Place the warrior at (16,8) with the priest two cards west. Draw the lake wolf close from the east.
2. Press 6 on each client three times with alternating hits. Check both sheets and the two bags.
3. Return after respawn and let the other player start the alternating hits. Compare XP again.

**Expected** A player contributing half the damage and taking the bites should see some progress or know in advance that only the last hit counts.

**Observed** BEA took three 20 HP bites and stayed at 20 XP. FDA advanced from 20 to 86, received a silver and a potion. On the next fight the order reversed and BEA received 66 XP, a silver and a pelt. This is a design concern. The README explicitly awards loot to the killing blow.

**Likely cause** Combat.attack in server/combat.py credits experience, loot and the defeat to the acting character when health reaches zero. Party contribution is not consulted.

**Recommendation** Consider sharing quest credit and XP among nearby participants who hit or supported the fight. Keep individual loot rules explicit. Test equal contributions, different last hits, idle bystanders and a disconnect.

### Evidence

- [The priest finished first and got a silver and a health potion.](../server/dashboard/public/playtesting/finkeep/pack-end-b.png)
- [BEA remained on 20 XP after taking all three bites.](../server/dashboard/public/playtesting/finkeep/pack-warrior-xp.png)
- [FDA advanced to 86 XP.](../server/dashboard/public/playtesting/finkeep/pack-priest-xp.png)
- [The other order paid BEA a silver and a wolf pelt.](../server/dashboard/public/playtesting/finkeep/reverse-end.png)
- [BEA advanced to 86 XP.](../server/dashboard/public/playtesting/finkeep/reversed-xp.png)
- [This time FDA stayed at 86 XP.](../server/dashboard/public/playtesting/finkeep/other-xp.png)

```text
Same party · result 6 = melee hit, 8 = hit three cards away
23:40:57–58 UTC · BEA 6, FDA 8, BEA 6, FDA 8, BEA 6, FDA 8 · BEA +0, FDA +66
23:44:05–07 · FDA 8, BEA 6, FDA 8, BEA 6, FDA 8, BEA 6 · BEA +66, FDA +0
23:47:14–16 · same order as second test, offensive stance · BEA +66, FDA +0
```

## PT-021

**P2 · The same bridge is open for one player and underwater for another**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Realm clock, terrain and movement
- **Hero** Three level 1 warriors, A and B at the bank and C watching
- **Zone** Training Grounds
- **Frequency** 4/4 timed transitions showed different terrain. Two dawn tests included movement.

### Reproduce

1. Use three clients in the Training Grounds. Wait for the natural drawbridge change. Record each view against the same clock.
2. At dawn, start A at (9,7), B at (10,7) and C two cards north of A. Have B open the bag six seconds before the change and close it two seconds after.
3. Try Down on A at about +6, +7, +8 and +11 seconds. Compare the map and the first accepted move against C’s view.
4. For two walkers, stand C at (11,7), keep C’s bag open across dawn, then close at about +4.6 seconds. Walk A and B straight south as the bridge opens.

**Expected** Nearby clients should agree on whether the bridge can be crossed. A short redraw should make the transition clear.

**Observed** C showed planks 2.8 seconds after dawn. At +6.2 seconds A and B still showed water and ENTER TO FISH. A’s first two presses faced the water. The third fell during the redraw. The fourth moved across the bank. The first frame with planks on A came about 6.6 seconds after C’s. At the next dawn A and B reached the far end at +4.8 seconds. C saw their new positions over a wall with water in front of it, until the bridge appeared at +13.8 seconds.

**Likely cause** The cartridge checks the clock after 20 map exchanges and reloads the room when the bridge phase differs. These counters and reloads run independently on each client. The clock reply already includes seconds to the change.

**Recommendation** Use the reported time remaining to check the phase near the change and refresh the bridge before resuming map input. Retest with one client in a menu.

### Evidence

- [At 00:40:06.178 UTC, C sees the bridge in daylight.](../server/dashboard/public/playtesting/finkeep/day-early.png)
- [Four milliseconds earlier, A sees water at night with ENTER TO FISH.](../server/dashboard/public/playtesting/finkeep/day-late.png)
- [B has put the bag away. It is still dark on the right bank.](../server/dashboard/public/playtesting/finkeep/day-menu.png)
- [Daylight reaches A before the planks. The prompt still says ENTER TO FISH.](../server/dashboard/public/playtesting/finkeep/day-a-seven.png)
- [A’s bridge is now down. The fishing prompt is gone.](../server/dashboard/public/playtesting/finkeep/day-bridge.png)
- [The fourth Down press puts A on the bridge.](../server/dashboard/public/playtesting/finkeep/day-step.png)
- [C also sees A one row onto the bridge.](../server/dashboard/public/playtesting/finkeep/day-step-other.png)
- [At 00:35:02.981 UTC, A still sees the bridge down after dusk.](../server/dashboard/public/playtesting/finkeep/bridge-closed-late.png)
- [At 00:35:02.983 UTC, C sees the moat instead.](../server/dashboard/public/playtesting/finkeep/bridge-closed-early.png)
- [5.76 seconds after dusk, C sees both warriors back on land while the bridge is still down.](../server/dashboard/public/playtesting/finkeep/lanes-planks.png)
- [At the same time A sees water. The figures agree even though the terrain does not.](../server/dashboard/public/playtesting/finkeep/lanes-water.png)
- [A sees both warriors on planks at the far end, +8.555 seconds from dawn.](../server/dashboard/public/playtesting/finkeep/crossing-a.png)
- [C sees the warriors at the far end, over the wall with no planks under them, +8.560 seconds.](../server/dashboard/public/playtesting/finkeep/crossing-moat.png)
- [C has caught up. Both figures are still on the far end.](../server/dashboard/public/playtesting/finkeep/crossing-restored.png)

```text
19 Dec UTC · audience · 5 samples per second per client
00:35:02.981 A bridge, .983 C water
00:40:02.776 C bridge
00:40:06.174 A water, .176 B water, .178 C bridge
A Down +6.054, +7.054, +8.345, +11.165
First planks B +8.775, A +9.374
+11.395 /v1/play/001/072/064 · s=040 · A310B5/0C3+0
00:55 UTC · clear bank control · water first seen at +2.556 A, +2.757 B, +10.158 C
01:00 UTC · B planks +2.557, A planks +2.755
+4.753 A (72,80), +4.782 B (80,80)
+5.726 C7/0A350B550 · both at south end
+8.555, +8.558 A and B bridge, +8.560 C water
+13.757 C planks
```

## PT-003

**P3 · Both market vendors say the realm has no coin**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Vendor dialogue
- **Hero** BEA L1 warrior with 10 gold
- **Zone** Village Market
- **Frequency** 2/2 vendors

### Reproduce

1. Collect 10 gold from Vale. Walk east from the village.
2. Select Browse wares at Smith Garra and Armorer Hale.

**Expected** An empty shop should state that stock is unavailable and offer a useful next stop.

**Observed** Both vendors refer to a lack of coin. Vale already pays gold and Reed accepts it. There is no armor or weapon purchase here.

**Likely cause** The two NPC greeting files still describe a world before currency. The wares service only returns the greeting.

**Recommendation** Give the shops honest out-of-stock text and direct players to a working merchant until stock exists.

### Evidence

- [Garra says his forge is cold until Lelia has coin.](../server/dashboard/public/playtesting/finkeep/smith-talk.png)
- [Hale gives the same explanation for missing armor.](../server/dashboard/public/playtesting/finkeep/armor-talk.png)

```text
BEA · 10 gold at 22:28 UTC
/talk/010/003/004 · Smith Garra
/talk/010/016/004 · Armorer Hale
ADA · Fine Pole 125 → 100 gold at Reed
```

## PT-004

**P3 · The fishing guide points to the wrong key**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Controls and documentation
- **Hero** ADA L1 mage and BEA L1 warrior
- **Zone** Finkeep Courtyard and Training Grounds
- **Frequency** 2/2 classes checked

### Reproduce

1. Follow the fishing section in the root README and press 5 on the map.
2. Open 7 and move right to page 5 of 7.

**Expected** The guide should take players to their current fishing level.

**Observed** Key 5 reported a single spell on the mage and toggled stance on the warrior. Moves on the character sheet displayed Fishing LV 9.

**Likely cause** The same README has incompatible directions in its keypad table and fishing paragraph. The protocol guide also points to a retired third-page location.

**Recommendation** Update the fishing paragraph to say 7 → Moves. Explain that the latest catch appears briefly on the HUD.

### Evidence

- [Mage response to 5 beside the courtyard pool.](../server/dashboard/public/playtesting/finkeep/profession.png)
- [Warrior response to 5 in the grounds.](../server/dashboard/public/playtesting/finkeep/stance.png)
- [Moves is the page that actually shows fishing level.](../server/dashboard/public/playtesting/finkeep/moves-mage.png)

```text
ADA · 22:17:20 UTC · key 5 → ONLY ONE SPELL YET
BEA · 22:22 UTC · key 5 → STANCE:DEFENSIVE
ADA · /screen/0/4/0 → FISHING LV 9
```

## PT-005

**P3 · Fixed-width labels end mid-word**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Journal and inventory
- **Hero** ADA L1 with three quests, L3 with Fine Pole
- **Zone** Village Exterior and Forest Entrance
- **Frequency** 2/2 journal reads, plus the pole description

### Reproduce

1. Accept A Village Request and open 1 before and after killing a wolf.
2. After buying the Fine Pole, select it in the bag.

**Expected** Short labels should fit the available columns and preserve the counters.

**Observed** The journal reads A VILLAGE REQUES and the pole’s description ends at POL. The objectives and item still work. The two level 5 titles shrink to THE FORGOTTEN RU and THE MOUNTAIN EX. A wrong-class visit to the mage trainer also cut off the final R in TRAINER.

**Likely cause** The journal slices quest names around the counter. The bag supplies a 21-character description for 20 columns.

**Recommendation** Author short labels such as Village Request and Better fishing pole. Check both one- and two-digit counters.

### Evidence

- [One kill, three counters. The last quest name loses its final letter.](../server/dashboard/public/playtesting/finkeep/shared-kill.png)
- [The selected pole’s green description loses its last letter.](../server/dashboard/public/playtesting/finkeep/fullbag.png)
- [The longer quest names lose their endings beside 0/8 and 0/12.](../server/dashboard/public/playtesting/finkeep/five-journal.png)
- [The last word of FIND YOUR OWN TRAINE is cut short.](../server/dashboard/public/playtesting/finkeep/wrong-mage.png)

```text
/journal/00000 · A Village Reques 0/2 then 1/2
server/screens.py · A BETTER FISHING POLE (21)
```

## PT-019

**P3 · Stance changes have no combat effect and the HUD gives no hint**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Warrior controls and combat feedback
- **Hero** BEA L1 Tough warrior with Leather Armor and an Iron Sword. FDA L1 priest helped from (14,8).
- **Zone** Grobers Lake, southeast bank
- **Frequency** Two stance settings, three bites at each. All six cost 20 health.

### Reproduce

1. On a warrior, press 5 until the HUD reports DEFENSIVE. Stand at (16,8) and let the lake wolf close.
2. Trade three hits each with a priest positioned behind the warrior. Record the warrior’s health after each bite.
3. Wait for health and the wolf to return. Repeat the same sequence with OFFENSIVE selected.

**Expected** If stances are placeholders, the HUD should make that clear before players rely on them.

**Observed** Both fights took six hits. Defensive lost 60 HP, from 93 to 33. Offensive also lost 60, from 89 to 29. The README calls the feature inactive. Only the stance label is visible in the game.

**Likely cause** The ROM’s toggle_stance changes the local label. The attack and bite paths have no input for stance. This matches the documented implementation limit.

**Recommendation** Label the toggle as a preview until a difference is playable. Include incoming damage and hit count in the future combat regression test.

### Evidence

- [Defensive selected at the lake.](../server/dashboard/public/playtesting/finkeep/stance-on.png)
- [The defensive trial began at 93 HP.](../server/dashboard/public/playtesting/finkeep/reverse-start.png)
- [BEA dropped to 33 after the third bite.](../server/dashboard/public/playtesting/finkeep/reverse-mid.png)
- [Offensive selected after recovering with a fish.](../server/dashboard/public/playtesting/finkeep/stance-two.png)
- [The offensive trial began at 89 HP.](../server/dashboard/public/playtesting/finkeep/offense-warrior.png)
- [BEA dropped to 29 after the third bite.](../server/dashboard/public/playtesting/finkeep/offense-end.png)

```text
23:41:30 UTC · STANCE DEFENSIVE
23:44:05–07 · BEA s=673/674/675 · HP 93 → 73 → 53 → 33
23:44:40 · STANCE OFFENSIVE
23:47:14–16 · BEA s=680/681/682 · HP 89 → 69 → 49 → 29
```

## PT-020

**P3 · The title and the dashboard spell the game differently**

- Build `fbb2757aaaec2176d192354926f0cc5958c25548`
- **System** Game identity
- **Hero** Before sign-in and with five local characters
- **Zone** Title, story and dashboard
- **Frequency** 2 cartridge screens and 1 dashboard header

### Reproduce

1. Launch the ROM. Read the title, then advance to page one of the story.
2. Open the realm dashboard and read the masthead.

**Expected** Use the same name for the game wherever players see it.

**Observed** The title and first story page read PARALLELIA. The masthead reads PARALELLIA. The project README contains both forms.

**Likely cause** The string is written separately in fujinet-controller.bas, tools/story.py and dashboard.jsx.

**Recommendation** Confirm the intended spelling and align display text. Leave working download paths and realm identifiers alone.

### Evidence

- [The game title above v0.2.0 reads PARALLELIA.](../server/dashboard/public/playtesting/finkeep/title-repeat.png)
- [PARALLELIA appears twice in the opening story.](../server/dashboard/public/playtesting/finkeep/tale-1.png)
- [Realm Overview in Chrome. The upper left reads PARALELLIA.](../server/dashboard/public/playtesting/finkeep/overview-name.png)

```text
ROM · client/source/fujinet-controller.bas 202, 3715, 4745 · PARALLELIA
Story · tools/story.py 13 · PARALLELIA
Dashboard · server/dashboard/src/dashboard.jsx 245 · PARALELLIA
README.md 3 and 70 · both variants
```
