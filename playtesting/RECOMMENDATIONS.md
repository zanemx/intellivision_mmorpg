# What I would change first

These are proposed design and engineering changes. The test branch leaves gameplay, balance and production data alone. Each recommendation has a result the next build can demonstrate.

## Protect the player’s intent

| Priority | Change to consider | Next playtest |
| --- | --- | --- |
| [P1 · PT-014](BUGS.md#pt-014) | Resolve resurrection and pending offline recovery together. Preserve the promised half-health return. | Repeat the same east-bank death. Walk straight back, reconnect in the village, then reconnect one card from the body. Each first living reply should show 50 HP. Check the next bite separately. |
| [P1 · PT-011](BUGS.md#pt-011) | Bind an invitation to the displayed action and recipient. Expire that choice when the roster changes. | Highlight Invite, disconnect an earlier name and repeat with the chosen hero gone. The result should only invite the named person or refresh safely. Leave Party must require selecting that action. |
| [PT-008](BUGS.md#pt-008) · [PT-009](BUGS.md#pt-009) · [PT-010](BUGS.md#pt-010) | Route input exclusively to the active menu, including while waiting for a room poll. Keep its highlighted action in view. | Repeat shore invitations, timed quick chat and eight-name lists. No walk, cast, spent bait or hidden selection should accompany a response. |
| [PT-001](BUGS.md#pt-001) · [PT-015](BUGS.md#pt-015) | Resolve conflicting arrivals without moving an unrelated hero. Protect the one open card at a gate from permanently blocking the road. | Repeat the crossroads race with delay, two arrivals at the same door, nightfall with two heroes on one bridge lane and an idle hero at the graveyard. Check both screens and saved positions. Preserve immediate local input. |

## Give the middle of the opening a destination

**Try a different copper errand before increasing rewards.** The village, inn and cellar already exist. Mark one shipment in the cellar. Let the Elder ask for a check, Branst point downstairs and Bash explain the next outing. Keep one visible objective during the gap. Run the same [level 4 route](PROGRESSION_ANALYSIS.md) on the next build. Measure time with an empty journal, repeated kills between new tasks and whether a first-time player can point to the next room. [PT-006](BUGS.md#pt-006)

**Make one early choice demonstrably useful.** Test a point in Spark against the same targets and show the effective value in both the cartridge and Armory. Check armor with the same creature before and after equipping it. A role, stance or skill that has no usable action yet should say so where players choose it. Confirm a priest can identify an available action and prove its effect with a wounded teammate. [PT-002](BUGS.md#pt-002) · [PT-007](BUGS.md#pt-007) · [PT-012](BUGS.md#pt-012) · [PT-017](BUGS.md#pt-017) · [PT-019](BUGS.md#pt-019)

**Reward cooperation deliberately.** Test a contribution rule with two active party members, one idle hero and an unrelated nearby player. Reverse the final hit. Decide separately who gets loot, who earns XP and who advances a quest. Explain the rule to both players. The current final-hit rule made the exposed position unattractive. [PT-018](BUGS.md#pt-018)

**Give gold a visible purpose.** If the market is still closed, have both sellers acknowledge the existing currency and point to Reed or Branst. If a purchase is available, show price and effect against current gear. Check the player’s balance before and after a canceled sale and a completed one. [PT-003](BUGS.md#pt-003)

## Let the screen finish speaking

- Preserve the clear quest markers, gray spirit world, tiny glowing eyes, gold wolf and short lines of travel. They carried meaning immediately.
- Use the time remaining in the realm clock reply to refresh the drawbridge as the phase changes. Check both lanes and one observer in a menu. Compare when the terrain changes, when the first step works and what the other players can see. [PT-021](BUGS.md#pt-021)
- Give LEVEL UP time to be read even when the same event produces a quest hint or loot. Capture the next transition at a known frame rate and check every message. [PT-013](BUGS.md#pt-013)
- Author short journal names and reserve the last columns for progress. Review the same trainer pages at cartridge resolution. [PT-005](BUGS.md#pt-005)
- Align both guides with the actual keys for Moves and fishing. Tell players exactly how many items Destroy affects. Prefer the safe choice, as the journal already does with Keep Quest. [PT-004](BUGS.md#pt-004) · [PT-016](BUGS.md#pt-016)
- Confirm the game’s spelling and align the display labels in the cartridge, story, dashboard and guide. Keep existing links working. [PT-020](BUGS.md#pt-020)

## Preserve a comparison on the next build

Retest the changed system first. Use the same role and session IDs on a new commit and keep the current report as the baseline. Repeat a comparable route, disclose any map assistance and record both the rating and the new observation. Treat a missing capability as N/A. A change in input timing, sample size or client type should be visible beside the result.
