' Intellivision MMORPG client.
' Flow: title -> server list (master list) -> connect -> three character slots
' (create, delete or pick a hero) -> the training grounds outside Finkeep,
' shared with other players. Keypad 3 opens the game menu, including Home.
' The server assigns the same palette slot to a hero on every client.
' Code stays in $5000-$6FFF; menus and data go to $A000 (below). $7000 is
' probed by the EXEC at boot and $9C00-$9F3F is the FujiNet mailbox.
' Build with tools/build_rom.py: arrays live in JLP RAM ($8040-$9BFF), so the
' ROM needs --jlp plus the mailbox-safe startup patch that script applies.
    DIM #credential(32), #origin(64)
    DIM greet_done(6)  ' NPC cells that have greeted the hero in this room
    DIM sale_back(12)  ' the choice that opened a SELL list (sale_dialog)
    DIM #room_xy(15), #next_xy(15), #hero_class(15), #next_class(15), #shown(15)
    ' Each remote has a ring of confirmed or inferred walkable card destinations.
    DIM #route(240), #head(15), #depth(15), #tail_cell(15), #feet(15)
    DIM #dm_col(20)
    DIM #icon_buf(64)
    DIM #pv(26), #next_pv(26)  ' party vitals (apply_party): 13 per member
    DIM #pflip(15)  ' FLIP when a walking hero last went right
    DIM #party_ink(15)  ' 1 blue, 2 red, 7 white by party position; 0 outside the party
    DIM #social(7)  ' one group of four 16x16 icons for DEFINE  ' death sweep: rows painted black in each column
    DIM #stride(15), #lead(15), #warm(15), #px(15), #py(15), #direction(15), #arrival_dir(15)
    DIM #peer_mob(15), #owner(7), #wanted(15), #priority(15)
    DIM #trail(8), #frontier(80), #parent(220)
    CONST MAX_TRAIL = 8
    CONST LEAD_FRAMES = 10
    CONST ROSTER_GRACE = 180
    DIM #realm_ids(8), #char_name(8)
    DIM #slot_name(24), #slot_g(3), #slot_r(3), #slot_c(3), #slot_s(3), #slot_lv(3)
    ' Three foregrounds per cell, each with a copy that advances the color stack.
    ' Two pages of 220 pointers let a walk prepare its light without changing
    ' the displayed map. Queued writes point to live art, including moving actors.
    CONST NEAR_DARK = 512
    CONST FAR_DARK = 1024
    INCLUDE "npc_voice_const.bas"  ' NPC_VOICES, from tools/npc_voices.py
    CONST STACK_EDGE = $2000
    CONST EDGE_PLANE = 256
    CONST DIM_PLANE = 1536   ' night's dim ring: the lit art on black, see show_card
    CONST MAP_BACKTAB = $0214
    DIM #cell_style(440), #room_art(2012)
    DIM #light_field(332), #top_field(20), #light_writes(440)
    DIM #door_save(21)  ' a corner box saves at most 21 cards
    DIM #ls_cell(2), #ls_r(2), #ptorch(3), #tmx(7), #tmy(7)  ' party torches lighting this room (page 4)
    DIM #pad_q(4), #corpse_d(8)  ' #pad_q: quiet frames, then the last raw reading, per controller
    DIM #old_map(220), #new_map(220), #mix_map(220)
    DIM #area_tiles(220), #base_cards(220), #pending_pairs(110)
    DIM #dialog_text(120), #menu_text(128), #entry_handle(10)
    DIM #quest_choice(12), #sale_digits(19), #sale_limit(19), #sale_coin(25), #sale_quote(20)
    DIM #quest_cards(220), #discovery_cells(220), #notice_id(10), #notice_text(20), #msg_text(40), #msg_ink(4)
    DIM #wolves(28), #incoming_wolves(28), #gauge(16)
    ' Haunted Cellar healers among the monsters: one bit per index (0-15, 16-27).
    #heal_lo = 0 : #heal_hi = 0 : #in_heal_lo = 0 : #in_heal_hi = 0
    DIM sign_cells(4)  ' 8-bit: up to four signposts' cells (0 for none)
    DIM #wolf_spr(28), #slide_from(28), #slide_t(28)  ' wolf sprites (mob_sprites)
    DIM #bodies(4), #next_bodies(4), #body_spr(4)
    DIM spot_spr(6)  ' the sprite showing a wolf's body on a road, or 0
    DIM #spots(6), #spot_kind(6), #next_spots(6), #next_kind(6)  ' harvest spots (n=1)  ' cards of bodies on the ground (b=1)
    CONST ABSENT = $FFFF
    CONST MAX_REPLY = 255  ' The reply length is one byte; screens use up to 255.
    CONST ROOM_RECORD = 8
    CONST ROOM_BYTES = 120
' Leave the FujiNet emulator mailbox at $9C00-$9FFF unclaimed.
CONST FN_MAGIC0 = $9C00
CONST FN_MAGIC1 = $9C01
CONST FN_SEQ = $9C03
CONST FN_ACKSEQ = $9C04
CONST FN_DEVICE = $9C05
CONST FN_COMMAND = $9C06
CONST FN_PARAM_COUNT = $9C07
CONST FN_TX_LO = $9C08
CONST FN_TX_HI = $9C09
CONST FN_ERROR = $9C0B
CONST FN_RX_LO = $9C0C
CONST FN_RX_HI = $9C0D
CONST FN_REPLY_COMMAND = $9C0E
CONST FN_LINK = $9C0F
CONST FN_PARAM_SIZE = $9C10
CONST FN_PARAM_VALUE = $9C20
CONST FN_TX = $9C40
CONST FN_RX = $9D40
CONST TOKEN_LEN = 32
CONST SERVER_KEY = 2
CONST STORY_KEY = 4    ' AppKey: set once the intro story has been seen
' Each realm keeps its own credential in AppKey 16 + realm id, so a token
' is only ever sent to the realm that issued it.
CONST REALM_KEY_BASE = 16
' request_kind values index path_start/path_len.
CONST REGISTER_PLAYER = 0
CONST POLL_ROOM = 1
CONST MOVE_IN_ROOM = 2
CONST LIST_REALMS = 3
CONST REALM_ORIGIN = 4
CONST LIST_CHARACTERS = 5
CONST CREATE_CHARACTER = 6
CONST LOAD_MAP = 7
CONST PREVIEW_GATE = 8
CONST CROSS_GATE = 9
CONST LOAD_FIGURES = 10
CONST LOAD_OBJECTS = 11
CONST TALK_NPC = 12
CONST ACCEPT_QUEST = 13
CONST LIST_QUESTS = 14
CONST REVIEW_QUEST = 15
CONST DROP_QUEST = 16
CONST LOAD_SHEET = 17
CONST LIST_ITEMS = 18
CONST USE_ITEM = 19
CONST DISCARD_ITEM = 20
CONST LOAD_PROFESSIONS = 21
CONST ENTER_CHARACTER = 22
CONST DELETE_CHARACTER = 23
CONST LOAD_CLOCK = 24
CONST LOAD_DISCOVERY = 25
CONST LOAD_CORPSE = 26
CONST LOAD_SCREEN = 27     ' /v1/screen/{screen}/{page}/{selection}
CONST LOAD_SAY = 28        ' /v1/say/{phrase}
CONST LOAD_PARTY = 29      ' /v1/party/{choice}
CONST LOAD_HOME = 30       ' /v1/home/{area}?menu=1&h=... or ?q=...&h=...
CONST LOAD_SIGNS = 31      ' /v1/signs/{area}
CONST TREE_CARD = $09E8    ' GRAM 61 in black (62 is its other frame), wild rooms
CONST SIGN_CARD = $18F3    ' GRAM 30 in brown (11): a signpost
' Keypad: read through IntyBASIC's debounced CONT.KEY (0-9, 10 CLEAR, 11 ENTER,
' 12 none). Keypad contacts share bits with the disc and side buttons, and a
' single raw read during a press can return a partial code, so the disc and
' side buttons are ignored for PAD_QUIET frames after any keypad contact.
' Menus are named by their key. The side buttons attack the way the hero
' faces; keypad 2/4/6/8 are free for later actions.
CONST MENU_JOURNAL = 1
CONST MENU_EXIT = 3        ' resume, return Home or change heroes
CONST MENU_CHAT = 20       ' keypad 0: quick chat strip
CONST MENU_PARTY = 21      ' PARTY... on the chat strip: the party screen
CONST SLIDE_FRAMES = 8     ' frames (and pixels) a wolf takes to slide to the next card
CONST FIRE_FRAMES = 31     ' frames between attacks while the disc is held (the realm allows one per 0.5 s)
CONST RELEASE_FRAMES = 30  ' longest wait for the disc to be let go after a menu
CONST MENU_TOGGLE = 5      ' warrior stance or caster spell, without leaving the map
CONST MENU_STATS = 7
CONST MENU_MAP = 8         ' the map screen (screens 15-18)
CONST MENU_BAG = 9
CONST KEY_CLEAR = 10
CONST KEY_ENTER = 11
CONST KEY_NONE = 12
CONST PAD_QUIET = 6
CONST NPC_TILE = 9
CONST FISHING_TILE = 10
CONST GROBERS_LAKE = 5
CONST GRAVEYARD = 6
CONST VILLAGE = 3
CONST FOREST_ENTRANCE = 4
CONST FENRIS_DEN = 9
CONST COPPER_BELL = 12
CONST BASEMENT = 13
CONST TRAINERS_HALL = 11
CONST MAX_X = 152
CONST MAX_Y = 80
' read_input codes
CONST FLIP = $0400      ' sprite Y bit: mirror left to right
CONST IN_UP = 1
CONST IN_DOWN = 2
CONST IN_LEFT = 3
CONST IN_RIGHT = 4
CONST IN_BUTTON = 5
CONST IN_CLOSE_MENU = 6
' Character slot screen commands (1-3 jump straight to a slot).
CONST SLOT_CLEAR = 10
CONST SLOT_ENTER = 11
CONST SLOT_UP = 12
CONST SLOT_DOWN = 13
CONST SLOT_BUTTON = 14
CONST HUD_ROW = 0
CONST MAX_CARD_STEPS = 4  ' Realm limit for a single movement report.
' BACKTAB base for the three stand/step pairs beginning at GRAM 10.
CONST CLASS_CARD = $0850
' GRAM 39-40: the moth's two wing frames; 41-42: vine tiles (leaf, tendril).
' In the world the moth stays loaded, but 41-46 hold wall, gate and path edges.
CONST MOTH_CARD = $1800 + 39 * 8 + 2   ' orange MOB card (the loading moth too)
CONST VINE_CARD = $0800 + 41 * 8 + 5   ' green background card
' GRAM 47-49 borrow three menu letters for light green tufts on dark green.
CONST GRASS_CARD = $0800 + 47 * 8 + 5
CONST LAST_GRASS = GRASS_CARD + 16
' Night: GRAM 53 holds a pair of eyes (what dwarves see in the dark).
CONST EYES_CARD = $0800 + 53 * 8 + 6
CONST CORPSE_CARD = $0800 + 63 * 8   ' a spirit's body, black: nothing a spirit walks on is black
' Your light radius comes from your light slot (#light_lit, set by
' light_check); LIGHT_LIT/LIGHT_DIM are the old fixed torch, kept for reference.
CONST LIGHT_LIT = 12
CONST LIGHT_DIM = 12  ' no dim ring: a card is lit or dark (was 30)
CONST NIGHT_SIGHT = 49
' GRAM 43-51: our own capitals for gray (inactive) text; built-in text can't be gray.
CONST GRAY_CARD = $1800 + 42 * 8       ' plus 8 per glyph number 1-9
CONST GRAY_NEW_CHAR = 0
CONST STORY_PAGES = 5

    ' Switch in page 1 of the $7000 window (quick chat and parties) now that
    ' the EXEC's power-up probe of $7000 is done.
    ASM MVII #$7A51,R0
    ASM MVO R0,$7FFF
    MODE 0,0,0,0,0
    CLS
    ' GRAM 0 fallback hero, 1-9 masonry, 10-15 class heroes, 16-23 terrain, 24-25 world figures,
    ' 26-29 health and energy bars, 30-33 free, 34-38 bolt, float and catch (redefined in the world),
    ' 39-40 moth, 41-42 vine, 43-51 gray letters, 52 title-card bar
    ' (defined by show_splash), 53 eyes in the dark, 54-55 quest markers.
    DEFINE 0,10,hero_wall_bitmaps
    WAIT
    DEFINE 10,6,class_bitmaps
    WAIT
    DEFINE 16,8,tile_bitmaps
    WAIT
    DEFINE 24,2,figure_bitmaps
    WAIT
    DEFINE 39,4,moth_vine_bitmaps
    WAIT
    DEFINE 43,9,gray_font
    WAIT
    #facing = IN_DOWN
    GOSUB reset_world
    in_world = 0 : idle_frames = 0
    last_input = 0 : held_frames = 0

' ---- 1. Title --------------------------------------------------------------
    GOSUB show_splash
    POKE $7FFF,$7A53  ' the title and finding a realm live in page 3
    GOTO title

' ---- 5. The world -----------------------------------------------------------
' Heroes stand on 8x8 background cards. A step slides a hardware sprite to the
' next card, then the hero is drawn back into the background and the sprite is
' freed, so every standing hero is visible without flicker. Your own steps start
' at once (room_frame runs them every frame, even while FujiNet is busy) and the
' main loop sends bounded walks and keeps their targets fixed until acknowledged.
' Map rows sit on screen rows 1-11; row 0 is the status bar.
enter_world:
    GOSUB reset_notice
load_current_area:
    in_world = 0
    IF reload_area = 2 THEN
        reload_area = 0 : GOSUB reset_world
        POKE $7FFF,$7A53  ' page 3
        GOTO characters
    END IF
    ' A living hero reloaded out of the world may have just died.
    IF local_ready AND #spirit = 0 THEN
        GOSUB fetch_corpse
        IF #corpse_found THEN GOSUB death_moths : death_note = 1
    END IF
    CLS
    GOSUB loading_room
    request_kind = LOAD_MAP
    GOSUB fetch_map
    IF map_ok = 0 THEN
        ASM CALL say_text
        ASM DECLE $200 + 82, 7
        ASM STRING "MAP UNAVAILABLE"
        ASM DECLE 0
        GOSUB retry_delay
        GOTO load_current_area
    END IF
show_area:
    gate_ok = 255  ' no gate card in the new room is checked open yet
    in_world = 0
    area_id = pending_area
    #refresh_level = 1  ' read the sheet: level and the XP bar
    #from_inn = #inside_inn
    #inside_inn = (area_id = COPPER_BELL OR area_id = BASEMENT)
    ' A spirit sees the room in grays and daylight from the first frame.
    GOSUB fetch_corpse
    IF #corpse_ok THEN #spirit = #corpse_found
    GOSUB fetch_clock
    FOR cell = 0 TO 109
        #area_tiles(cell * 2) = #pending_pairs(cell) / 9
        #area_tiles(cell * 2 + 1) = #pending_pairs(cell) % 9
    NEXT cell
    GOSUB prepare_terrain
    ' Object cards carry a solid NPC bit independently of their artwork.
fetch_area_objects:
    #has_fishing = 0 : #has_dummies = 0 : #discovery_count = 0 : #bridge_phase = 0
    request_kind = LOAD_OBJECTS
    GOSUB fetch_map
    IF map_ok AND pending_area = area_id THEN
        #realm_has_objects = 1
    ELSE
        IF #realm_has_objects THEN
            ASM CALL say_text
            ASM DECLE $200 + 80, 7
            ASM STRING "LOADING CHARACTERS"
            ASM DECLE 0
            GOSUB retry_delay
            GOTO fetch_area_objects
        END IF
        request_kind = LOAD_FIGURES
        GOSUB fetch_map
    END IF
    IF map_ok AND pending_area = area_id THEN
        FOR ecell = 0 TO 219
            IF (ecell AND 1) THEN
                etile = #pending_pairs(ecell / 2) % 9
            ELSE
                etile = #pending_pairs(ecell / 2) / 9
            END IF
            IF request_kind = LOAD_OBJECTS AND etile >= 4 AND etile <= 7 THEN
                #area_tiles(ecell) = NPC_TILE
                ' Earlier rows are already decoded. Cache NPCs with a free marker card.
                IF ecell >= 20 THEN
                    #above = ecell - 20
                    IF #area_tiles(#above) <> NPC_TILE AND (#above = 0 OR (#above >= 5 AND #above < 15) OR #above >= 19) THEN
                        #discovery_cells(#discovery_count) = ecell : #discovery_count = #discovery_count + 1
                    END IF
                END IF
                etile = etile - 4
            END IF
            ' Discovery also updates gate leaves and broken training dummies.
            IF #area_tiles(ecell) >= 6 AND #area_tiles(ecell) <= 8 THEN
                #discovery_cells(#discovery_count) = ecell : #discovery_count = #discovery_count + 1
                IF #area_tiles(ecell) = 8 THEN #has_dummies = 1
            END IF
            IF request_kind = LOAD_OBJECTS AND etile = 8 THEN
                IF #area_tiles(ecell) = 4 THEN
                    #area_tiles(ecell) = FISHING_TILE : #has_fishing = 1
                ELSEIF #area_tiles(ecell) <= 2 THEN
                    ' Code 8 over path or wall marks the lowered or raised bridge.
                    #bridge_phase = #area_tiles(ecell)
                    #base_cards(ecell) = bridge_words(#bridge_phase * 2 + (ecell AND 1))
                END IF
            END IF
            IF etile > 0 AND etile <= 3 THEN GOSUB set_figure
        NEXT ecell
    END IF
    sign_mode = 0 : GOSUB load_signs
    GOSUB reset_world
    #entering_area = 1 : #queued_steps = 0 : #ordered = 0
    GOTO paint_room
restore_avatar:
    request_kind = POLL_ROOM
    GOSUB exchange_room
    IF reload_area THEN GOTO load_current_area
    IF position_ok = 0 THEN
        GOSUB retry_delay
        GOTO restore_avatar
    END IF
    IF #entering_area THEN
        ' Only area admission sets our card from a roster. Align older saved positions.
        me_col = reply_x / 8 : me_row = reply_y / 8
        me_x = me_col * 8 : me_y = me_row * 8
        IF me_x <> reply_x OR me_y <> reply_y THEN #queued_steps = 1
        #entering_area = 0
    END IF
    #loading = 0 : GOSUB draw_hud
    IF #combat THEN GOSUB draw_gauges  ' A repainted room needs its gauges back.
    GOSUB draw_party
    local_ready = 1 : in_world = 1
    ecell = me_row * 20 + me_col : GOSUB draw_cell
    ' draw_map paints terrain only; the body is an overlay, so draw it now.
    IF #corpse_cell <> ABSENT THEN ecell = #corpse_cell : GOSUB draw_cell
    IF #night THEN GOSUB relight
    GOSUB fetch_discovery
    IF reload_area THEN GOTO load_current_area

play:
    GOSUB room_frame
    IF level_pending THEN GOTO level_up
    IF death_note THEN GOSUB died_notice
    IF rise_frames OR #spirit THEN GOSUB rise_frame
    IF rise_frames = 1 THEN rise_frames = 2 : GOTO sync_step  ' let the realm see the touch now
    IF shore_check THEN GOTO check_shore
    IF sign_check THEN GOTO check_sign
    IF #npc_request THEN GOTO try_npc
    IF #map_menu THEN GOTO open_map_menu
    IF gate_request THEN GOTO try_gate
    IF #queued_steps OR #shot THEN GOTO sync_step
    idle_frames = idle_frames + 1
    ' In company, sample the room sooner so short walks and turns reach observers.
    IF idle_frames < 12 THEN GOTO play
    IF roster_size < 2 AND idle_frames < 22 THEN GOTO play
    request_kind = POLL_ROOM
    GOSUB exchange_room
    IF reload_area THEN GOTO load_current_area
    GOSUB poll_discovery
    IF reload_area THEN GOTO load_current_area
check_clock:
    #clock_tick = #clock_tick + 1
    IF #clock_tick >= 20 THEN #clock_tick = 0 : GOSUB fetch_clock
    IF #spirit_paint THEN
        ' Gray or color again. Back to life, fetch the room again: figures
        ' only spirits see (the Angel of Rest) go away.
        #spirit_paint = 0
        IF #spirit = 0 THEN GOTO load_current_area
        death_note = 1 : GOTO return_to_map
    END IF
    IF #corpse_due THEN #corpse_due = 0 : GOSUB fetch_corpse : GOSUB draw_hud
    IF #bridge_phase AND #bridge_phase <> 1 + #night THEN GOTO load_current_area
    IF sky_say THEN GOSUB sky_notice
    GOTO play

sync_step:
    ' Freeze this batch and its action. Input can fill the next batch during I/O.
    target_x = me_col * 8 : target_y = me_row * 8
    ' On a gate at the room's edge the realm keeps the card just inside: a
    ' realm that doesn't let heroes stand on gates still takes the step, and
    ' going on through is one card from there.
    etile = #area_tiles(me_row * 20 + me_col)
    IF etile = 6 OR etile = 7 THEN
        IF me_row = 10 THEN target_y = target_y - 8
        IF me_row = 0 THEN target_y = target_y + 8
        IF me_col = 19 THEN target_x = target_x - 8
        IF me_col = 0 THEN target_x = target_x + 8
    END IF
    #sent_shot = #shot : #queued_steps = 0 : use_sent = use_key : use_key = 0
    IF #has_dummies AND #shot <> 0 THEN #quest_tick = 8
retry_step:
    request_kind = MOVE_IN_ROOM
    GOSUB exchange_room
    IF reload_area THEN GOTO load_current_area
    IF position_ok = 0 THEN
        GOSUB retry_delay
        ' Let the player explicitly leave a session whose pending move cannot sync.
        IF #map_menu = MENU_EXIT THEN
            in_world = 0 : GOSUB reset_world
            POKE $7FFF,$7A53  ' page 3
            GOTO characters
        END IF
        GOTO retry_step
    END IF
    IF #catch_pending THEN
        #catch_pending = 0 : GOSUB read_professions
        #fish_message = 3
    END IF
    GOSUB poll_discovery
    IF reload_area THEN GOTO load_current_area
    GOTO check_clock

check_sign:
    sign_check = 0 : sign_mode = 1 : #notice_text(0) = 0 : GOSUB load_signs : sign_mode = 0
    IF #notice_text(0) THEN #notice_color = 6 : GOSUB push_notice
    GOTO play
check_shore:
    ' TRAIN TO FISH for a hero who hasn't learned; nothing for one who has.
    shore_check = 0 : fish_trained = 0 : GOSUB read_professions : #menu_len = 0
    IF fish_trained THEN GOTO play  ' the training explained how
    #fish_label = 7 : GOSUB fish_text : GOSUB push_notice
    GOTO play
try_npc:
    IF #queued_steps OR #shot THEN GOTO sync_step
    ' The living can't hear a spirit; the Angel of Rest in the Graveyard can.
    IF #spirit AND area_id <> GRAVEYARD THEN #npc_request = 0 : GOTO play
    in_world = 0
    keep_me = 1 : GOSUB reset_world : keep_me = 0  ' the hero stays until the dialogue draws
    GOSUB npc_screen
    #refresh_level = #realm_has_xp
    IF #spirit THEN
        ' Raised by the Angel of Rest: straight to the room in color.
        GOSUB fetch_corpse
        IF #corpse_ok AND #corpse_found = 0 THEN #spirit = 0 : GOTO load_current_area
    END IF
    GOTO return_to_map
open_map_menu:
    IF #queued_steps OR #shot THEN GOTO sync_step
    in_world = 0
    menu_key = #map_menu
    GOSUB reset_world
    IF menu_key = MENU_EXIT THEN
        GOSUB game_menu
        IF #menu_pick = 2 THEN menu_key = 0 : POKE $7FFF,$7A53 : GOTO characters
        IF #menu_pick = 1 THEN GOSUB npc_screen
    ELSEIF menu_key = MENU_STATS THEN
        #scr_id = 0 : GOSUB screen_view
    ELSEIF menu_key = MENU_PARTY THEN
        #scr_id = 6 : GOSUB screen_view
    ELSEIF menu_key = MENU_BAG THEN
        #scr_id = 10 : GOSUB screen_view
    ELSEIF menu_key = MENU_MAP THEN
        #scr_id = 15 : GOSUB screen_view
    ELSE
        GOSUB browse_list
    END IF
return_to_map:
    menu_key = 0
    IF reload_area THEN GOTO load_current_area
    ' Learn the NPCs' quest states (a quest just taken shows ? at once) before
    ' painting the room; quiet, as the menu is still on screen.
    IF position_ok THEN disc_quiet = 1 : GOSUB fetch_discovery : disc_quiet = 0
    IF reload_area THEN GOTO load_current_area
    #release_disc = RELEASE_FRAMES
paint_room:
    IF #door_pending THEN
        ' Arriving through a gate: draw the room off-screen, then push it in.
        #to_buffer = 1 : GOSUB draw_map : #to_buffer = 0
        GOSUB push_rooms
        IF #old_inn_front THEN GOSUB map_patterns
        #door_pending = 0
        GOTO restore_avatar
    END IF
    CLS
    GOSUB loading_room
    GOSUB draw_map
    GOTO restore_avatar

try_gate:
    ' Going on through a gate the hero stands on: walk off the screen at once
    ' while the realm is asked (a refusal puts the hero back).
    IF gate_here AND walked_out = 0 THEN walked_out = 1 : GOSUB walk_out
    ' The server checks the gate against our saved card, so sync first.
    IF #queued_steps OR #shot THEN GOTO sync_step
    ' Ask where the gate leads while the room is still on screen, so a closed
    ' gate only costs a message.
    target_x = gate_col * 8 : target_y = gate_row * 8
    request_kind = PREVIEW_GATE
    GOSUB fetch_map
    IF map_ok = 0 THEN GOTO gate_failed
    IF pending_area = area_id THEN GOTO gate_failed
    ' An open gate on the room's edge is a card to stand on: step on to it,
    ' and walk on off the screen to go through (edge_request, gate_here).
    IF edge_dir = 0 AND (gate_col = 0 OR gate_col = 19 OR gate_row = 0 OR gate_row = 10) THEN
        gate_ok = gate_row * 20 + gate_col : gate_request = 0 : GOTO play
    END IF
    ' No question: bumping a gate goes through. The disc must be let go once
    ' in the next room, so a held direction doesn't walk straight back out.
    in_world = 0 : #release_disc = RELEASE_FRAMES
    IF walked_out = 0 THEN GOSUB walk_out
    walked_out = 0
    GOSUB door_box : GOSUB start_door
    GOSUB loading_room
confirm_gate:
    request_kind = CROSS_GATE
    GOSUB api_post
    IF fn_ok THEN
        gate_ack = 0
        IF reply_len = 2 THEN
            IF (PEEK(FN_RX) AND 255) = 79 AND (PEEK(FN_RX + 1) AND 255) = 75 THEN gate_ack = 1
        END IF
        IF reply_len = 7 THEN
            gate_ack = 2
            FOR fn_i = 0 TO 6
                IF (PEEK(FN_RX + fn_i) AND 255) <> blocked_text(fn_i) THEN gate_ack = 0
            NEXT fn_i
        END IF
        GOSUB api_close
        IF gate_ack THEN edge_dir = 0 : gate_here = 0 : gate_ok = 255
        IF gate_ack = 1 THEN GOTO show_area
        IF gate_ack = 2 THEN GOTO load_current_area
    END IF
    ' A lost acknowledgement may follow a successful crossing.
    GOSUB retry_delay
    GOTO confirm_gate
gate_failed:
    ' The room stays as it is; GATE CLOSED (YOU ARE NOT PREPARED at the way
    ' out of Finkeep) joins the message stack. The disc
    ' must be let go before the next bump asks again, or held for two seconds
    ' (a controller that never reads centred must not lock the hero).
    gate_request = 0 : #release_disc = 120
    IF walked_out THEN walked_out = 0 : GOSUB place_me_sprite  ' back on the gate
    ' A closed open edge just stops the hero; a door or gate on the edge
    ' with nowhere to go says so.
    IF edge_dir THEN edge_dir = 0 : IF gate_here = 0 THEN GOTO play
    gate_here = 0
    ' The Training Grounds' south gate is the way out of Finkeep. Only its
    ' gates lock; anywhere else a dead door (the castle, the old mine) is barred.
    #lc = 40 : IF area_id = 1 THEN #lc = 20 : IF gate_row = 10 THEN #lc = 0
    FOR #pk = 0 TO 19 : #notice_text(#pk) = gate_closed_text(#lc + #pk) : NEXT #pk
    #notice_color = 7 : GOSUB push_notice
    GOTO play

' A new level. In a fight (a wolf within three cards) the room stays and
' level_frame flashes the border and your name while the messages tell what
' changed; otherwise a full screen says it all. Either way the quest chime.
level_up:
    level_pending = 0 : #chime_frames = 24 : #lc = 0
    IF #wolf_count THEN
        FOR #wi = 0 TO #wolf_count - 1
            #lx = #wolves(#wi) : #ly = #lx / 20 : #lx = #lx % 20
            IF #lx + 3 >= me_col AND #lx <= me_col + 3 AND #ly + 3 >= me_row AND #ly <= me_row + 3 THEN #lc = 1
        NEXT #wi
    END IF
    IF #lc THEN #level_up_frames = 300 : GOTO play
    FOR mob = 0 TO 7 : SPRITE mob,0 : NEXT mob
    GOSUB level_screen
    GOTO return_to_map

gate_closed_text:
    DATA 89,79,85,32,65,82,69,32,78,79,84,32,80,82,69,80,65,82,69,68  ' YOU ARE NOT PREPARED
    DATA 71,65,84,69,32,67,76,79,83,69,68,32,32,32,32,32,32,32,32,32  ' GATE CLOSED
    DATA 84,72,69,32,68,79,79,82,83,32,65,82,69,32,66,65,82,82,69,68  ' THE DOORS ARE BARRED

fetch_map: PROCEDURE
    map_ok = 0
    GOSUB api_post
    IF fn_ok = 0 THEN RETURN
    IF reply_len <> 112 THEN GOTO map_done
    digit = (PEEK(FN_RX) AND 255) - 48
    IF digit > 9 THEN GOTO map_done
    pending_area = digit * 10
    digit = (PEEK(FN_RX + 1) AND 255) - 48
    IF digit > 9 THEN GOTO map_done
    pending_area = pending_area + digit
    IF pending_area = 0 THEN GOTO map_done
    FOR cell = 0 TO 109
        digit = PEEK(FN_RX + 2 + cell) AND 255
        IF digit < 33 OR digit > 113 THEN GOTO map_done
        #pending_pairs(cell) = digit - 33
    NEXT cell
    map_ok = 1
map_done:
    GOSUB api_close
    RETURN
END

' ---- World drawing -----------------------------------------------------------



start_effect: PROCEDURE
    ' A second accepted attack may overtake the last frame of a long projectile.
    IF #fx_hit THEN #hit_frames = 6
    IF #fx_cell <> ABSENT THEN
        ecell = #fx_cell : #fx_cell = ABSENT : GOSUB draw_cell
        IF #area_tiles(ecell) = 1 THEN SPRITE 7,0
    END IF
    #fx_steps = #result : #fx_hit = 0
    IF #result > 5 THEN #fx_steps = #result - 5 : #fx_hit = 1
    #bolt_dir = #sent_shot
    IF hero_cls THEN
        #bolt_x = reply_x : #bolt_y = reply_y : #bolt_pixels = #fx_steps * 8
        GOSUB place_bolt
    ELSE
        ' Only an accepted adjacent swing into empty space returns 1.
        IF #result = 1 THEN #whoosh_frames = 10
        #fx_cell = reply_y / 8 * 20 + reply_x / 8 + fx_deltas(#bolt_dir - 1)
        #fx_art = (47-32)*8+7 : #fx_ticks = 5
        ecell = #fx_cell : GOSUB draw_cell
    END IF
    RETURN
END




' The side button aims, the disc fires: while a side button is held, pushing
' the disc up, down, left or right attacks that way, again at the attack speed
' (FIRE_FRAMES) as long as both are held. Out of combat (#in_combat, from the
' realm) a push toward fishable water from the shore casts a line instead, as
' ENTER does. A press with the disc centered never attacks; on a harvest spot
' it gathers (HERE). Holding the button keeps the hero in place.
attack_input: PROCEDURE
    IF #fire_wait THEN #fire_wait = #fire_wait - 1
    IF #held_menu OR #spirit THEN #button_held = 1 : use_key = 0 : RETURN  ' A spirit can neither fight nor fish.
    ' Keypad 4, 2 or 6: that key's special move, aimed the way the hero faces.
    IF use_key AND #shot = 0 AND gate_request = 0 THEN #shot = #facing : #fire_wait = FIRE_FRAMES : RETURN
    ' Fishing works like combat: hold the top button and push toward the water
    ' (out of combat only). ENTER no longer casts.
    IF #shoot_dir = 0 THEN #button_held = 0 : RETURN
    IF #button_held = 1 THEN RETURN  ' held since a menu or the room's entry
    IF #button_held = 0 THEN
        #button_held = 2
        GOSUB disc_way
        IF #aim = 0 THEN
            GOSUB on_spot
            IF #on_spot AND #shot = 0 AND gate_request = 0 THEN #shot = 9 : #fire_wait = FIRE_FRAMES
            RETURN
        END IF
    END IF
    GOSUB disc_way
    IF #aim THEN
        #facing = #aim : GOSUB place_me_sprite
        IF #fire_wait = 0 THEN
            GOSUB water_ahead
            IF #shore_cell <> ABSENT AND #in_combat = 0 THEN GOSUB cast_now ELSE GOSUB fire_now
        END IF
    END IF
    RETURN
END

disc_way: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_disc_way : POKE $7FFF,$7A51
    RETURN
END

' Attack the way the hero faces.
fire_now: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_fire_now : POKE $7FFF,$7A51
    RETURN
END


' A harvest spot's card: a copper node (a rock mound in the forest, else an
' orange @; gray or white once used), honeyweed (a yellow tuft, else *) or a
' wolf's body (the wolf in gray).
spot_art: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_spot_art : POKE $7FFF,$7A51
    RETURN
END

on_spot: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_on_spot : POKE $7FFF,$7A51
    RETURN
END

' Death: the room turns ghostly gray with every hero, NPC and wolf gone, then
' a ragged line of eight moths sweeps down over three seconds, painting the
' room black behind it. Loading the graveyard follows.
death_moths: PROCEDURE
    GOSUB unbar_40  ' the moth's wings take GRAM 40, the bars' empty card in rooms
    DEFINE 39,2,moth_vine_bitmaps
    WAIT
    FOR #pk = 0 TO 19 : POKE $0200 + #pk,PEEK($0200 + #pk) AND $DFFF : NEXT #pk
    FOR #pk = 0 TO 219
        #gcard = #base_cards(#pk)
        IF #area_tiles(#pk) = NPC_TILE THEN #gcard = 0
        IF #gcard = figure_words(2) THEN #gcard = tile_words(#area_tiles(#pk))
        GOSUB spirit_gray
        POKE MAP_BACKTAB + #pk,#gcard
    NEXT #pk
    POKE MAP_BACKTAB,PEEK(MAP_BACKTAB) OR $2000  ' Gray starts at the first map card.
    MODE 0,0,8,0,8
    DEFINE 63,1,solid_bitmap  ' draw_map puts the body back
    FOR #pk = 0 TO 19 : #dm_col(#pk) = 0 : NEXT #pk
    FOR #dm_t = 0 TO 210
        #dm_front = (#dm_t * 23) / 32
        ' Each column turns black down to the moth above it, so the edge is as
        ' ragged as the line of moths. A black card is a solid GRAM block in
        ' black ink, so the gray color stack never has to change.
        WAIT
        FOR #dm_c = 0 TO 19
            ' Rows wholly above this column's moth (sprite y 16 is screen row 1).
            #dm_y = 0
            #dm_w = death_line(#dm_c * 2 / 5) + 8
            IF #dm_front > #dm_w THEN #dm_y = (#dm_front - #dm_w) / 8
            IF #dm_y > 11 THEN #dm_y = 11
            IF #dm_y > #dm_col(#dm_c) THEN
                #dm_col(#dm_c) = #dm_col(#dm_c) + 1
                #dm_w = $0214 + #dm_col(#dm_c) * 20 + #dm_c - 20
                POKE #dm_w,(PEEK(#dm_w) AND $2000) + $0800 + 63 * 8
            END IF
        NEXT #dm_c
        FOR mob = 0 TO 7
            #dm_y = #dm_front - death_line(mob)
            IF #dm_y >= 8 AND #dm_y <= 104 THEN
                SPRITE mob,death_line(mob + 16),$0100 + #dm_y,death_line(mob + 8) + (#dm_t AND 4) * 2
            ELSE
                SPRITE mob,0
            END IF
        NEXT mob
    NEXT #dm_t
    RETURN
END


' The XP bar: "XP n / m" ends a 128-byte sheet (its last 20 bytes). The bottom row's first
' n * 20 / m cards draw their art in blue, always lit (show_card).
read_xp_bar: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_xp_parse : POKE $7FFF,$7A51
    IF #xm = 0 THEN RETURN  ' no change
    IF in_world THEN GOSUB draw_gauges
    RETURN
END

' Cast a line onto #shore_cell (not in combat).
cast_now: PROCEDURE
    IF #in_combat OR #shot OR gate_request OR #map_menu OR #npc_request OR #release_disc OR #fish_cell <> ABSENT THEN RETURN
    #shot = #facing + 4 : #fish_cell = #shore_cell : #fish_frames = 240 : #fire_wait = FIRE_FRAMES
    #fish_result = 0 : #fish_feedback = 0 : #menu_len = 0
    ecell = #fish_cell : GOSUB draw_cell
    RETURN
END

' Wolves move between cards as sprites: one sliding from its last card
' (#slide_t frames left) or standing on a road gets one of sprites 3-5 (3-4 at
' the lake, whose wolf has 5). With none free, or in the dark, the wolf is a
' card. #wolf_spr remembers which wolves have a sprite so wolf_art leaves their
' card to the ground; a change redraws the card.
mob_sprites: PROCEDURE
    #ms = 3 : #ms_end = 5
    IF area_id = GROBERS_LAKE THEN #ms_end = 4
    ' Wolves and bodies on roads come first (#rsv of them): a wolf sliding
    ' over ground only gets a sprite left over, and otherwise jumps.
    #rsv = 0
    IF area_id <> GROBERS_LAKE THEN
        IF #wolf_count THEN FOR #wi = 0 TO #wolf_count - 1 : IF #area_tiles(#wolves(#wi)) = 1 THEN #rsv = #rsv + 1
        NEXT #wi
        IF #body_count THEN FOR #wi = 0 TO #body_count - 1 : IF #area_tiles(#bodies(#wi)) = 1 THEN #rsv = #rsv + 1
        NEXT #wi
    END IF
    IF #wolf_count THEN
        FOR #wi = 0 TO #wolf_count - 1
            #ns = 0 : #wolf_cell = #wolves(#wi)
            #road = (#area_tiles(#wolf_cell) = 1 AND area_id <> GROBERS_LAKE)
            IF #road THEN
                #rsv = #rsv - 1
            ELSEIF #slide_t(#wi) THEN
                IF #ms + #rsv > #ms_end THEN #slide_t(#wi) = 0  ' no sprite to spare: jump
            END IF
            IF #slide_t(#wi) OR #road THEN
                #gcard = PEEK(#active_styles + #wolf_cell)
                IF #gcard >= VARPTR #room_art(NEAR_DARK) AND #gcard < VARPTR #room_art(DIM_PLANE) THEN
                    #slide_t(#wi) = 0
                ELSEIF #ms <= #ms_end THEN
                    #mx = (#wolf_cell % 20) * 8 : #my = (#wolf_cell / 20) * 8
                    #from = #slide_from(#wi)
                    ' The wolf faces left; one that last went right turns around.
                    IF #from % 20 < #wolf_cell % 20 THEN #my = #my + FLIP
                    IF #slide_t(#wi) THEN
                        #slide_t(#wi) = #slide_t(#wi) - 1
                        IF #from % 20 > #wolf_cell % 20 THEN #mx = #mx + #slide_t(#wi)
                        IF #from % 20 < #wolf_cell % 20 THEN #mx = #mx - #slide_t(#wi)
                        IF #from / 20 > #wolf_cell / 20 THEN #my = #my + #slide_t(#wi)
                        IF #from / 20 < #wolf_cell / 20 THEN #my = #my - #slide_t(#wi)
                    END IF
                    GOSUB monster_art
                    IF #spirit THEN #wolf_art = #wolf_art AND $EFF8
                    SPRITE #ms,$0208 + #mx,$0110 + #my,#wolf_art
                    #ns = #ms : #ms = #ms + 1
                END IF
            END IF
            IF (#ns = 0) <> (#wolf_spr(#wi) = 0) THEN
                #wolf_spr(#wi) = #ns : ecell = #wolf_cell : GOSUB draw_cell
            ELSE
                #wolf_spr(#wi) = #ns
            END IF
        NEXT #wi
    END IF
    ' A body on a road takes a spare sprite so the road shows around it.
    IF #body_count THEN
        FOR #wi = 0 TO #body_count - 1
            #ns = 0 : #wolf_cell = #bodies(#wi)
            IF #area_tiles(#wolf_cell) = 1 AND #wolf_cell <> #corpse_cell AND #ms <= #ms_end THEN
                #gcard = PEEK(#active_styles + #wolf_cell)
                IF #gcard < VARPTR #room_art(NEAR_DARK) OR #gcard >= VARPTR #room_art(DIM_PLANE) THEN
                    SPRITE #ms,$0208 + (#wolf_cell % 20) * 8,$0110 + (#wolf_cell / 20) * 8,$1800 + 63 * 8
                    #ns = #ms : #ms = #ms + 1
                END IF
            END IF
            IF (#ns = 0) <> (#body_spr(#wi) = 0) THEN
                #body_spr(#wi) = #ns : ecell = #wolf_cell : GOSUB draw_cell
            ELSE
                #body_spr(#wi) = #ns
            END IF
        NEXT #wi
    END IF
    ' So does a skinnable wolf's body on a road.
    IF #spot_count THEN
        FOR #wi = 0 TO #spot_count - 1
            #ns = 0 : #wolf_cell = #spots(#wi)
            IF #spot_kind(#wi) = 87 AND #area_tiles(#wolf_cell) = 1 AND #ms <= #ms_end THEN
                #gcard = PEEK(#active_styles + #wolf_cell)
                IF #gcard < VARPTR #room_art(NEAR_DARK) OR #gcard >= VARPTR #room_art(DIM_PLANE) THEN
                    SPRITE #ms,$0208 + (#wolf_cell % 20) * 8,$0110 + (#wolf_cell / 20) * 8,(figure_words(2) AND $EFF8) OR 2
                    #ns = #ms : #ms = #ms + 1
                END IF
            END IF
            IF (#ns = 0) <> (spot_spr(#wi) = 0) THEN
                spot_spr(#wi) = #ns : ecell = #wolf_cell : GOSUB draw_cell
            ELSE
                spot_spr(#wi) = #ns
            END IF
        NEXT #wi
    END IF
    WHILE #ms <= #ms_end
        SPRITE #ms,0 : #ms = #ms + 1
    WEND
    RETURN
END



grave_card: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_grave_card : POKE $7FFF,$7A51
    RETURN
END


' Touching its body starts the count: 3, 2, 1 in the middle of the room
' while the spirit goes where it likes. The realm raises it three seconds
' after the touch, wherever it stands then.
rise_frame: PROCEDURE
    IF #spirit AND (rise_frames OR (#corpse_cell <> ABSENT AND me_row * 20 + me_col = #corpse_cell)) THEN
        ' Counted by the frame clock (the loop can run slower than 60 a
        ' second) and drawn every pass: the spirit may walk over the card.
        IF rise_frames = 0 THEN rise_frames = 1 : rise_start = FRAME AND 255
        rise_age = 179 : IF rise_frames < 3 THEN rise_age = (FRAME - rise_start) AND 255
        IF rise_age >= 179 THEN rise_age = 179 : rise_frames = 3  ' hold the 1 until the realm raises it
        PRINT AT 130 COLOR 6,<>(3 - rise_age / 60)
    ELSEIF rise_frames THEN
        rise_frames = 0 : ecell = 110 : GOSUB draw_cell
    END IF
    RETURN
END

' Blank the screen from text_pos up to #qi and continue there.

' Through an open gate or edge, the hero walks on to the gate's card and,
' at the room's edge, on off the screen before the next room slides in.
walk_out: PROCEDURE
    GOSUB place_me_sprite
    POKE $7FFF,$7A54 : GOSUB p4_walk_out : POKE $7FFF,$7A51
    RETURN
END

' Two staggered ripples drift in opposite directions, wrapping at the edges.
' Each word packs two rows, low byte first. Unpaged: the interrupt copies
' them while page 4 or 5 may be switched in.
wave_frames:
    DATA $C7FF,$FFFB,$FCFF,$FFFF
    DATA $E3FF,$FFFD,$F9FF,$FFFF
    DATA $F1FF,$FFFE,$F3FF,$FFFF
    DATA $F8FF,$FF7F,$E7FF,$FFFF
    DATA $7CFF,$FFBF,$CFFF,$FFFF
    DATA $3EFF,$FFDF,$9FFF,$FFFF
    DATA $1FFF,$FFEF,$3FFF,$FFFF
    DATA $8FFF,$FFF7,$7EFF,$FFFF

' Blank the bars' empty cards (GRAM 40) on the top rows before the moth's
' second wing frame takes that card back.
unbar_40: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_unbar_40 : POKE $7FFF,$7A51
    RETURN
END

wall_card: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_wall_card : POKE $7FFF,$7A51
    RETURN
END

path_card: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_path_card : POKE $7FFF,$7A51
    RETURN
END

reset_world: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_reset_world : POKE $7FFF,$7A51
    RETURN
END

draw_map: PROCEDURE
    ' The status row starts on black. Lit spans advance onto the room color.
    #ground = #room_ground
    IF #spirit THEN #ground = 8  ' Spirits see the world in grays.
    #ground_fg = (#ground AND 7) + (#ground AND 8) * $0200
    ' Stack black, ground, black, ground: each advance toggles lit and dark.
    MODE 0,0,#ground,0,#ground
    ' Keep the outgoing inn intact until the last row has slid away.
    IF #door_pending = 0 OR #old_inn_front = 0 THEN GOSUB map_patterns
    GOSUB floor_patterns
    IF #field_ready = 0 THEN GOSUB build_light_field
    #active_styles = VARPTR #cell_style(0) : #next_styles = VARPTR #cell_style(220)
    GOSUB drop_notices
    FOR ecell = 0 TO 219
        #style = FAR_DARK
        IF #night = 0 THEN
            #style = 0
            ' The status row above is black; the room's first card advances onto the ground.
            IF ecell = 0 THEN #style = EDGE_PLANE
        END IF
        IF #inn_exterior THEN GOSUB facade_style
        #cell_style(ecell) = VARPTR #room_art(#style + ecell)
        GOSUB terrain_art
        GOSUB show_card
    NEXT ecell
    RETURN
END

' Status bar: name (level), then health, energy and XP bars.
draw_hud: PROCEDURE
    FOR cell = HUD_ROW TO HUD_ROW + 19
        PRINT AT cell,0
    NEXT cell
    IF #spirit THEN
        ' The spirit's goal until it touches its body.
        PRINT AT HUD_ROW COLOR 7,"SPIRIT"
    ELSE
        ' Six letters: the bars cover the rest of an older, longer name.
        text_pos = HUD_ROW : text_color = 6 : GOSUB print_name
    END IF
    ' (level) right after the name: the first blank card.
    #lc = 0
    WHILE #lc < 8 AND (PEEK($200 + HUD_ROW + #lc) AND $01F8) <> 0 : #lc = #lc + 1 : WEND
    PRINT AT HUD_ROW + #lc COLOR 7,"(",<>char_level,")"
    GOSUB draw_gauges
    RETURN
END

' BACKTAB word for hero slot eh, in its class bitmap and palette color.
hero_card: PROCEDURE
    ' Color says who's who: a party's three members are blue, red and white
    ' on every screen; outside a party you are red to yourself and everyone
    ' else is gray. A hero in the room's ground color is drawn in black.
    #hero_ink = #party_ink(eh)
    IF #hero_ink = 0 THEN
        IF eh = local_slot THEN #hero_ink = 2 ELSE #hero_ink = $1000
    END IF
    IF #hero_ink = #ground_fg THEN #hero_ink = 0
    ' Class 3-5 is a spirit of class 0-2: the same figure, flickering white
    ' and gray (ghost_flicker) so it shows on white or gray ground.
    #hc = #hero_class(eh)
    #ghost = (#hc >= 3 AND #hc <= 5)
    IF #ghost THEN #hc = #hc - 3
    IF #hc < 3 THEN
        #ecard = CLASS_CARD + #hc * 16 + #hero_ink
    ELSE
        #ecard = $0800 + #hero_ink
    END IF
    IF #spirit THEN #gcard = #ecard : GOSUB spirit_gray : #ecard = #gcard
    IF #ghost THEN #ecard = (#ecard AND $EFF8) + ghost_inks(#ghost_phase)
    RETURN
END

draw_cell: PROCEDURE
    IF #party_n THEN IF ecell < 64 THEN IF party_cells(ecell) <= #party_n THEN RETURN  ' party vitals
    IF #notice_at THEN IF ecell + 20 >= #notice_at THEN RETURN  ' messages cover these rows
    GOSUB terrain_art
    IF #wolf_count THEN GOSUB wolf_art
    #ecard = 0
    ' A body on the ground (a spirit's own is sprite 7, below).
    IF #body_count THEN
        FOR ei = 1 TO #body_count
            IF #bodies(ei - 1) = ecell AND ecell <> #corpse_cell AND #body_spr(ei - 1) = 0 THEN #ecard = $1800 + 63 * 8
        NEXT ei
    END IF
    #spot_lit = 0
    IF #spot_count THEN GOSUB spot_art
    FOR ei = 0 TO 14
        IF #shown(ei) = ecell THEN eh = ei : GOSUB hero_card
    NEXT ei
    IF local_ready THEN
        IF moving = 0 AND me_row * 20 + me_col = ecell THEN
            ' Your hero is always a sprite (it can turn), so the tile shows under it.
            #road_card = #ecard : GOSUB place_me_sprite : #ecard = #road_card
        END IF
    END IF
    ' The body is sprite 7 (a spirit never shoots or fishes), so the tile under
    ' it keeps its own colors: black on a white road, black on gray ground.
    IF ecell = #corpse_cell THEN SPRITE 7,$0208 + (ecell % 20) * 8,$0110 + (ecell / 20) * 8,CORPSE_CARD
    IF ecell = #fx_cell THEN
        ' On a road the strike is sprite 7 over the road (no bolt is flying).
        IF #area_tiles(ecell) = 1 THEN SPRITE 7,$0208 + (ecell % 20) * 8,$0110 + (ecell / 20) * 8,#fx_art ELSE #ecard = #fx_art
    END IF
    ' The float is sprite 7 over the water card (the bolt's sprite: no bolt
    ' flies while the line is out), bobbing between its two frames.
    IF ecell = #fish_cell THEN SPRITE 7,$0208 + (ecell % 20) * 8,$0110 + (ecell / 20) * 8,$0922 + (#fish_frames AND 8)
    IF #ecard THEN GOSUB overlay_art
    IF #spot_lit AND #ecard THEN
        ' Out of the light a harvest spot darkens to blue, like the trees.
        #gcard = (#ecard AND $EFF8) OR 1
        #room_art(NEAR_DARK + ecell) = #gcard : #room_art(FAR_DARK + ecell) = #gcard
    END IF
    GOSUB show_card
    RETURN
END

show_card: PROCEDURE
    IF #spirit THEN
        #gcard = #room_art(ecell) : GOSUB spirit_gray : #room_art(ecell) = #gcard
        #gcard = #room_art(NEAR_DARK + ecell) : GOSUB spirit_gray : #room_art(NEAR_DARK + ecell) = #gcard
        #gcard = #room_art(FAR_DARK + ecell) : GOSUB spirit_gray : #room_art(FAR_DARK + ecell) = #gcard
    END IF
    #room_art(EDGE_PLANE + ecell) = #room_art(ecell) OR STACK_EDGE
    #room_art(EDGE_PLANE + NEAR_DARK + ecell) = #room_art(NEAR_DARK + ecell) OR STACK_EDGE
    #room_art(EDGE_PLANE + FAR_DARK + ecell) = #room_art(FAR_DARK + ecell) OR STACK_EDGE
    ' The dim ring shows the lit art on black, where ink turned black for the
    ' ground's own color would vanish (gray walls in the Graveyard): give it
    ' back the ground color there.
    #gcard = #room_art(ecell)
    ' Keep the grass out of the dim ring, where green on black would glow.
    IF #gcard >= GRASS_CARD AND #gcard <= LAST_GRASS THEN #gcard = 0
    IF (#gcard AND $0800) THEN IF (#gcard AND $1007) = 0 THEN #gcard = #gcard OR #ground_fg
    #room_art(DIM_PLANE + ecell) = #gcard : #room_art(EDGE_PLANE + DIM_PLANE + ecell) = #gcard OR STACK_EDGE
    IF #to_buffer THEN #new_map(ecell) = PEEK(PEEK(#active_styles + ecell)) : RETURN
    PRINT AT ecell + 20,PEEK(PEEK(#active_styles + ecell))
    RETURN
END

' Build the light and shadow versions when the contents of this cell change.
terrain_art: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_terrain_art : POKE $7FFF,$7A51
    RETURN
END

read_map_keys: PROCEDURE
    ' Back to page 1, or to the page that called (the viewer, a sale).
    POKE $7FFF,$7A54 : GOSUB p4_read_map_keys
    IF page_now THEN POKE $7FFF,$7A50 + page_now ELSE POKE $7FFF,$7A51
    RETURN
END

room_frame: PROCEDURE
    WAIT
    ' Only while page 1 is in: the world, or the moth loading a room.
    IF in_world OR #moth_loading THEN GOSUB music_frame
    IF in_world = 0 THEN
        IF #door_pending THEN GOSUB door_slow
        IF #moth_loading THEN GOSUB loading_moth
        IF #loading THEN GOSUB loading_frame
        RETURN
    END IF
    IF #light_row = 11 THEN GOSUB publish_light
    GOSUB light_check
    IF area_id = GROBERS_LAKE THEN GOSUB lake_wolf_sprite
    GOSUB mob_sprites
    IF hurt_flash THEN hurt_flash = hurt_flash - 1 : GOSUB place_me_sprite
    IF #bang_frames THEN GOSUB bang_frame
    #ghost_t = #ghost_t + 1
    IF #ghost_t >= 15 THEN #ghost_t = 0 : GOSUB ghost_flicker : GOSUB animate_terrain
    IF #notice_frames THEN GOSUB notice_frame
    IF wild_room THEN GOSUB tree_frame
    IF #level_up_frames THEN GOSUB level_frame
    GOSUB read_map_keys
    IF #combat AND local_ready THEN
        IF #has_fishing THEN GOSUB fishing_frame
        GOSUB attack_input
    END IF
    GOSUB effect_frame
    GOSUB sound_frame
    ' Heroes walk three pixels every four frames, even across card boundaries.
    walk_tick = (walk_tick + 1) AND 3
    GOSUB step_local
    GOSUB step_remotes
    ' Starting a step also lifts the hero into a sprite. Stage one row on
    ' that frame and up to two on each following frame.
    IF #light_row > 0 AND #light_row < 11 THEN GOSUB stage_light_row
    IF #light_row < 11 THEN GOSUB stage_light_row
    RETURN
END

' ---- Your hero ----------------------------------------------------------------

step_local: PROCEDURE
    IF local_ready = 0 OR local_slot > 14 THEN RETURN
    IF moving = 0 THEN
        GOSUB try_start_move
        IF moving THEN GOSUB place_me_sprite
        RETURN
    END IF
    IF walk_tick = 0 THEN RETURN
    IF me_x < me_col * 8 THEN me_x = me_x + 1
    IF me_x > me_col * 8 THEN me_x = me_x - 1
    IF me_y < me_row * 8 THEN me_y = me_y + 1
    IF me_y > me_row * 8 THEN me_y = me_y - 1
    IF me_x = me_col * 8 AND me_y = me_row * 8 THEN
        ' Arrived. Keep sliding if the disc is still held; otherwise stand here.
        moving = 0
        ' Stepping onto a signpost names the room its road leads to.
        tree_i = me_row * 20 + me_col
        FOR tree_k = 0 TO 3 : IF sign_cells(tree_k) = tree_i THEN sign_check = 1 : sign_hit = tree_i
        NEXT tree_k
        GOSUB try_start_move
        IF moving = 0 THEN
            ecell = me_row * 20 + me_col : GOSUB draw_cell
            RETURN
        END IF
    END IF
    GOSUB place_me_sprite
    RETURN
END

' Starts a one-card step in the disc's direction when that card is open.
' A diagonal tries the horizontal step first. Walking into a gate asks the
' main loop to cross instead.
try_start_move: PROCEDURE
    IF gate_request OR #npc_request OR #map_menu THEN RETURN
    IF #release_disc THEN
        ' Wait for the disc to be let go, but at most half a second: a
        ' controller that never reads exactly centred must not lock it.
        IF #pad_now AND #release_disc > 1 THEN #release_disc = #release_disc - 1 : RETURN
        #release_disc = 0
    END IF
    IF #invite_open THEN
        ' JOIN PARTY? in the corner: the top button or ENTER accepts, CLEAR declines.
        #ck = CONT.KEY
        IF (#pad_now AND $E0) = $A0 THEN #ck = KEY_ENTER
        IF #ck = KEY_ENTER OR #ck = KEY_CLEAR THEN
            #chat_arg = 0 : IF #ck = KEY_ENTER THEN #chat_arg = 1
            GOSUB door_restore : #invite_open = 0
            request_kind = LOAD_PARTY : GOSUB api_post : GOSUB api_close
            FOR #qi = 1 TO 30 : IF CONT.KEY = #ck THEN WAIT
        NEXT #qi  ' let go of the key (at most half a second)
            RETURN
        END IF
    END IF
    IF #fish_cell <> ABSENT THEN RETURN
    IF #held_menu = MENU_TOGGLE OR #held_menu = MENU_CHAT THEN
        ' Acts once per press; a key still held (or stuck) doesn't stop the disc.
        IF #toggle_held = 0 THEN
            #toggle_held = 1
            IF #held_menu = MENU_TOGGLE THEN GOSUB toggle_stance ELSE GOSUB chat_strip
            RETURN
        END IF
    ELSEIF #held_menu THEN
        #map_menu = #held_menu : RETURN
    END IF
    IF #shot OR #button_held = 2 THEN RETURN
    IF (#pad_now AND $E0) = $A0 THEN RETURN  ' a held top button aims instead of walking
    IF #after_shot THEN
        ' After a shot aimed with the disc, wait (at most half a second) for it
        ' to be let go before walking.
        IF #pad_now AND #after_shot > 1 THEN #after_shot = #after_shot - 1 : RETURN
        #after_shot = 0
    END IF
    try_col = me_col : try_row = me_row : edge_dir = 0
    IF #pad_now AND 8 THEN
        #facing = IN_LEFT : GOSUB place_me_sprite  ' turn even when blocked
        IF me_col > 0 THEN try_col = me_col - 1 ELSE edge_dir = IN_LEFT
    ELSEIF #pad_now AND 2 THEN
        #facing = IN_RIGHT : GOSUB place_me_sprite
        IF me_col < 19 THEN try_col = me_col + 1 ELSE edge_dir = IN_RIGHT
    END IF
    IF edge_dir THEN GOTO edge_request
    IF try_col <> me_col THEN
        etile = #area_tiles(me_row * 20 + try_col)
        IF etile = NPC_TILE THEN GOTO bump_npc
        IF etile < 2 THEN GOTO begin_move
        IF etile = 6 OR etile = 7 THEN
            IF me_row * 20 + try_col = gate_ok THEN GOTO begin_move  ' an open gate at the edge: stand on it
            ' Only the Training Grounds' gates can be locked: elsewhere step on at once.
            IF area_id <> 1 AND (try_col = 0 OR try_col = 19 OR me_row = 0 OR me_row = 10) THEN GOTO begin_move
            gate_col = try_col : gate_row = me_row : gate_request = 1
            RETURN
        END IF
        try_col = me_col
    END IF
    IF #pad_now AND 4 THEN
        #facing = IN_UP
        IF me_row > 0 THEN try_row = me_row - 1 ELSE edge_dir = IN_UP
    ELSEIF #pad_now AND 1 THEN
        #facing = IN_DOWN
        IF me_row < 10 THEN try_row = me_row + 1 ELSE edge_dir = IN_DOWN
    END IF
    IF edge_dir THEN GOTO edge_request
    IF try_row = me_row THEN RETURN
    etile = #area_tiles(try_row * 20 + me_col)
    IF etile = 6 OR etile = 7 THEN
        IF try_row * 20 + me_col = gate_ok THEN GOTO begin_move
        IF area_id <> 1 AND (me_col = 0 OR me_col = 19 OR try_row = 0 OR try_row = 10) THEN GOTO begin_move
        gate_col = me_col : gate_row = try_row : gate_request = 1
        RETURN
    END IF
    IF etile = NPC_TILE THEN GOTO bump_npc
    IF etile >= 2 THEN RETURN
    GOTO begin_move
edge_request:
    ' Walking off an open edge leads into the next room at the same spot along
    ' it (the realm knows which edges are open); a closed edge does nothing.
    ' Standing on a gate at the edge, it is the gate the hero goes through.
    gate_here = 0 : etile = #area_tiles(me_row * 20 + me_col)
    IF etile = 6 OR etile = 7 THEN gate_here = 1
    gate_col = me_col : gate_row = me_row : gate_request = 1
    RETURN
begin_move:
    ' No two creatures stand on one card. A wolf blocks the way. A hero can be
    ' passed only by walking straight on to the free card beyond it.
    #tcell = try_row * 20 + try_col : GOSUB cell_taken
    IF #taken = 2 THEN RETURN  ' an enemy blocks the way; face it and fight
    IF #taken THEN
        #pcol = try_col * 2 - me_col : #prow = try_row * 2 - me_row
        IF #pcol >= 20 OR #prow >= 11 THEN RETURN
        #tcell = #prow * 20 + #pcol
        IF #area_tiles(#tcell) >= 2 THEN RETURN
        GOSUB cell_taken
        IF #taken OR #queued_steps + 2 > MAX_CARD_STEPS THEN RETURN
        GOSUB step_one
        try_col = #pcol : try_row = #prow
    END IF
    IF #queued_steps >= MAX_CARD_STEPS THEN RETURN
    GOSUB step_one
    RETURN
bump_npc:
    #npc_col = try_col : #npc_row = try_row : #npc_request = 1
    RETURN
END

' Queue one card step to try_col, try_row.
step_one: PROCEDURE
    #queued_steps = #queued_steps + 1
    ' Leave the old card first, so whatever else stands there shows again.
    moving = 1
    ecell = me_row * 20 + me_col
    me_col = try_col : me_row = try_row
    GOSUB draw_cell
    IF #night THEN GOSUB start_relight
    RETURN
END

' #taken = 2 when a living wolf stands on card #tcell, 1 when another hero
' stands on (or is walking to) it.
cell_taken: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_cell_taken : POKE $7FFF,$7A51
    RETURN
END

harvest_bitmaps:
    BITMAP "........"   ' 59 rock mound (copper node)
    BITMAP "...##..."
    BITMAP "..####.."
    BITMAP ".##.###."
    BITMAP ".######."
    BITMAP "###.####"
    BITMAP "########"
    BITMAP "........"
    BITMAP ".#....#."   ' 60 honeyweed
    BITMAP "###..###"
    BITMAP ".#.#..#."
    BITMAP "...#.#.."
    BITMAP ".#.#.#.#"
    BITMAP "..###.#."
    BITMAP "...###.."
    BITMAP "....#..."
corpse_bitmap:
    ' A fallen hero: a body lying on its side.
    BITMAP "........"
    BITMAP "........"
    BITMAP "........"
    BITMAP ".XX....."
    BITMAP "XXXXXXX."
    BITMAP ".XXXXXXX"
    BITMAP "..X..X.."
    BITMAP "........"

' ---- Other heroes ---------------------------------------------------------------

step_remotes: PROCEDURE
    IF roster_size < 2 THEN RETURN
    #roster_age = #roster_age + 1
    IF #roster_age = ROSTER_GRACE THEN
        FOR rh = 0 TO 14
            IF rh <> local_slot THEN #room_xy(rh) = ABSENT
        NEXT rh
        roster_size = 1 : GOSUB update_remotes
        RETURN
    END IF
    IF #peers_walking = 0 THEN RETURN
    FOR rh = 0 TO 14
        IF #depth(rh) THEN GOSUB step_peer
    NEXT rh
    RETURN
END

' Only a validated roster changes membership. Queues survive missed polls.
update_remotes: PROCEDURE
    #roster_age = 0
    FOR rh = 0 TO 14
        #new_cell = ABSENT
        IF rh <> local_slot AND #room_xy(rh) <> ABSENT THEN
            #new_cell = ((#room_xy(rh) AND 255) / 8) * 20 + (#room_xy(rh) / 2048)
        END IF
        IF #feet(rh) = ABSENT OR #new_cell = ABSENT THEN
            IF #feet(rh) <> #new_cell THEN GOSUB place_peer
        ELSEIF #new_cell <> #tail_cell(rh) THEN
            GOSUB queue_route
        ELSEIF #depth(rh) = 0 THEN
            #warm(rh) = 0
        END IF
    NEXT rh
    IF #peers_walking THEN GOSUB choose_peer_sprites
    RETURN
END

retry_delay: PROCEDURE
    FOR retry_frame = 1 TO 45
        GOSUB room_frame
    NEXT retry_frame
    RETURN
END

fetch_menu_text: PROCEDURE
    #menu_len = 0 : #menu_release = 1 : idle_frames = 0
    GOSUB api_post
    IF fn_ok = 0 THEN RETURN
    IF reply_len > 0 AND reply_len <= 128 THEN
        #menu_len = reply_len
        FOR cell = 0 TO reply_len - 1
            key_char = PEEK(FN_RX + cell) AND 255
            IF key_char < 32 OR key_char > 126 THEN #menu_len = 0
            IF key_char >= 97 AND key_char <= 122 THEN key_char = key_char - 32
            #menu_text(cell) = key_char
        NEXT cell
    END IF
    GOSUB api_close
    RETURN
END

list_controls: PROCEDURE  ' the button selects; no hint needed
    RETURN
END

inventory_item: PROCEDURE
    #text_offset = 12 + #list_pick * 30
    #item_action = 0
item_menu:
    CLS
    text_pos = 0 : text_color = 6 : GOSUB print_menu_line
    GOSUB list_controls
item_choices:
    text_color = 7 : IF #item_action = 0 THEN text_color = 6
    PRINT AT 60 COLOR text_color,"USE ONE"
    text_color = 7 : IF #item_action = 1 THEN text_color = 6
    PRINT AT 80 COLOR text_color,"DISCARD ONE"
    text_color = 7 : IF #item_action = 2 THEN text_color = 6
    PRINT AT 100 COLOR text_color,"BACK TO INVENTORY"
item_wait:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU THEN RETURN
    IF input_code = IN_UP AND #item_action > 0 THEN #item_action = #item_action - 1 : GOTO item_choices
    IF input_code = IN_DOWN AND #item_action < 2 THEN #item_action = #item_action + 1 : GOTO item_choices
    IF input_code <> IN_BUTTON THEN GOTO item_wait
    IF #item_action = 2 THEN RETURN
    IF #item_action = 0 THEN request_kind = USE_ITEM : GOTO submit_item
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 0, 2
    ASM STRING "DISCARD ONE?"
    ASM DECLE 0
    text_pos = 40 : text_color = 7 : GOSUB print_menu_line
    GOSUB list_controls
    #confirm_drop = 0
item_confirm:
    text_color = 6 : IF #confirm_drop THEN text_color = 7
    PRINT AT 100 COLOR text_color,"KEEP ITEM"
    text_color = 7 : IF #confirm_drop THEN text_color = 6
    PRINT AT 120 COLOR text_color,"DISCARD ONE"
item_confirm_wait:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU THEN RETURN
    IF input_code = IN_UP THEN #confirm_drop = 0 : GOTO item_confirm
    IF input_code = IN_DOWN THEN #confirm_drop = 1 : GOTO item_confirm
    IF input_code <> IN_BUTTON THEN GOTO item_confirm_wait
    IF #confirm_drop = 0 THEN GOTO item_menu
    request_kind = DISCARD_ITEM
submit_item:
    GOSUB fetch_menu_text
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 0, 6
    ASM STRING "INVENTORY"
    ASM DECLE 0
    IF #menu_len = 21 AND #menu_text(0) = 82 THEN
        #text_offset = 1 : text_pos = 60 : text_color = 7 : GOSUB print_menu_line
    ELSE
        ASM CALL say_text
        ASM DECLE $200 + 60, 2
        ASM STRING "NO REPLY FROM REALM"
        ASM DECLE 0
        ASM CALL say_text
        ASM DECLE $200 + 80, 7
        ASM STRING "CHECK YOUR INVENTORY"
        ASM DECLE 0
    END IF
item_result_wait:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU THEN RETURN
    IF input_code <> IN_BUTTON THEN GOTO item_result_wait
    RETURN
END

append_discovery: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_append_discovery : POKE $7FFF,$7A51
    RETURN
END

' Keypad 5 switches stance, shown on the HUD row and sent with each attack:
' warrior offensive/defensive, priest shadow (harm) / holy (heal), mage
' fire (damage) / ice (less damage, freezes).
toggle_stance: PROCEDURE
    #stance = 1 - #stance
    #qi = 8 + (hero_cls * 2 + #stance) * 9
    GOSUB table_notice
    RETURN
END


ghost_inks:
    DATA 7,$1000,0  ' white, gray, black

stance_text:  ' STANCE: then six 9-letter names
    DATA 83,84,65,78,67,69,58,32
    DATA 79,70,70,69,78,83,73,86,69
    DATA 68,69,70,69,78,83,73,86,69
    DATA 83,72,65,68,79,87,32,32,32
    DATA 72,79,76,89,32,32,32,32,32
    DATA 70,73,82,69,32,32,32,32,32
    DATA 73,67,69,32,32,32,32,32,32

' A hero standing on the road (path tile 1) is shown as a sprite when one is
' free, so the road stays under it instead of a card with grass behind it.
peer_road: PROCEDURE
    ra = #peer_mob(rh)
    IF ra = 0 THEN
        IF #party_ink(rh) = 0 THEN RETURN  ' only party members get sprites
        FOR ea = 1 TO 2
            IF #owner(ea) = ABSENT THEN ra = ea : #owner(ra) = rh : #peer_mob(rh) = ra : GOTO peer_road_show
        NEXT ea
        RETURN
    END IF
peer_road_show:
    eh = rh : GOSUB hero_card
    SPRITE ra,$0208 + #px(rh),$0110 + #py(rh) + #pflip(rh),#ecard
    #shown(rh) = ABSENT : ecell = #feet(rh) : GOSUB draw_cell
    RETURN
END

    ' Page 1 of the $7000 window: hidden at power-up (the EXEC probes $7000),
    ' switched in once at start (select_pages) and kept. ECS-style page flip.
    ASM ORG $7000:1



' The screen viewer lives in page 6.
' Menu 3's VOICES list (page 15).



step_peer: PROCEDURE
    IF #lead(rh) THEN #lead(rh) = #lead(rh) - 1 : RETURN
    ra = #peer_mob(rh)
    IF #stride(rh) = 0 THEN
        #direction(rh) = #route(rh * 16 + #head(rh)) - #feet(rh)
        IF ra AND #wanted(rh) = 0 THEN
            SPRITE ra,0 : #owner(ra) = ABSENT : #peer_mob(rh) = 0 : ra = 0
            #shown(rh) = #feet(rh) : ecell = #feet(rh) : GOSUB draw_cell
        END IF
        IF ra = 0 AND #wanted(rh) THEN
            ' Only party members glide as sprites; others hop card to card.
            IF #party_ink(rh) = 0 THEN GOTO peer_advance
            FOR ea = 1 TO 2
                IF #owner(ea) = ABSENT THEN ra = ea : GOTO peer_claim
            NEXT ea
            GOTO peer_advance
peer_claim:
            #owner(ra) = rh : #peer_mob(rh) = ra
            ' STIC latches MOB registers at VBlank. Stage it over the standing
            ' card for one frame before exposing the terrain underneath.
            eh = rh : GOSUB hero_card
            SPRITE ra,$0208 + #px(rh),$0110 + #py(rh) + #pflip(rh),#ecard
            RETURN
        END IF
    END IF
peer_advance:
    ' Match local walking unless a deep queue needs to catch up.
    #pixels = 1
    IF #depth(rh) > 5 THEN
        IF #stride(rh) < 7 THEN #pixels = 2  ' Always land exactly on corners.
    ELSEIF walk_tick = 0 THEN
        RETURN
    END IF
    IF ra AND #shown(rh) <> ABSENT THEN
        #shown(rh) = ABSENT : ecell = #feet(rh) : GOSUB draw_cell
    END IF
    IF #direction(rh) = 1 THEN
        #px(rh) = #px(rh) + #pixels : #pflip(rh) = FLIP
    ELSEIF #direction(rh) = -1 THEN
        #px(rh) = #px(rh) - #pixels : #pflip(rh) = 0
    ELSEIF #direction(rh) = 20 THEN
        #py(rh) = #py(rh) + #pixels
    ELSE
        #py(rh) = #py(rh) - #pixels
    END IF
    #stride(rh) = #stride(rh) + #pixels
    IF #stride(rh) = 8 THEN
        #stride(rh) = 0 : #old_cell = #feet(rh) : #feet(rh) = #old_cell + #direction(rh)
        #head(rh) = (#head(rh) + 1) AND 15 : #depth(rh) = #depth(rh) - 1
        IF ra = 0 THEN
            #shown(rh) = #feet(rh) : ecell = #old_cell : GOSUB draw_cell
            ecell = #feet(rh) : GOSUB draw_cell
        END IF
        IF #depth(rh) = 0 THEN
            IF #area_tiles(#feet(rh)) = 1 THEN
                GOSUB peer_road
            ELSEIF ra THEN
                SPRITE ra,0 : #owner(ra) = ABSENT : #peer_mob(rh) = 0
                #shown(rh) = #feet(rh) : ecell = #feet(rh) : GOSUB draw_cell
            END IF
            #peers_walking = #peers_walking - 1
            IF #peers_walking >= 6 THEN GOSUB choose_peer_sprites
            RETURN
        END IF
    END IF
    IF ra THEN
        eh = rh : #walk_phase = #px(rh) + #py(rh) + 2 : GOSUB walking_hero_card
        SPRITE ra,$0208 + #px(rh),$0110 + #py(rh) + #pflip(rh),#ecard
    END IF
    RETURN
END


' Work backwards from the observed destination so trail can be appended atomically.
' Prefer a straight run or one turn, continuing the previous axis out of the tail.
queue_route: PROCEDURE
    #start_cell = #tail_cell(rh)
    #sx = #start_cell % 20 : #sy = #start_cell / 20
    #gx = #new_cell % 20 : #gy = #new_cell / 20
    IF ABS(#gx - #sx) + ABS(#gy - #sy) > MAX_TRAIL THEN GOTO peer_warp
    #vertical_first = 1
    IF #arrival_dir(rh) = 20 OR #arrival_dir(rh) = -20 THEN #vertical_first = 0
    ' When the endpoint reverses the old heading, turn onto the other axis first.
    IF (#arrival_dir(rh) = 1 AND #gx < #sx) OR (#arrival_dir(rh) = -1 AND #gx > #sx) THEN #vertical_first = 0
    IF (#arrival_dir(rh) = 20 AND #gy < #sy) OR (#arrival_dir(rh) = -20 AND #gy > #sy) THEN #vertical_first = 1
    GOSUB try_corner
    IF #length = 0 THEN
        #vertical_first = 1 - #vertical_first : GOSUB try_corner
        IF #length = 0 THEN GOSUB find_detour
    END IF
    IF #length = 0 OR #depth(rh) + #length > 16 THEN GOTO peer_warp
    IF #depth(rh) = 0 THEN
        ' Buffer a fresh short walk once. A refill just after underrun can play immediately.
        #lead(rh) = 0
        IF #warm(rh) = 0 AND #length < 4 THEN #lead(rh) = LEAD_FRAMES
        #peers_walking = #peers_walking + 1
    END IF
    #warm(rh) = 1
    IF #length > 1 THEN
        #arrival_dir(rh) = #new_cell - #trail(1)
    ELSE
        #arrival_dir(rh) = #new_cell - #start_cell
    END IF
    WHILE #length
        #length = #length - 1
        #route(rh * 16 + ((#head(rh) + #depth(rh)) AND 15)) = #trail(#length)
        #depth(rh) = #depth(rh) + 1
    WEND
    #tail_cell(rh) = #new_cell
    RETURN
peer_warp:
    GOSUB place_peer
    RETURN
END


gate_card: PROCEDURE
    ' Forest and lake exits are just the trail running on (areas 4-9).
    IF wild_room OR area_id = GRAVEYARD THEN #ecard = tile_words(1) : RETURN
    #col = ecell % 20
    IF #col = 0 OR #col = 19 THEN #ecard = $0800 + 42 * 8 + 3
    RETURN
END


' Every 15 frames (4 times a second) ghosts swap between white and gray, and
' each standing ghost card or sprite is redrawn in the new color.
ghost_flicker: PROCEDURE
    #ghost_phase = #ghost_phase + 1 : IF #ghost_phase > 2 THEN #ghost_phase = 0
    IF local_ready = 0 THEN RETURN
    IF #spirit THEN ecell = me_row * 20 + me_col : GOSUB draw_cell
    FOR rh = 0 TO 14
        IF rh <> local_slot AND #hero_class(rh) >= 3 AND #hero_class(rh) <= 5 THEN
            IF #shown(rh) <> ABSENT THEN ecell = #shown(rh) : GOSUB draw_cell
        END IF
    NEXT rh
    FOR ra = 1 TO 6
        rh = #owner(ra)
        IF rh <> ABSENT THEN
            IF #hero_class(rh) >= 3 AND #hero_class(rh) <= 5 THEN
                eh = rh : #walk_phase = #px(rh) + #py(rh) + 2 : GOSUB walking_hero_card
                SPRITE ra,$0208 + #px(rh),$0110 + #py(rh) + #pflip(rh),#ecard
            END IF
        END IF
    NEXT ra
    RETURN
END


' Party vitals at the left: per other member its name in its party color and
' under it its health and energy cards (party_gauges).
apply_party: PROCEDURE
    #party_new = (#party_n <> #next_party)
    FOR #pk = 0 TO 25 : IF #pv(#pk) <> #next_pv(#pk) THEN #party_new = 1
    NEXT #pk
    IF #party_new = 0 THEN RETURN
    FOR #pk = 0 TO 25 : #pv(#pk) = #next_pv(#pk) : NEXT #pk
    ' Give back the cells of a member who left, then draw who is there.
    #pf = #party_n : #party_n = 0
    IF #pf > #next_party THEN
        FOR #pk = #next_party * 10 TO 19
            ecell = party_at(#pk) : GOSUB draw_cell
        NEXT #pk
    END IF
    #party_n = #next_party : GOSUB draw_party
    RETURN
END


draw_party: PROCEDURE
    ' Per member two rows at the left: the name, then its health and energy bars.
    IF #party_n = 0 THEN RETURN
    GOSUB draw_gauges
    FOR #pk = 0 TO #party_n * 10 - 1
        #lq = #pk / 10 : #lx = #pk % 10 : ecell = party_at(#pk)
        IF #lx < 6 THEN
            #ecard = (#pv(#lq * 13 + #lx + 1) - 32) * 8 + vital_inks((#pv(#lq * 13) - 48) AND 3)
        ELSE
            #g = 2 + #lq * 2 : IF #lx >= 8 THEN #g = #g + 1
            #lx = (#lx - 6) AND 1 : GOSUB bar_card
        END IF
        GOSUB overlay_art : GOSUB show_card
    NEXT #pk
    RETURN
END


' After dying: what to do now, in the messages.
died_notice: PROCEDURE
    death_note = 0
    FOR level_no = 6 TO 8 : GOSUB level_line : #notice_color = 7 : GOSUB push_notice : NEXT level_no
    RETURN
END

fenris_rises: PROCEDURE
    FOR #lc = 0 TO 40 STEP 20
        FOR #pk = 0 TO 19 : #notice_text(#pk) = fenris_text(#lc + #pk) : NEXT #pk
        #notice_color = 7 : GOSUB push_notice
    NEXT #lc
    RETURN
END

fenris_text:
    DATA 70,69,78,82,73,83,32,82,73,83,69,83,32,65,78,68,32,32,32,32  ' FENRIS RISES AND
    DATA 82,79,65,82,83,32,65,84,32,89,79,85,82,32,32,32,32,32,32,32  ' ROARS AT YOUR
    DATA 65,82,82,73,86,65,76,32,32,32,32,32,32,32,32,32,32,32,32,32  ' ARRIVAL


' A level gained in a fight: five seconds of gold border and your name
' flashing yellow and white, while three pairs of lines say what changed.
level_frame: PROCEDURE
    #level_up_frames = #level_up_frames - 1
    IF #level_up_frames = 299 OR #level_up_frames = 199 OR #level_up_frames = 99 THEN
        level_no = (299 - #level_up_frames) / 50 : #notice_color = 6 : IF level_no THEN #notice_color = 7
        GOSUB level_line : GOSUB push_notice  ' (drawing the stack uses #lc)
        level_no = level_no + 1 : #notice_color = 7 : GOSUB level_line : GOSUB push_notice
    END IF
    BORDER 0 : IF #level_up_frames > 60 THEN IF #level_up_frames AND 8 THEN BORDER 6
    IF (#level_up_frames AND 7) = 0 THEN
        FOR #lx = 0 TO 5 : POKE $200 + HUD_ROW + #lx,PEEK($200 + HUD_ROW + #lx) XOR 1 : NEXT #lx
    END IF
    IF #level_up_frames = 0 THEN GOSUB draw_hud
    RETURN
END


' Fishable water on the card the hero faces sets #shore_cell.
water_ahead: PROCEDURE
    #shore_cell = ABSENT
    IF moving THEN RETURN
    #near_cell = me_row * 20 + me_col + fx_deltas(#facing - 1)
    IF #facing = IN_LEFT AND me_col = 0 THEN RETURN
    IF #facing = IN_RIGHT AND me_col = 19 THEN RETURN
    IF #near_cell < 220 THEN IF #area_tiles(#near_cell) = FISHING_TILE THEN #shore_cell = #near_cell
    RETURN
END





' Shows the 20-character line at stance_text(#qi) as a system message, with a tink.
table_notice: PROCEDURE
    FOR #pk = 0 TO 19
        #notice_text(#pk) = 32
        IF #pk < 8 THEN #notice_text(#pk) = stance_text(#pk)
        IF #pk >= 8 AND #pk < 17 THEN #notice_text(#pk) = stance_text(#qi + #pk - 8)
    NEXT #pk
    #notice_color = 6 : #tink_frames = 8
    GOSUB push_notice
    RETURN
END


' Channel B normally mixes tone and noise for impacts. Sweep noise alone
' past the blade, then restore the impact mix without touching A or C.
whoosh_frame: PROCEDURE
    #whoosh_frames = #whoosh_frames - 1
    IF #whoosh_frames THEN
        SOUND 4,whoosh_noise(#whoosh_frames),$1C
        SOUND 2,,whoosh_volume(#whoosh_frames)
    ELSE
        SOUND 2,,0
        SOUND 4,9,$38
    END IF
    RETURN
END

' Read from 9 down to 1. Short rise, softer falling tail.
whoosh_noise:
    DATA 0,22,17,12,8,5,3,5,9,15
whoosh_volume:
    DATA 0,3,5,7,8,10,11,10,8,5

' A spirit sees in grays: the ground is gray, and each card's color becomes
' black or white by how dark it is (gray itself turns black, so it shows on
' the gray ground). The stack-advance bit is kept.
spirit_gray: PROCEDURE
    ' Leave the gray ground bare instead of turning light grass into black dots.
    IF #gcard >= GRASS_CARD AND #gcard <= LAST_GRASS THEN #gcard = 0 : RETURN
    #gcard = (#gcard AND $EFF8) + gray_tone((#gcard AND 7) + (#gcard AND $1000) / $0200)
    RETURN
END

gray_tone:
    ' black blue red tan dkgrn green yellow white gray cyan orange brown pink ltblue yelgrn purple
    DATA 0,0,7,7,0,0,7,7,0,7,7,0,7,7,7,0

' Pick one BACKTAB word per terrain cell before the object layer replaces
' paths under NPCs and drawbridges. The terrain codes still drive movement.
prepare_terrain: PROCEDURE
    #old_inn_front = #inn_exterior : #inn_exterior = 0
    IF area_id < 10 THEN #room_ground = area_ground(area_id) ELSE #room_ground = 4
    IF #inside_inn THEN #room_ground = 0
    ' Wild rooms (trees sway, harvest art): the forests and lake, and the
    ' backlands, mine road, fields and pasture (areas 14-17).
    wild_room = 0 : IF area_id >= 4 AND area_id <= 9 THEN IF area_id <> 6 THEN wild_room = 1
    IF area_id >= 14 AND area_id <= 17 THEN wild_room = 1
    IF area_id = 15 THEN #room_ground = 11  ' the Old Mine Road's olive forest floor
    IF area_id = COPPER_BELL THEN #room_ground = 10  ' orange boards
    IF area_id = TRAINERS_HALL THEN #room_ground = 10  ' a wooden floor
    IF area_id = BASEMENT THEN #room_ground = 8  ' a stone floor, seen where the torch reaches
    IF area_id >= 19 THEN #room_ground = 8  ' Finkeep Castle and its cellars: stone
    IF area_id >= 38 THEN #room_ground = 1  ' the Haunted Cellar: cold blue flagstones
    #has_water = 0
    FOR ecell = 0 TO 219
        #ltile = #area_tiles(ecell)
        #ecard = tile_words(#ltile)
        IF area_id = COPPER_BELL THEN
            GOSUB inn_card
        ELSEIF area_id = BASEMENT THEN
            GOSUB basement_card
        ELSEIF #ltile = 1 THEN
            GOSUB path_card
        ELSEIF #ltile = 2 THEN
            GOSUB wall_card
            IF area_id = GRAVEYARD THEN GOSUB grave_card
            ' Copper bell above the front door. Keep the silhouette inside the masonry.
            IF area_id = VILLAGE AND ecell = 54 THEN #ecard = $1800 + 50 * 8 + 2
        ELSEIF #ltile = 4 THEN
            #has_water = 1
        ELSEIF #ltile = 7 THEN
            GOSUB gate_card
        ELSEIF #ltile = 3 THEN
            ' Wild rooms: three trees in four sway (tree_frame); the rest stay.
            IF wild_room THEN IF (ecell * 5 + ecell / 20) AND 3 THEN #ecard = TREE_CARD
        END IF
        #base_cards(ecell) = #ecard
        #quest_cards(ecell) = 0
    NEXT ecell
    ' Scatter once per room, before the object layer. Leave paths, stone and
    ' water alone. Turn the pattern around in even rooms to vary the spacing.
    IF #room_ground = 4 OR area_id = BASEMENT THEN
        FOR #tuft = 0 TO 10
            ecell = grass_spots(#tuft)
            IF (area_id AND 1) = 0 THEN ecell = 219 - ecell
            IF #area_tiles(ecell) = 0 THEN
                #ecard = GRASS_CARD + ((#tuft + area_id) % 3) * 8
                IF area_id = BASEMENT THEN #ecard = $1800 + 47 * 8  ' Chips of stone
                #base_cards(ecell) = #ecard
            END IF
        NEXT #tuft
    END IF
    ' Older realms still have the six-card building. Only decorate the new footprint.
    IF area_id = VILLAGE AND #area_tiles(74) = 6 AND #area_tiles(32) = 2 AND #area_tiles(96) = 2 THEN GOSUB inn_front
    RETURN
END

' Eleven possible spots on the 20 by 11 map, staggered across the open areas.
grass_spots:
    DATA 26,41,51,77,84,121,134,147,171,185,177

' The stone stoop lines up with the original door at (14,3). Only artwork
' changes here. The village terrain packet owns the solid cards and stairs.
inn_front: PROCEDURE
    #inn_exterior = 1
    ' Close the boundary seam where the roof meets the north wall.
    #base_cards(12) = $1810 : #base_cards(13) = $1810
    FOR #col = 0 TO 4
        #base_cards(32 + #col) = ridge(#col)
        #base_cards(92 + #col) = foundation(#col)
    NEXT #col
    FOR #col = 0 TO 6
        #base_cards(51 + #col) = eaves(#col)
        #base_cards(71 + #col) = frontage(#col)
    NEXT #col
    RETURN
END

ridge:
    DATA $0922,$0932,$0932,$0962,$092A
eaves:
    DATA $09C2,$096A,$096A,$0996,$096A,$096A,$09CA
frontage:
    DATA $08BA,$09D6,$1972,$08A3,$1972,$09D6,$08BA
foundation:
    DATA $1808,$1818,$19E0,$1808,$1818

' Black behind the eaves, windows and plinth. The hearth keeps the windows
' and sign lit even if the hero is all the way across the village at night.
facade_style: PROCEDURE
    IF #night THEN
        IF ecell = 54 OR (ecell >= 71 AND ecell <= 77) OR (ecell >= 92 AND ecell <= 96) THEN #style = DIM_PLANE
        RETURN
    END IF
    IF ecell < 52 OR ecell > 97 THEN RETURN
    #col = ecell % 20
    IF #col < 12 OR #col > 17 THEN RETURN
    IF #col = 17 THEN
        #style = EDGE_PLANE
    ELSE
        #style = DIM_PLANE
        IF #col = 12 THEN #style = DIM_PLANE + EDGE_PLANE
    END IF
    RETURN
END

picker_prompt: PROCEDURE
    IF menu_key = MENU_EXIT THEN
        ASM CALL say_text
        ASM DECLE $200 + 20, 7
        ASM STRING "10 MIN COOLDOWN"
        ASM DECLE 0
    END IF
    RETURN
END

set_figure: PROCEDURE
    #base_cards(ecell) = figure_words(etile)
    IF area_id = COPPER_BELL AND etile = 1 THEN #base_cards(ecell) = $0800 + 62 * 8 + 7
    IF area_id = GRAVEYARD AND etile = 1 THEN #base_cards(ecell) = $0800 + 62 * 8 + 6  ' Golden angel
    RETURN
END

' The Graveyard's inner walls are its headstones: white stones and brown
' wooden crosses in a checker, with verdigris statues at the four corners.
' (The ground is gray, so nothing here may be gray.)

' GRAM 59-62. Trestle ends, planked top and Branst in a white apron.
inn_bitmaps:
    DATA $3F00,$7F7F,$3F00,$3030
    DATA $FF00,$FFFF,$FF00,$0000
    DATA $FC00,$FEFE,$FC00,$0C0C
    DATA $7E3C,$3C24,$BD5A,$243C


' Discovery can close a gate again. Restore the same orientation as on entry.
scenery_state: PROCEDURE
    #ltile = #area_tiles(ecell)
    ' The stairs are permanent doors. Keep their hand-drawn treads.
    IF #ltile = 6 AND #inside_inn THEN #qcard = #base_cards(ecell) : RETURN
    IF #qstate = 1 THEN
        IF #ltile = 8 THEN #qcard = $09D3 : RETURN
        #qcard = $09C3
        IF ecell % 20 THEN IF #area_tiles(ecell - 1) = #ltile THEN #qcard = $09CB
    ELSE
        #ecard = tile_words(#ltile)
        IF #ltile = 7 THEN GOSUB gate_card
        #qcard = #ecard
    END IF
    RETURN
END



' GRAM 41-52 replace menu art only while on the map. Both rooms use the
' same definitions throughout a slide. Byte pairs pack the top row first.
edge_bitmaps:
    DATA $01FF,$FF01,$1111,$FF11   ' Wall ending flush against the energy gauge
    DATA $92FE,$92FE,$FE92,$FE92   ' Side gate with horizontal bars
    DATA $7F3F,$FFDF,$FFFD,$3F7F   ' Road ends west
    DATA $FEFC,$FFFB,$FFBF,$FCFE   ' East
    DATA $7E3C,$FDFF,$BFFF,$FBFF   ' North
    DATA $DFFF,$FDFF,$BFFF,$3C7E   ' South
    ' Three small grass clumps, each at a different height in the card.
    DATA $0000,$0000,$2808,$0010
    DATA $0000,$0A08,$0004,$0000
    DATA $0000,$5410,$0028,$0000
    ' Hanging bell, long floorboard and a flame on the grate.
    DATA $18FF,$663C,$7E66,$18FF
    DATA $00FF,$0000,$0000,$0000
    DATA $0800,$2C0A,$767E,$7E3C

' The lake has one wolf. Anchor its double-size sprite at the feet, keeping
' one combat cell. Behind foreground ink so heroes and hit flashes stay visible.
lake_wolf_sprite: PROCEDURE
    IF #wolf_count = 0 THEN SPRITE 5,0 : RETURN
    #wolf_cell = #wolves(0)
    #gcard = PEEK(#active_styles + #wolf_cell)  ' hidden in the dark, not the dim ring
    IF #gcard >= VARPTR #room_art(NEAR_DARK) AND #gcard < VARPTR #room_art(DIM_PLANE) THEN SPRITE 5,0 : RETURN
    #wolf_art = figure_words(2) OR $2000
    IF #spirit THEN #wolf_art = #wolf_art AND $EFF8
    SPRITE 5,$0604 + (#wolf_cell % 20) * 8,$0208 + (#wolf_cell / 20) * 8,#wolf_art
    RETURN
END

' Four frames per second. Leave the first GRAM queue free for the gauges.
animate_terrain: PROCEDURE
    IF #has_water = 0 AND area_id <> COPPER_BELL THEN RETURN
    #anim_offset = (#anim_offset + 4) AND 28
    IF area_id = COPPER_BELL THEN
        DEFINE ALTERNATE 52,1,VARPTR fire_frames(#anim_offset)
    ELSE
        DEFINE ALTERNATE 18,1,VARPTR wave_frames(#anim_offset)
    END IF
    RETURN
END


' ---- Quick chat and parties --------------------------------------------------

' Keypad 0: a strip on the bottom row cycles PARTY... and the phrases with the
' disc; ENTER says one (or opens the party screen), CLEAR or 0 closes it.
chat_strip: PROCEDURE
    IF #invite_open THEN GOSUB door_restore : #invite_open = 0
    FOR #qi = 1 TO 30 : IF CONT.KEY = 0 THEN WAIT  ' let go of 0 (at most half a second)
    NEXT #qi
    #box_len = 20 : #box_off = 17 : GOSUB corner_box
chat_draw:
    PRINT AT 221 COLOR 2,"<" : PRINT AT 238 COLOR 2,">"
    FOR #qi = 0 TO 11
        key_char = chat_text(#chat_pick * 12 + #qi) : text_pos = 224 + #qi : text_color = 6 : GOSUB print_char
    NEXT #qi
chat_wait:
    GOSUB modal_input
    #ck = CONT.KEY
    IF reload_area THEN GOTO chat_done
    IF #ck = KEY_CLEAR OR #ck = 0 THEN
        FOR #qi = 1 TO 30 : IF CONT.KEY = #ck THEN WAIT
        NEXT #qi  ' let go of the key (at most half a second)
        GOTO chat_done
    END IF
    IF input_code = IN_LEFT THEN #chat_pick = (#chat_pick + 7) % 8 : GOTO chat_draw
    IF input_code = IN_RIGHT THEN #chat_pick = (#chat_pick + 1) % 8 : GOTO chat_draw
    IF input_code <> IN_BUTTON THEN GOTO chat_wait
    IF #chat_pick = 0 THEN
        GOSUB door_restore : #release_disc = RELEASE_FRAMES : #map_menu = MENU_PARTY : RETURN
    END IF
    ' Close the strip first, then say it.
    GOSUB door_restore
    #chat_arg = #chat_pick - 1 : request_kind = LOAD_SAY : GOSUB api_post : GOSUB api_close
    GOTO chat_closed
chat_done:
    GOSUB door_restore
chat_closed:
    ' The disc and ENTER used on the strip must not also walk or open a gate.
    #release_disc = RELEASE_FRAMES
    FOR #qi = 1 TO 30 : IF CONT.KEY <> 12 THEN WAIT  ' let go of the key (at most half a second)
    NEXT #qi
    RETURN
END

' The room reply's social block (#social, 7 bytes after "$"): party slots,
' the latest phrase (slot, phrase, sequence) and a pending inviter.
apply_social: PROCEDURE
    #qi = (#social(0) - 45) + (#social(1) - 45) * 64 + (#social(2) - 45) * 4096
    IF #qi <> #party_sig THEN
        #party_sig = #qi
        FOR rh = 0 TO 14 : #party_ink(rh) = 0 : NEXT rh
        FOR #pk = 0 TO 2
            rh = #social(#pk) - 65
            IF rh < 15 THEN #party_ink(rh) = party_inks(#pk)
        NEXT #pk
        ' Repaint every hero in its new color.
        FOR rh = 0 TO 14
            IF #shown(rh) <> ABSENT THEN ecell = #shown(rh) : GOSUB draw_cell
        NEXT rh
        IF local_ready THEN ecell = me_row * 20 + me_col : GOSUB draw_cell
    END IF
    rh = #social(3) - 65
    IF rh < 15 THEN
        #qi = rh * 100 + (#social(4) - 48) * 10 + (#social(5) - 48)
        IF #qi <> #chat_seen THEN
            #chat_seen = #qi
            #pk = (#social(4) - 48 + 1) * 12
            FOR #qi = 0 TO 19
                #notice_text(#qi) = 32
                IF #qi < 12 THEN #notice_text(#qi) = chat_text(#pk + #qi)
            NEXT #qi
            #bang_ink = #party_ink(rh)
            IF #bang_ink = 0 THEN
                IF rh = local_slot THEN #bang_ink = 2 ELSE #bang_ink = $1000
            END IF
            #notice_color = #bang_ink AND 7 : IF #bang_ink = $1000 THEN #notice_color = 7
            GOSUB push_notice
            #bang_slot = rh : #bang_frames = 120
        END IF
    END IF
    rh = #social(6) - 65
    IF rh < 15 THEN
        IF #invite_open = 0 AND rh <> #invite_seen THEN
            #invite_seen = rh : #invite_open = 1
            #bang_slot = rh : #bang_ink = 7 : #bang_frames = 120
            #box_len = 11 : #box_off = 6 : GOSUB corner_box
        END IF
    ELSE
        #invite_seen = ABSENT
        IF #invite_open THEN GOSUB door_restore : #invite_open = 0
    END IF
    RETURN
END

' The "!" over a hero who just spoke or invited you, bobbing two pixels.
bang_frame: PROCEDURE
    #bang_frames = #bang_frames - 1
    IF #bang_frames = 0 THEN SPRITE 6,0 : RETURN
    IF #bang_slot = local_slot THEN
        #bx = me_x : #by = me_y
    ELSE
        IF #feet(#bang_slot) = ABSENT THEN SPRITE 6,0 : RETURN
        #bx = (#feet(#bang_slot) % 20) * 8 : #by = (#feet(#bang_slot) / 20) * 8
    END IF
    #by = #by + 1 - ((#bang_frames / 8) AND 1) * 2
    SPRITE 6,$0208 + #bx,$0108 + #by,8 + #bang_ink  ' GROM card 1 is "!"
    RETURN
END

party_inks:
    DATA 1,2,7  ' blue, red, white by party position

' PARTY... then the phrases in server order (social.PHRASES), 12 cards each.
chat_text:
    DATA 80,65,82,84,89,46,46,46,32,32,32,32
    DATA 89,69,83,32,32,32,32,32,32,32,32,32
    DATA 78,79,32,32,32,32,32,32,32,32,32,32
    DATA 67,79,77,69,32,72,69,82,69,32,32,32
    DATA 65,84,84,65,67,75,32,32,32,32,32,32
    DATA 83,84,79,80,32,32,32,32,32,32,32,32
    DATA 72,69,65,76,32,77,69,32,32,32,32,32
    DATA 80,82,79,84,69,67,84,32,77,69,32,32


    ' Cartridge ROM expansion above the JLP RAM and FujiNet mailbox.


    ' ---- Page 6 of the $7000 window: the server-composed screen viewer -----
    ' (stats, party, bag, talents). Entered only through screen_view, which
    ' writes $7A56 and sets page_now so network calls switch page 1 in.
    ' Page-6 code may call unpaged procedures only, and runs with in_world 0.
    ASM ORG $7000:6

p6_screen_view: PROCEDURE
    CLS
    #scr_home = #scr_id : #scr_page = 0 : #scr_sel = 0 : #art_loaded = 0 : #scr_cols = 0 : #scr_act = 0
    IF #scr_id >= 15 AND #scr_id <= 18 THEN #scr_sel = 31  ' the map starts on the hero's room
    FOR mob = 0 TO 7 : SPRITE mob,0 : NEXT mob
screen_fetch:
    request_kind = LOAD_SCREEN : GOSUB api_post
    IF #scr_act THEN #scr_page = 0 : #scr_act = 0  ' a grid's ENTER acts once
    #scr_pick = 0
    IF fn_ok AND reply_len >= 5 THEN
        ' Target "*": a pick list (the chapter screen). ENTER sends page 1 and
        ' leaves; with a single choice there is nothing to pick.
        IF (PEEK(FN_RX + 3) AND 255) = 42 THEN
            #scr_pick = 1
            IF (PEEK(FN_RX + 2) AND 255) <= 49 THEN GOSUB api_close : GOTO screen_done
        END IF
    END IF
    ' Icon art the screen needs is loaded before it is drawn, so its icons
    ' never show stale cards; then the screen is fetched again.
    IF fn_ok AND reply_len >= 5 AND (PEEK(FN_RX) AND 255) = 87 THEN
        #scr_art = PEEK(FN_RX + 4) AND 255
        IF #scr_art <> 45 AND #scr_art < 65 THEN #scr_art = #scr_art + (#scr_sel / 8) * 256
        IF #scr_art <> 45 AND #scr_art <> #art_loaded THEN GOSUB api_close : GOSUB p6_screen_art : GOTO screen_fetch
    END IF
    ' The new page is written over the old one, blanking whatever it leaves
    ' out, so moving the selection doesn't flash the screen black.
    #scr_pages = 1 : #scr_items = 0 : #scr_target = 0 : #scr_art = 45 : #scr_cols = 0 : #scr_down = 0
    IF fn_ok AND reply_len >= 5 AND (PEEK(FN_RX) AND 255) = 87 THEN
        #scr_pages = (PEEK(FN_RX + 1) AND 255) - 48
        IF #scr_pages > 48 THEN #scr_cols = #scr_pages - 48 : #scr_pages = 1 : #scr_down = 1  ' "a" on: a top-down grid
        IF #scr_pages > 16 THEN #scr_cols = #scr_pages - 16 : #scr_pages = 1  ' "A" on: a grid
        #scr_items = (PEEK(FN_RX + 2) AND 255) - 48
        #scr_target = (PEEK(FN_RX + 3) AND 255) - 48
        #scr_art = PEEK(FN_RX + 4) AND 255
        text_pos = 0 : text_color = 7 : #scr_ink = 7 : #pk = 5 : #scr_row = 0
        ' "@" and a cell: the realm moved the selection (the map's own room).
        IF (PEEK(FN_RX + 5) AND 255) = 64 THEN #scr_sel = (PEEK(FN_RX + 6) AND 255) - 48 : #pk = 7
        WHILE #pk < reply_len AND text_pos < 240
            key_char = PEEK(FN_RX + #pk) AND 255
            IF key_char = 124 THEN
                #scr_row = #scr_row + 20 : #qi = #scr_row : GOSUB p6_blank_to  ' a full row doesn't skip one
            ELSEIF key_char = 126 THEN
                #pk = #pk + 1 : #qi = (PEEK(FN_RX + #pk) AND 255) - 48
                IF #qi > 9 THEN #qi = #qi - 7
                text_color = #qi AND 7 : #scr_ink = text_color + (#qi AND 8) * $0200
            ELSEIF key_char = 123 THEN
                #pk = #pk + 1 : #qi = #scr_row + (PEEK(FN_RX + #pk) AND 255) - 48 : GOSUB p6_blank_to
            ELSEIF key_char = 94 THEN
                #pk = #pk + 1 : #qi = (PEEK(FN_RX + #pk) AND 255) - 48 : GOSUB p6_card
                PRINT AT text_pos,#card : text_pos = text_pos + 1
            ELSEIF key_char = 96 THEN
                ' "`", a count and one card or letter: that many of it.
                #pk = #pk + 1 : rep_n = (PEEK(FN_RX + #pk) AND 255) - 48 : #pk = #pk + 1
                key_char = PEEK(FN_RX + #pk) AND 255
                IF key_char = 94 THEN
                    #pk = #pk + 1 : #qi = (PEEK(FN_RX + #pk) AND 255) - 48 : GOSUB p6_card
                ELSE
                    #card = (key_char - 32) * 8 + text_color
                END IF
                FOR rep_i = 1 TO rep_n
                    IF text_pos < 240 THEN PRINT AT text_pos,#card : text_pos = text_pos + 1
                NEXT rep_i
            ELSE
                IF key_char >= 97 AND key_char <= 122 THEN key_char = key_char - 32
                GOSUB print_char : text_pos = text_pos + 1
            END IF
            #pk = #pk + 1
        WEND
        #qi = 240 : GOSUB p6_blank_to
    ELSE
        CLS
        ASM CALL say_text
        ASM DECLE $200 + 40, 7
        ASM STRING "SCREEN UNAVAILABLE"
        ASM DECLE 0
    END IF
    GOSUB api_close
    IF #scr_pages < 1 OR #scr_pages > 9 THEN #scr_pages = 1
    IF #scr_target < 0 OR #scr_target > 22 THEN #scr_target = 0
screen_wait:
    GOSUB modal_input
    IF #scr_pick THEN GOTO pick_wait
    IF reload_area THEN GOTO screen_done
    IF CONT.KEY = KEY_CLEAR THEN
        FOR #qi = 1 TO 30 : IF CONT.KEY = KEY_CLEAR THEN WAIT
        NEXT #qi  ' let go of the key (at most half a second)
        IF #scr_id = #scr_home THEN GOTO screen_done
        IF #scr_id >= 11 THEN #art_loaded = 0  ' the bag may have changed
        #scr_id = #scr_home : #scr_page = #scr_back_page : #scr_sel = #scr_back_sel : GOTO screen_fetch
    END IF
    IF input_code = IN_CLOSE_MENU THEN GOTO screen_done
    IF #scr_cols THEN
        ' A grid: the disc moves the selection (Up adds a row, as the realm
        ' numbers boxes from the bottom, unless it is a top-down grid). ENTER
        ' opens the target screen, or without one fetches page 1 once.
        IF input_code = IN_BUTTON THEN
            IF #scr_target THEN GOTO screen_enter
            #scr_page = 1 : #scr_act = 1 : GOTO screen_fetch
        END IF
        IF #scr_down THEN
            IF input_code = IN_UP THEN
                input_code = IN_DOWN
            ELSEIF input_code = IN_DOWN THEN
                input_code = IN_UP
            END IF
        END IF
        IF input_code = IN_LEFT AND #scr_sel % #scr_cols > 0 THEN #scr_sel = #scr_sel - 1 : GOTO screen_fetch
        IF input_code = IN_RIGHT AND #scr_sel % #scr_cols < #scr_cols - 1 AND #scr_sel + 1 < #scr_items THEN #scr_sel = #scr_sel + 1 : GOTO screen_fetch
        IF input_code = IN_UP AND #scr_sel + #scr_cols < #scr_items THEN #scr_sel = #scr_sel + #scr_cols : GOTO screen_fetch
        IF input_code = IN_DOWN AND #scr_sel >= #scr_cols THEN #scr_sel = #scr_sel - #scr_cols : GOTO screen_fetch
        GOTO screen_wait
    END IF
    IF input_code = IN_BUTTON THEN
        IF #scr_target = 0 THEN
            IF #scr_id = #scr_home THEN GOTO screen_done
            #scr_id = #scr_home : #scr_page = #scr_back_page : #scr_sel = #scr_back_sel : GOTO screen_fetch
        END IF
screen_enter:
        IF #scr_id = #scr_home THEN #scr_back_page = #scr_page : #scr_back_sel = #scr_sel : #scr_page = #scr_sel
        #scr_id = #scr_target : #scr_sel = 0
        IF #scr_id >= 15 AND #scr_id <= 18 THEN #scr_sel = 31 : #scr_page = 0  ' the next map page, on the hero's room
        GOTO screen_fetch
    END IF
    IF #scr_id = #scr_home THEN
        IF input_code = IN_RIGHT THEN #scr_page = (#scr_page + 1) % #scr_pages : #scr_sel = 0 : GOTO screen_fetch
        IF input_code = IN_LEFT THEN #scr_page = (#scr_page + #scr_pages - 1) % #scr_pages : #scr_sel = 0 : GOTO screen_fetch
    END IF
    IF input_code = IN_DOWN AND #scr_sel + 1 < #scr_items THEN #scr_sel = #scr_sel + 1 : GOTO screen_fetch
    IF input_code = IN_UP AND #scr_sel > 0 THEN #scr_sel = #scr_sel - 1 : GOTO screen_fetch
    GOTO screen_wait
pick_wait:
    ' A pick list (the chapter screen, before the world): ENTER plays the
    ' highlighted choice, CLEAR keeps the default.
    IF CONT.KEY = KEY_CLEAR THEN GOTO screen_done
    IF input_code = IN_BUTTON THEN
        #scr_page = 1 : request_kind = LOAD_SCREEN : GOSUB api_post : GOSUB api_close
        GOTO screen_done
    END IF
    IF input_code = IN_DOWN AND #scr_sel + 1 < #scr_items THEN #scr_sel = #scr_sel + 1 : GOTO screen_fetch
    IF input_code = IN_UP AND #scr_sel > 0 THEN #scr_sel = #scr_sel - 1 : GOTO screen_fetch
    GOTO screen_wait
screen_done:
    ' The icons borrowed GRAM 26-57; the menus need their art back (the map
    ' redraws its own cards).
    IF #art_loaded THEN GOSUB restore_menu_art
    RETURN
END

p6_screen_art: PROCEDURE
    ' New icon art: 128 bytes (16 cards) per page into GRAM 26-57. Gear art
    ' (versions A-Z) is screen 1 pages 0-1; talent art (lower case) pages 2-3;
    ' bag art ("0"-"@", for the bag page holding the selection) pages 4-5.
    #art_id = #scr_id : #art_page = #scr_page : #scr_id = 1
    #art_base = 0 : IF #scr_art >= 97 THEN #art_base = 2
    IF #scr_art < 65 OR #scr_art > 255 THEN #art_base = 4
    IF #scr_art >= 91 AND #scr_art <= 96 THEN #art_base = 6  ' map art ("[")
    FOR #art_pick = 0 TO 1
        #scr_page = #art_base + #art_pick
        request_kind = LOAD_SCREEN : GOSUB api_post
        IF fn_ok AND reply_len = 128 THEN
            FOR #pk = 0 TO 63
                #icon_buf(#pk) = (PEEK(FN_RX + #pk * 2) AND 255) + (PEEK(FN_RX + #pk * 2 + 1) AND 255) * 256
            NEXT #pk
            GOSUB api_close
            DEFINE 26 + #art_pick * 16,16,VARPTR #icon_buf(0)
            WAIT
        ELSE
            GOSUB api_close
        END IF
    NEXT #art_pick
    #scr_id = #art_id : #scr_page = #art_page : #art_loaded = #scr_art
    RETURN
END

' A screen card "^" and a character (in #qi, minus 48) as a BACKTAB word.
p6_card: PROCEDURE
    IF #qi >= 17 THEN
        #card = $0800 + (#qi + 9) * 8 + #scr_ink  ' "A" (17) is GRAM card 26
    ELSEIF #qi < 3 THEN
        #card = CLASS_CARD + #qi * 16 + text_color
    ELSE
        #card = rarity_cards(#qi - 3)
    END IF
    RETURN
END

p6_blank_to: PROCEDURE
    IF #qi > 240 THEN #qi = 240
    WHILE text_pos < #qi : POKE $200 + text_pos,0 : text_pos = text_pos + 1 : WEND
    text_pos = #qi
    RETURN
END

    ' ---- Page 2 of the $7000 window: intro story and sale dialog ------------
    ' story_exit and npc_screen restore page 1 before returning to play.
    INCLUDE "npc_voice_clips.bas"

    ' ---- Page 15 of the $7000 window: the VOICES list (keypad 3) ------------
    ' Entered only through voice_test ($C040), which sets page_now = 15, so
    ' api_post and read_map_keys come back here. Calls unpaged code only.
    ASM ORG $7000:15
p15_voice_test: PROCEDURE
    vt_pick = 0
    CLS
    PRINT AT 1 COLOR 6,"VOICES"
    ASM CALL say_text
    ASM DECLE $200 + 220, 2
    ASM STRING "BUTTON:PLAY CLR:BACK"
    ASM DECLE 0
p15_vt_draw:
    ' Nine voices a page on rows 1-9, the picked one yellow; row 10 shows
    ' the picked voice's line.
    vt_top = vt_pick / 9 * 9
    PRINT AT 15 COLOR 7,<>vt_top / 9 + 1,"/",<>(NPC_VOICES + 8) / 9,"  "
    FOR vt_i = 0 TO 8
        #pk = 20 + vt_i * 20
        FOR #pr = 0 TO 19 : POKE $200 + #pk + #pr,0 : NEXT #pr
        vt_n = vt_top + vt_i
        IF vt_n < NPC_VOICES THEN
            vt_c = 7 : IF vt_n = vt_pick THEN vt_c = 6 : POKE $200 + #pk,(62 - 32) * 8 + 6
            vt_d = vt_n + 1
            IF vt_d >= 10 THEN POKE $200 + #pk + 1,(48 + vt_d / 10 - 32) * 8 + vt_c
            POKE $200 + #pk + 2,(48 + vt_d % 10 - 32) * 8 + vt_c
            FOR #pr = 0 TO 15
                POKE $200 + #pk + 4 + #pr,(vt_name(vt_n * 16 + #pr) - 32) * 8 + vt_c
            NEXT #pr
        END IF
    NEXT vt_i
    FOR #pr = 0 TO 19 : POKE $200 + 200 + #pr,(vt_words(vt_pick * 20 + #pr) - 32) * 8 + 7 : NEXT #pr
p15_vt_wait:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU OR CONT.KEY = KEY_CLEAR THEN RETURN
    IF input_code = IN_BUTTON THEN GOSUB p15_vt_play : GOTO p15_vt_wait
    IF input_code = IN_UP AND vt_pick > 0 THEN vt_pick = vt_pick - 1 : GOTO p15_vt_draw
    IF input_code = IN_DOWN AND vt_pick < NPC_VOICES - 1 THEN vt_pick = vt_pick + 1 : GOTO p15_vt_draw
    IF input_code = IN_LEFT AND vt_pick >= 9 THEN vt_pick = vt_pick - 9 : GOTO p15_vt_draw
    IF input_code = IN_RIGHT AND vt_top + 9 < NPC_VOICES THEN
        vt_pick = vt_pick + 9 : IF vt_pick >= NPC_VOICES THEN vt_pick = NPC_VOICES - 1
        GOTO p15_vt_draw
    END IF
    GOTO p15_vt_wait
END

' Plays the picked voice to the end (voice_feed switches its clip's page in
' and page 15 back).
p15_vt_play: PROCEDURE
    IF voice_state <> 1 THEN PRINT AT 200 COLOR 2,"NO INTELLIVOICE     " : RETURN
    POKE $0081,$0400
    #v_ptr = vt_addr(vt_pick) : #v_len = vt_len(vt_pick) : v_page = vt_page(vt_pick)
    v_need = 1 : #voice_at = 1 : v_last = FRAME
    WHILE #voice_at
        WAIT : v_back = 15 : GOSUB voice_feed
    WEND
    RETURN
END

    INCLUDE "npc_voice_test.bas"
    ASM ORG $7000:2

' ---- Intro story -------------------------------------------------------------
' Six pages between vines while the moth, messenger between the realms,
' flutters across the top. The button turns the page; CLEAR skips to the servers.
story:
    #story_page = 0
story_draw:
    CLS
    #story_ptr = #story_page * 100
    FOR fn_i = 0 TO 9
        IF fn_i = 0 THEN #story_pos = 0 : text_color = 6 ELSE #story_pos = (fn_i + 1) * 20 : text_color = 7
        FOR #story_c = 0 TO 9
            #story_w = story_text(#story_ptr)
            PRINT AT #story_pos,(#story_w / 256) * 8 + text_color
            PRINT AT #story_pos + 1,(#story_w AND 255) * 8 + text_color
            #story_pos = #story_pos + 2 : #story_ptr = #story_ptr + 1
        NEXT #story_c
    NEXT fn_i
    text_pos = 20 : GOSUB draw_vine
    text_pos = 220 : GOSUB draw_vine
story_wait:
    ' Disc left reads the previous page again; any other direction or the top
    ' button turns to the next. The story plays once and can't be skipped.
    GOSUB read_input
    GOSUB moth_frame
    GOSUB read_pad
    IF input_code = 0 THEN GOTO story_wait
    IF input_code = IN_LEFT THEN
        IF #story_page = 0 THEN GOTO story_wait
        #story_page = #story_page - 1 : GOTO story_draw
    END IF
    #story_page = #story_page + 1
    IF #story_page < STORY_PAGES THEN GOTO story_draw
story_done:
    SPRITE 0,0 : SPRITE 1,0 : SPRITE 2,0
    GOTO story_exit


story_text:
    DATA PACKED "    LELIA ONLINE    "
    DATA PACKED "ALONGSIDE OUR WORLD "
    DATA PACKED "LIES PARALLELIA,    "
    DATA PACKED "A REALM OF LEGEND   "
    DATA PACKED "KNOWN AS LELIA.     "
    DATA PACKED "                    "
    DATA PACKED "AS THE AGE OF REASON"
    DATA PACKED "GREW, DOUBT DROVE   "
    DATA PACKED "THE LOREFOLK AWAY.  "
    DATA PACKED "                    "
    DATA PACKED "    THE LOREFOLK    "
    DATA PACKED "DRAGONS, FAIRIES AND"
    DATA PACKED "CREATURES FROM THE  "
    DATA PACKED "TALES OF EVERY LAND "
    DATA PACKED "FLED THERE.         "
    DATA PACKED "                    "
    DATA PACKED "THESE BEINGS LIVE ON"
    DATA PACKED "IN A VAST WORLD     "
    DATA PACKED "STILL MAGICAL.      "
    DATA PACKED "                    "
    DATA PACKED "      THE MOTH      "
    DATA PACKED "FEW ON EARTH KNOW   "
    DATA PACKED "THIS REALM EXISTS.  "
    DATA PACKED "                    "
    DATA PACKED "ONLY THE MOTH STILL "
    DATA PACKED "CARRIES MESSAGES    "
    DATA PACKED "BETWEEN THE REALM OF"
    DATA PACKED "EARTH AND           "
    DATA PACKED "LELIA.              "
    DATA PACKED "                    "
    DATA PACKED " THE CRIMSON FOREST "
    DATA PACKED "THE DARK WIZARD     "
    DATA PACKED "CROWVEL PLAGUES YOUR"
    DATA PACKED "KINGDOM OF THE      "
    DATA PACKED "CRIMSON FOREST.     "
    DATA PACKED "FINKEEP CASTLE IS   "
    DATA PACKED "THE LAST STAND.     "
    DATA PACKED "RISE, HERO, TO HELP "
    DATA PACKED "RESTORE PEACE!      "
    DATA PACKED "                    "
    DATA PACKED "YOUR HERO'S JOURNEY "
    DATA PACKED "BEGINS IN THE       "
    DATA PACKED "TRAINING GROUNDS,   "
    DATA PACKED "SAFE INSIDE THE     "
    DATA PACKED "WALLS OF FINKEEP    "
    DATA PACKED "CASTLE, WHERE YOU   "
    DATA PACKED "CAN PREPARE YOURSELF"
    DATA PACKED "FOR WHAT AWAITS     "
    DATA PACKED "OUTSIDE THE CAPITAL "
    DATA PACKED "CITY.               "

' The sale line is itself the confirmation. A Q stack has an exact decimal
' limit, a classic C menu has two keyed offers, and a single item arrives
' already quoted as O. Other NPC menus keep their ordinary controls.
CONST SALE_STACK = 1
CONST SALE_CLASSIC = 2
CONST SALE_SINGLE = 3
sale_dialog: PROCEDURE
    #sale_action = 0
    ' Remember which choice opened a SELL list, to come back to it after a
    ' sale with the counts updated (coin_jingle).
    IF #dialog_kind = 67 AND #dialog_text(0) = 83 AND #dialog_text(1) = 69 AND #dialog_text(2) = 76 AND #dialog_text(3) = 76 THEN
        FOR cell = 0 TO 11 : sale_back(cell) = #quest_choice(cell) : NEXT cell
    END IF
    IF #dialog_kind = 81 THEN
        #sale_mode = SALE_STACK
    ELSEIF #dialog_kind = 67 THEN
        FOR cell = 0 TO 9
            IF #dialog_text(20 + cell) <> sale_one_label(cell) THEN RETURN
        NEXT cell
        FOR cell = 0 TO 4
            IF #dialog_text(40 + cell) <> sale_one_label(cell) THEN RETURN
        NEXT cell
        #sale_mode = SALE_CLASSIC
    ELSEIF #dialog_kind = 79 THEN
        FOR cell = 0 TO 4
            IF #dialog_text(80 + cell) <> sale_one_label(cell) THEN RETURN
        NEXT cell
        FOR cell = 0 TO 4
            IF #dialog_text(20 + cell) <> sale_one_label(cell) THEN RETURN
        NEXT cell
        IF #sale_pending THEN
            ' ENTER chose the amount. Check that the server quoted the count
            ' and payout the player actually saw before sending acceptance.
            GOSUB sale_check_quote
            RETURN
        END IF
        IF #dialog_text(25) <> 49 OR #dialog_text(26) <> 32 THEN RETURN
        #sale_mode = SALE_SINGLE
    ELSE
        RETURN
    END IF
    #sale_action = IN_CLOSE_MENU
    #menu_release = 1 : idle_frames = 0
    #sale_name_len = 0 : #sale_word = 0
    FOR cell = 0 TO 19
        text_pos = cell : text_color = 7
        key_char = #dialog_text(cell) : GOSUB print_char
        IF key_char <> 32 THEN
            IF cell > #sale_name_len THEN #sale_word = cell
            #sale_name_len = cell + 1
        END IF
    NEXT cell
    IF #sale_name_len = 0 THEN RETURN
    FOR cell = 0 TO 18 : #sale_limit(cell) = 48 : NEXT cell
    IF #sale_mode = SALE_STACK THEN
        FOR cell = 0 TO 18
            key_char = #dialog_text(40 + cell)
            IF key_char < 48 OR key_char > 57 THEN RETURN
            #sale_limit(cell) = key_char
        NEXT cell
        GOSUB sale_read_price
        IF #sale_unit = 0 THEN GOTO sale_unavailable
    ELSEIF #sale_mode = SALE_CLASSIC THEN
        ' Old realms: the second label is SELL <count>  <payout>.
        #sale_end = 45
        WHILE #sale_end < 60 AND #dialog_text(#sale_end) >= 48 AND #dialog_text(#sale_end) <= 57
            #sale_end = #sale_end + 1
        WEND
        IF #sale_end = 45 OR #sale_end >= 60 THEN RETURN
        FOR cell = 45 TO #sale_end - 1
            #sale_limit(19 + cell - #sale_end) = #dialog_text(cell)
        NEXT cell
    ELSE
        #sale_limit(18) = 49
    END IF
    PRINT AT 40 COLOR 7,"AVAILABLE"
    text_pos = 50
    FOR cell = 0 TO 18
        key_char = #sale_limit(cell)
        IF key_char <> 48 OR text_pos <> 50 THEN
            IF text_pos = 50 AND cell < 9 THEN text_pos = 60
            GOSUB print_char : text_pos = text_pos + 1
        END IF
    NEXT cell
    IF text_pos = 50 THEN RETURN
    IF #sale_mode <> SALE_SINGLE THEN
        PRINT AT 160 COLOR 2,"LEFT/RIGHT: AMOUNT"
        PRINT AT 180 COLOR 2,"SELL: FIRE"
        PRINT AT 200 COLOR 2,"SELL ALL: ENTER"
    END IF
sale_one:
    FOR cell = 0 TO 17 : #sale_digits(cell) = 48 : NEXT cell
    #sale_digits(18) = 49
    GOTO sale_draw
sale_all:
    FOR cell = 0 TO 18 : #sale_digits(cell) = #sale_limit(cell) : NEXT cell
sale_draw:
    #sale_max = 1 : #sale_first = 18
    FOR cell = 0 TO 18
        IF #sale_digits(cell) <> #sale_limit(cell) THEN #sale_max = 0
        IF #sale_digits(cell) <> 48 AND cell < #sale_first THEN #sale_first = cell
    NEXT cell
    GOSUB sale_line
    #sale_quote_len = 0
    GOSUB sale_payout
    ' A side button sells the amount shown; ENTER sets it to all first, then
    ' sells as if chosen (sale_go).
    IF sale_go THEN sale_go = 0 : GOTO sale_sell
sale_wait:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU OR CONT.KEY = KEY_CLEAR THEN RETURN
    IF input_code = IN_BUTTON AND #sale_mode <> SALE_SINGLE AND #enter_down THEN sale_go = 1 : GOTO sale_all
    IF input_code = IN_BUTTON THEN
sale_sell:
        IF #sale_quote_len = 0 THEN GOTO sale_wait
        IF #sale_mode = SALE_SINGLE THEN #sale_action = ACCEPT_QUEST : RETURN
        IF #sale_mode = SALE_CLASSIC THEN
            FOR cell = 0 TO 11
                #quest_choice(cell) = #dialog_text(80 + #sale_max * 12 + cell)
            NEXT cell
        ELSE
            #npc_query = 3
        END IF
        #sale_action = TALK_NPC
        RETURN
    END IF
    IF input_code <> IN_LEFT AND input_code <> IN_RIGHT THEN GOTO sale_wait
    IF #sale_mode = SALE_SINGLE THEN GOTO sale_wait
    IF #sale_mode = SALE_CLASSIC THEN
        IF #sale_max THEN GOTO sale_one
        GOTO sale_all
    END IF
    cell = 18
    IF input_code = IN_LEFT THEN
        IF #sale_first = 18 AND #sale_digits(18) = 49 THEN GOTO sale_all
        WHILE #sale_digits(cell) = 48
            #sale_digits(cell) = 57 : cell = cell - 1
        WEND
        #sale_digits(cell) = #sale_digits(cell) - 1
    ELSE
        IF #sale_max THEN GOTO sale_one
        WHILE #sale_digits(cell) = 57
            #sale_digits(cell) = 48 : cell = cell - 1
        WEND
        #sale_digits(cell) = #sale_digits(cell) + 1
    END IF
    GOTO sale_draw
sale_unavailable:
    #sale_action = 0 : #dialog_kind = 0
    RETURN
END
sale_one_label:
    DATA 83,69,76,76,32,79,78,69,32,32   ' SELL ONE

' The full name stays in the heading. Fit the action on one 20-card line.
sale_line: PROCEDURE
    PRINT AT 80,"    "
    PRINT AT 100 COLOR 6,"SELL                "
    text_pos = 105 : text_color = 6
    IF #sale_max AND #sale_mode <> SALE_SINGLE THEN
        PRINT AT 105 COLOR 6,"ALL"
        text_pos = 108
    ELSE
        IF #sale_first < 4 THEN
            ' A 16-19 digit amount needs the whole row.
            PRINT AT 80 COLOR 7,"SELL"
            PRINT AT 100,"     "
            text_pos = 100
        END IF
        FOR cell = #sale_first TO 18
            key_char = #sale_digits(cell) : GOSUB print_char : text_pos = text_pos + 1
        NEXT cell
    END IF
    text_pos = text_pos + 1
    IF text_pos >= 120 THEN RETURN
    ' If necessary shorten the first word, e.g. SELL ALL H. POTIONS.
    #sale_plural = 0 : #sale_from = 0
    IF #sale_first <> 18 OR #sale_digits(18) <> 49 THEN
        ' Trout, perch, pike, char and sturgeon have unchanged plurals.
        key_char = #dialog_text(#sale_name_len - 1)
        IF key_char = 71 OR key_char = 87 THEN #sale_plural = 1  ' fang, claw, minnow
        IF #sale_name_len >= 2 THEN
            IF key_char = 84 AND #dialog_text(#sale_name_len - 2) = 76 THEN #sale_plural = 1  ' pelt
            IF key_char = 82 AND #dialog_text(#sale_name_len - 2) = 69 THEN #sale_plural = 1  ' darter
        END IF
        IF #sale_name_len >= 3 THEN
            IF key_char = 78 AND #dialog_text(#sale_name_len - 3) = 73 THEN #sale_plural = 1  ' potion
        END IF
    END IF
    IF text_pos + #sale_name_len + #sale_plural > 120 AND #sale_word THEN
        #sale_from = #sale_word
        IF text_pos + 3 + #sale_name_len + #sale_plural - #sale_word <= 120 THEN
            key_char = #dialog_text(0) : GOSUB print_char
            PRINT AT text_pos + 1 COLOR 6,"."
            text_pos = text_pos + 3
        END IF
    END IF
    FOR cell = #sale_from TO #sale_name_len - 1
        key_char = #dialog_text(cell)
        IF text_pos = 119 AND cell + 1 < #sale_name_len THEN key_char = 46
        GOSUB print_char : text_pos = text_pos + 1
        IF text_pos >= 120 THEN RETURN
    NEXT cell
    IF #sale_plural THEN PRINT AT text_pos COLOR 6,"S"
    RETURN
END

' Read the realm's EACH price in copper. A 16-bit product can handle
' a decimal digit times a unit price up to 6553c, including the carry.
sale_read_price: PROCEDURE
    #sale_unit = 0 : #sale_part = 0
    FOR cell = 25 TO 39
        key_char = #dialog_text(cell)
        IF key_char >= 48 AND key_char <= 57 THEN
            IF #sale_part > 655 THEN #sale_unit = 0 : RETURN
            #sale_part = #sale_part * 10 + key_char - 48
        ELSEIF key_char = 83 THEN
            IF #sale_part > 65 THEN #sale_unit = 0 : RETURN
            #sale_unit = #sale_part * 100 : #sale_part = 0
        ELSEIF key_char = 67 THEN
            #sale_unit = #sale_unit + #sale_part : #sale_part = 0
        ELSEIF key_char <> 32 THEN
            #sale_unit = 0 : RETURN
        END IF
    NEXT cell
    IF #sale_unit > 6553 THEN #sale_unit = 0
    RETURN
END

sale_payout: PROCEDURE
    PRINT AT 140 COLOR 7,"PAYOUT              "
    text_color = 7 : text_pos = 147
    IF #sale_mode <> SALE_STACK THEN
        ' Single items and classic one/all replies already include the price.
        #sale_at = 40
        IF #sale_mode = SALE_CLASSIC THEN
            #sale_at = 30
            IF #sale_max THEN #sale_at = #sale_end + 2
        END IF
        WHILE #sale_at < 60 AND text_pos < 160
            key_char = #dialog_text(#sale_at)
            IF key_char = 63 OR key_char = 32 THEN RETURN
            GOSUB sale_pay_char : #sale_at = #sale_at + 1
        WEND
        RETURN
    END IF
    ' Multiply decimal digits so count and payout cannot wrap at 65535.
    #sale_carry = 0
    FOR cell = 23 TO 1 STEP -1
        IF cell >= 5 THEN #sale_carry = #sale_carry + (#sale_digits(cell - 5) - 48) * #sale_unit
        #sale_coin(cell) = #sale_carry % 10
        #sale_carry = #sale_carry / 10
    NEXT cell
    ' 100 copper per silver and 100 silver per gold. Skip empty denominations.
    #sale_start = 1
    WHILE #sale_start < 23 AND #sale_coin(#sale_start) = 0
        #sale_start = #sale_start + 1
    WEND
    IF #sale_start < 14 THEN
        PRINT AT 140,"       "
        text_pos = 140
    END IF
    IF #sale_start < 7 THEN PRINT AT 140 COLOR 2,"TOO MUCH COIN" : RETURN
    #sale_at = 1 : #sale_last = 19 : #sale_suffix = 71 : GOSUB sale_coin_part
    #sale_last = 21 : #sale_suffix = 83 : GOSUB sale_coin_part
    #sale_last = 23 : #sale_suffix = 67 : GOSUB sale_coin_part
    RETURN
END

sale_coin_part: PROCEDURE
    WHILE #sale_at <= #sale_last AND #sale_coin(#sale_at) = 0
        #sale_at = #sale_at + 1
    WEND
    IF #sale_at > #sale_last THEN RETURN
    WHILE #sale_at <= #sale_last
        key_char = 48 + #sale_coin(#sale_at) : GOSUB sale_pay_char
        #sale_at = #sale_at + 1
    WEND
    key_char = #sale_suffix : GOSUB sale_pay_char
    RETURN
END

sale_pay_char: PROCEDURE
    #sale_quote(#sale_quote_len) = key_char : #sale_quote_len = #sale_quote_len + 1
    GOSUB print_char : text_pos = text_pos + 1
    RETURN
END

sale_check_quote: PROCEDURE
    FOR cell = #sale_first TO 18
        IF #dialog_text(25 + cell - #sale_first) <> #sale_digits(cell) THEN GOTO sale_mismatch
    NEXT cell
    IF #dialog_text(44 - #sale_first) <> 32 THEN GOTO sale_mismatch
    #sale_at = 40
    FOR cell = 0 TO #sale_quote_len - 1
        IF #dialog_text(#sale_at) = 32 THEN #sale_at = #sale_at + 1
        IF #dialog_text(#sale_at) <> #sale_quote(cell) THEN GOTO sale_mismatch
        #sale_at = #sale_at + 1
    NEXT cell
    IF #dialog_text(#sale_at) <> 63 THEN GOTO sale_mismatch
    #sale_action = ACCEPT_QUEST
    RETURN
sale_mismatch:
    #dialog_kind = 0
    RETURN
END

    ' ---- Page 3: finding a realm and character selection -------------------
    ' The slot screen switches page 1 back before resuming.
    ASM ORG $7000:3

' ---- 1. Title: LELIA ONLINE in vine-style yellow letters, moths drifting by --
' Each letter is 2 cards wide (I: 1) and 3 tall; their 32 distinct cards
' sit in GRAM 26-38 and 43-61 (free until the menus and the world redefine
' them). big_cells lists cell * 32 + tile. Any input goes on.
title:
    CLS
    DEFINE 26,13,big_bitmaps : WAIT
    DEFINE 43,16,big_bitmaps2 : WAIT
    DEFINE 59,3,big_bitmaps3 : WAIT
    text_pos = 20 : GOSUB draw_vine
    text_pos = 200 : GOSUB draw_vine
    ' The moths start off screen and fly in one by one while the title forms.
    FOR #moth_i = 0 TO 6 : #tmx(#moth_i) = 2040 - (#moth_i AND 1) * 690 : #tmy(#moth_i) = tm_y(#moth_i) : NEXT #moth_i
    #moth_t = 0
    ' The music starts as the letters form and plays from then on.
    ON FRAME GOSUB music_isr
    ' The letters grow out of the dark a card at a time, in scattered order...
    FOR #ly = 0 TO 56
        #lq = big_order(#ly) : #lc = 6 : GOSUB big_card
        GOSUB title_moths : WAIT
    NEXT #ly
    ' ...then a white glint sweeps across them and the border flashes.
    FOR #lx = 0 TO 22
        FOR #lq = 0 TO 56
            #ly = (big_cells(#lq) / 32) % 20
            IF #ly = #lx OR #ly + 1 = #lx THEN #lc = 7 : GOSUB big_card
            IF #ly + 2 = #lx THEN #lc = 6 : GOSUB big_card
        NEXT #lq
        GOSUB title_moths : WAIT : GOSUB title_moths : WAIT
    NEXT #lx
    BORDER 7 : FOR #lx = 1 TO 3 : GOSUB title_moths : WAIT : NEXT #lx
    BORDER 6 : FOR #lx = 1 TO 4 : GOSUB title_moths : WAIT : NEXT #lx
    BORDER 0
title_link:
    IF (PEEK(FN_MAGIC0) AND 255) = 70 AND (PEEK(FN_MAGIC1) AND 255) = 78 THEN
        IF (PEEK(FN_LINK) AND 255) = 1 THEN GOTO title_ready
    END IF
    ASM CALL say_text
    ASM DECLE $200 + 222, 2
    ASM STRING "FUJINET OFFLINE"
    ASM DECLE 0
    FOR #pk = 1 TO 60 : GOSUB title_moths : WAIT : NEXT #pk
    GOTO title_link
title_ready:
    PRINT AT 220,"                    "
title_wait:
    GOSUB read_input
    GOSUB title_moths
    GOSUB read_pad
    IF input_code = 0 AND #pad_key = KEY_NONE THEN GOTO title_wait
    FOR #moth_i = 0 TO 6 : SPRITE #moth_i,0 : NEXT #moth_i
    GOTO find_server

' Seven moths at different speeds, directions, drift and colors (never the
' letters' yellow or the vine's greens). #tmx is in 1/8 pixels over a
' 256-pixel loop, of which 168-255 is off screen. Each time a moth leaves,
' it waits off screen a varying while and comes back at a new height.
title_moths: PROCEDURE
    #moth_t = #moth_t + 1
    FOR #moth_i = 0 TO 6
        ' Each moth waits its turn (tm_delay frames) before it first flies in.
        IF #moth_t < tm_delay(#moth_i) THEN SPRITE #moth_i,0 : GOTO moth_next
        #pk = tm_speed(#moth_i) : #moth_x = #tmx(#moth_i)
        IF #moth_i AND 1 THEN
            ' Flying left: past the left edge it starts over off the right.
            IF #moth_x < #pk THEN
                GOSUB moth_reentry
            ELSE
                #moth_x = #moth_x - #pk
            END IF
        ELSE
            ' Flying right: leaving the right edge it waits, then wraps to the left.
            #moth_x = #moth_x + #pk
            IF #moth_x >= 2048 THEN #moth_x = #moth_x - 2048
            IF #moth_x >= 1344 AND #moth_x < 1344 + #pk THEN
                GOSUB moth_reentry
            END IF
        END IF
        #tmx(#moth_i) = #moth_x
        #pf = #moth_t / tm_rate(#moth_i) + #moth_i * 5
        SPRITE #moth_i,$0200 + #moth_x / 8,$0100 + #tmy(#moth_i) + moth_bob(#pf AND 15) * tm_amp(#moth_i),tm_card(#moth_i) + ((#pf / 2) AND 1) * 8
moth_next:
    NEXT #moth_i
    RETURN
END

' A new wait off screen (#moth_x, up to 64 px) and a new height for moth
' #moth_i, mixed from the frame count (RANDOM's library doesn't fit).
moth_reentry: PROCEDURE
    #pf = #moth_t * 73 + #moth_i * 151
    #moth_x = 1344 + (#pf AND 511) : #tmy(#moth_i) = 8 + (#pf / 8) % 86
    RETURN
END

' Per moth: frames before it first flies in (staggered over about four
' seconds, from either side), speed (1/8 px a frame; odd moths fly left),
' first height, drift, frames per drift step, card and color.
tm_delay:
    DATA 5, 45, 150, 90, 240, 195, 115
tm_speed:
    DATA 6, 4, 7, 5, 3, 5, 4
tm_y:
    DATA 10, 26, 40, 54, 68, 80, 92
tm_amp:
    DATA 2, 1, 3, 2, 1, 2, 3
tm_rate:
    DATA 4, 6, 3, 5, 7, 4, 5
tm_card:
    DATA $0800 + 39 * 8 + 7, $0800 + 39 * 8 + 1, $0800 + 39 * 8 + 4, $1800 + 39 * 8 + 4
    DATA $1800 + 39 * 8 + 1, $1800 + 39 * 8 + 7, $1800 + 39 * 8 + 2

' Draw title letter card #lq (index into big_cells) in color #lc.
big_card: PROCEDURE
    #pf = big_cells(#lq) AND 31
    IF #pf >= 13 THEN #pf = #pf + 4  ' tiles 13 and up are cards 43 and up
    PRINT AT big_cells(#lq) / 32,$0800 + (26 + #pf) * 8 + #lc
    RETURN
END

big_order:
    DATA 28, 43, 11, 40, 49, 0, 56, 21, 8, 54, 16, 38, 10, 45, 19
    DATA 29, 47, 22, 31, 24, 48, 44, 55, 39, 17, 36, 33, 1, 12, 30
    DATA 18, 50, 14, 7, 46, 53, 35, 42, 15, 51, 26, 27, 5, 2, 13
    DATA 32, 52, 37, 23, 6, 34, 4, 3, 41, 25, 9, 20

big_cells:
    DATA 2080, 2113, 2722, 3363, 3396, 2149, 2182, 2791, 2824, 3433
    DATA 3466, 2208, 2241, 2850, 3491, 3524, 2283, 2924, 3565, 2318
    DATA 2351, 2960, 2993, 3602, 3635, 3988, 4021, 4630, 4663, 5272
    DATA 5305, 4058, 4091, 4700, 4733, 5342, 5375, 4096, 4129, 4738
    DATA 5379, 5412, 4171, 4812, 5453, 4218, 4251, 4860, 4893, 5502
    DATA 5535, 4261, 4294, 4903, 4936, 5545, 5578
big_bitmaps:
    ' tile 0
    BITMAP "00011000"
    BITMAP "00100100"
    BITMAP "00101100"
    BITMAP "00011100"
    BITMAP "00001100"
    BITMAP "00001101"
    BITMAP "00001110"
    BITMAP "00001100"
    ' tile 1
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "11000000"
    BITMAP "00100000"
    BITMAP "00010000"
    BITMAP "00000000"
    ' tile 2
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00011100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00101100"
    BITMAP "01001100"
    ' tile 3
    BITMAP "01001100"
    BITMAP "00101100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001110"
    BITMAP "00001111"
    BITMAP "00011111"
    BITMAP "00000000"
    ' tile 4
    BITMAP "00000000"
    BITMAP "00000110"
    BITMAP "00001001"
    BITMAP "00001101"
    BITMAP "00001100"
    BITMAP "11111111"
    BITMAP "11111100"
    BITMAP "00000000"
    ' tile 5
    BITMAP "00000000"
    BITMAP "00111111"
    BITMAP "01011111"
    BITMAP "01001100"
    BITMAP "00101100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001100"
    ' tile 6
    BITMAP "00000010"
    BITMAP "11111010"
    BITMAP "11111000"
    BITMAP "00000100"
    BITMAP "00000010"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00110000"
    ' tile 7
    BITMAP "00001100"
    BITMAP "00001111"
    BITMAP "00001111"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00101100"
    ' tile 8
    BITMAP "01001000"
    BITMAP "11110000"
    BITMAP "11101000"
    BITMAP "00010000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    ' tile 9
    BITMAP "01001100"
    BITMAP "01001100"
    BITMAP "00101100"
    BITMAP "00001100"
    BITMAP "00011111"
    BITMAP "00111111"
    BITMAP "01000000"
    BITMAP "00000000"
    ' tile 10
    BITMAP "00000100"
    BITMAP "00000010"
    BITMAP "00000110"
    BITMAP "00001001"
    BITMAP "11111101"
    BITMAP "11111110"
    BITMAP "00000000"
    BITMAP "00000000"
    ' tile 11
    BITMAP "01100000"
    BITMAP "10010000"
    BITMAP "10111100"
    BITMAP "01111000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00111000"
    BITMAP "00110000"
    ' tile 12
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "01110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00111000"
big_bitmaps2:
    ' tile 13
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "01111000"
    BITMAP "10111100"
    BITMAP "10010000"
    BITMAP "01100000"
    ' tile 14
    BITMAP "00000001"
    BITMAP "00000010"
    BITMAP "00000011"
    BITMAP "00000111"
    BITMAP "00000110"
    BITMAP "00001110"
    BITMAP "00001100"
    BITMAP "00011100"
    ' tile 15
    BITMAP "10000000"
    BITMAP "01000000"
    BITMAP "11000000"
    BITMAP "11100000"
    BITMAP "01100000"
    BITMAP "01110000"
    BITMAP "00110000"
    BITMAP "00111000"
    ' tile 16
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00111000"
    BITMAP "00111111"
    BITMAP "00111111"
    BITMAP "00110000"
    BITMAP "01110000"
    BITMAP "01100000"
    ' tile 17
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011100"
    BITMAP "11111100"
    BITMAP "11111100"
    BITMAP "00001100"
    BITMAP "00001110"
    BITMAP "00000110"
    ' tile 18
    BITMAP "01100000"
    BITMAP "01100000"
    BITMAP "11000000"
    BITMAP "11000000"
    BITMAP "11100000"
    BITMAP "10100000"
    BITMAP "10010000"
    BITMAP "01100000"
    ' tile 19
    BITMAP "00000110"
    BITMAP "00000110"
    BITMAP "00000011"
    BITMAP "00000011"
    BITMAP "00000111"
    BITMAP "00000101"
    BITMAP "00001001"
    BITMAP "00000110"
    ' tile 20
    BITMAP "00000111"
    BITMAP "00011111"
    BITMAP "00111000"
    BITMAP "00110001"
    BITMAP "01110010"
    BITMAP "01100010"
    BITMAP "01100001"
    BITMAP "11100000"
    ' tile 21
    BITMAP "11100000"
    BITMAP "11111000"
    BITMAP "00011100"
    BITMAP "10001100"
    BITMAP "01001110"
    BITMAP "11000110"
    BITMAP "00000110"
    BITMAP "00000111"
    ' tile 22
    BITMAP "11000000"
    BITMAP "11000000"
    BITMAP "11000000"
    BITMAP "11000000"
    BITMAP "11000000"
    BITMAP "11000000"
    BITMAP "11000000"
    BITMAP "11000000"
    ' tile 23
    BITMAP "00000011"
    BITMAP "00000011"
    BITMAP "00000011"
    BITMAP "00000011"
    BITMAP "00000011"
    BITMAP "00000011"
    BITMAP "00000011"
    BITMAP "00000011"
    ' tile 24
    BITMAP "11100000"
    BITMAP "01100000"
    BITMAP "01100011"
    BITMAP "01110100"
    BITMAP "00110011"
    BITMAP "00111000"
    BITMAP "00011111"
    BITMAP "00000111"
    ' tile 25
    BITMAP "00000111"
    BITMAP "10000110"
    BITMAP "01000110"
    BITMAP "10001110"
    BITMAP "00001100"
    BITMAP "00011100"
    BITMAP "11111000"
    BITMAP "11100000"
    ' tile 26
    BITMAP "01100000"
    BITMAP "10010000"
    BITMAP "10111000"
    BITMAP "01111000"
    BITMAP "00111000"
    BITMAP "00111100"
    BITMAP "00110100"
    BITMAP "00110110"
    ' tile 27
    BITMAP "00000110"
    BITMAP "00001001"
    BITMAP "00011101"
    BITMAP "00011110"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001100"
    ' tile 28
    BITMAP "00110010"
    BITMAP "00110011"
    BITMAP "00110001"
    BITMAP "00110001"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
big_bitmaps3:
    ' tile 29
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "00001100"
    BITMAP "10001100"
    BITMAP "10001100"
    BITMAP "11001100"
    BITMAP "01001100"
    BITMAP "01101100"
    ' tile 30
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "00110000"
    BITMAP "01111000"
    BITMAP "10111000"
    BITMAP "10010000"
    BITMAP "01100000"
    ' tile 31
    BITMAP "00101100"
    BITMAP "00111100"
    BITMAP "00011100"
    BITMAP "00011100"
    BITMAP "00011100"
    BITMAP "00011010"
    BITMAP "00001001"
    BITMAP "00000110"

' The intro story plays once per FujiNet device (AppKey STORY_KEY), after
' connecting: characters jumps to it the first time, and story_exit comes
' back to story_seen, which marks it seen.
story_seen:
    key_id = STORY_KEY : key_mode = 1 : GOSUB open_key
    IF fn_ok THEN
        POKE FN_TX,49 : fn_cmd = $DE : fn_payload = 1 : GOSUB fuji_call
        GOSUB close_key
    END IF
    GOTO characters


' ---- 2. Find a server: ask the master list ---------------------------------
find_server:
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 2, 6
    ASM STRING "CHOOSE A SERVER"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 82, 7
    ASM STRING "SEARCHING..."
    ASM DECLE 0
    GOSUB load_master
    IF fn_ok = 0 THEN GOTO master_failed
    request_kind = LIST_REALMS
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO master_failed
    ' Reply: count digit, then 16 bytes each: id(2) players(2) name(12).
    realm_count = (PEEK(FN_RX) AND 255) - 48
    IF realm_count = 0 OR realm_count > 8 THEN GOTO master_bad_reply
    IF reply_len <> 1 + realm_count * 16 THEN GOTO master_bad_reply
    ASM CALL say_text
    ASM DECLE $200 + 82, 7
    ASM STRING "            "
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 42, 5
    ASM STRING "SERVER"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 54, 5
    ASM STRING "ONLINE"
    ASM DECLE 0
    FOR menu_row = 0 TO realm_count - 1
        record_offset = 1 + menu_row * 16
        #realm_ids(menu_row) = ((PEEK(FN_RX + record_offset) AND 255) - 48) * 10 + (PEEK(FN_RX + record_offset + 1) AND 255) - 48
        text_pos = 62 + menu_row * 20
        FOR fn_i = 0 TO 11
            key_char = PEEK(FN_RX + record_offset + 4 + fn_i) AND 255
            text_color = 7 : GOSUB print_char
            text_pos = text_pos + 1
        NEXT fn_i
        FOR fn_i = 0 TO 1
            key_char = PEEK(FN_RX + record_offset + 2 + fn_i) AND 255
            text_pos = 76 + menu_row * 20 + fn_i
            text_color = 5 : GOSUB print_char
        NEXT fn_i
    NEXT menu_row
    GOSUB api_close
    ASM CALL say_text
    ASM DECLE $200 + 201, 7
    ASM STRING "REPLAY INTRODUCTION"
    ASM DECLE 0
    menu_pick = 0
pick_server:
    ' The last choice (below the realms) replays the intro story.
    IF menu_pick = realm_count THEN PRINT AT 200 COLOR 6,">" ELSE PRINT AT 200 COLOR 6," "
    FOR menu_row = 0 TO realm_count - 1
        IF menu_row = menu_pick THEN
            PRINT AT 61 + menu_row * 20 COLOR 6,">"
        ELSE
            PRINT AT 61 + menu_row * 20 COLOR 6," "
        END IF
    NEXT menu_row
pick_server_input:
    GOSUB read_input
    IF input_code = IN_UP AND menu_pick > 0 THEN menu_pick = menu_pick - 1 : GOTO pick_server
    IF input_code = IN_DOWN AND menu_pick < realm_count THEN menu_pick = menu_pick + 1 : GOTO pick_server
    IF input_code <> IN_BUTTON THEN GOTO pick_server_input
    IF menu_pick = realm_count THEN #story_replay = 1 : GOTO story_entry
    realm_id = #realm_ids(menu_pick)
    GOTO connect_realm
master_bad_reply:
    GOSUB api_close
master_failed:
    ASM CALL say_text
    ASM DECLE $200 + 82, 2
    ASM STRING "NO SERVER LIST"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 102, 7
    ASM STRING "RETRYING..."
    ASM DECLE 0
    GOSUB retry_delay
    GOSUB retry_delay
    GOTO find_server

' ---- 3. Connect: realm address, then this realm's credential --------------
connect_realm:
    #realm_has_objects = 0
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 82, 7
    ASM STRING "CONNECTING..."
    ASM DECLE 0
    request_kind = REALM_ORIGIN
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO connect_failed
    ' "=" keeps the master list's own address; otherwise the reply is the origin.
    IF reply_len = 1 AND (PEEK(FN_RX) AND 255) = 61 THEN
        GOSUB api_close
    ELSE
        IF reply_len < 10 OR reply_len > 64 THEN GOSUB api_close : GOTO connect_failed
        origin_len = reply_len
        FOR fn_i = 0 TO origin_len - 1
            #origin(fn_i) = PEEK(FN_RX + fn_i) AND 255
        NEXT fn_i
        GOSUB api_close
    END IF
    key_id = REALM_KEY_BASE + realm_id
    GOSUB load_credential
    IF profile_ready = 0 THEN GOTO connect_failed
    GOTO characters
connect_failed:
    ASM CALL say_text
    ASM DECLE $200 + 102, 2
    ASM STRING "SERVER NOT FOUND"
    ASM DECLE 0
    GOSUB retry_delay
    GOSUB retry_delay
    GOTO find_server

' ---- 4. Characters ---------------------------------------------------------
characters:
    #spirit = 0
    GOSUB restore_menu_art
    IF #story_checked = 0 THEN
        ' First time on this FujiNet device: the intro story (it can't be skipped).
        #story_checked = 1
        key_id = STORY_KEY : GOSUB read_key
        IF fn_ok THEN
            #pk = key_len : GOSUB close_key
            IF #pk = 0 THEN GOTO story_entry
        END IF
    END IF
    request_kind = LIST_CHARACTERS
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO connect_failed
    GOSUB parse_characters
    GOSUB api_close
    IF char_count = 255 THEN GOTO connect_failed
    IF char_count = 0 THEN GOTO create_hero

character_select:
    GOTO slot_screen

' ---- 4a. Create a hero (Quicksilver-style choices) ------------------------
create_hero:
    #char_name(0) = 65
    FOR fn_i = 1 TO 7
        #char_name(fn_i) = 32
    NEXT fn_i
    gender = 0 : race = 0 : hero_cls = 0 : spec = 0
edit_name:
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 2, 6
    ASM STRING "NAME YOUR HERO"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 162, 2
    ASM STRING "UP/DOWN: LETTER"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 182, 2
    ASM STRING "LEFT/RIGHT: MOVE"
    ASM DECLE 0
    name_pos = 0
edit_name_draw:
    ' Names are at most six characters (they always fit the party display).
    FOR fn_i = 0 TO 5
        key_char = #char_name(fn_i)
        IF key_char = 32 THEN key_char = 45
        text_pos = 87 + fn_i
        IF fn_i = name_pos THEN text_color = 6 ELSE text_color = 7
        GOSUB print_char
    NEXT fn_i
edit_name_input:
    IF char_count AND (CONT.KEY = KEY_CLEAR) THEN GOTO slot_screen
    GOSUB read_input
    key_char = #char_name(name_pos)
    IF input_code = IN_UP THEN
        IF key_char = 32 THEN
            key_char = 65
        ELSEIF key_char = 90 THEN
            key_char = 48
        ELSEIF key_char = 57 THEN
            key_char = 32
        ELSE
            key_char = key_char + 1
        END IF
    ELSEIF input_code = IN_DOWN THEN
        IF key_char = 32 THEN
            key_char = 57
        ELSEIF key_char = 48 THEN
            key_char = 90
        ELSEIF key_char = 65 THEN
            key_char = 32
        ELSE
            key_char = key_char - 1
        END IF
    ELSEIF input_code = IN_LEFT THEN
        IF name_pos > 0 THEN name_pos = name_pos - 1
        GOTO edit_name_draw
    ELSEIF input_code = IN_RIGHT THEN
        IF name_pos < 5 THEN name_pos = name_pos + 1
        GOTO edit_name_draw
    ELSEIF input_code = IN_BUTTON THEN
        GOTO edit_name_done
    ELSE
        GOTO edit_name_input
    END IF
    #char_name(name_pos) = key_char
    GOTO edit_name_draw
edit_name_done:
    ' The name ends at the first blank and must start with a letter.
    name_len = 0
    FOR fn_i = 0 TO 5
        IF #char_name(fn_i) = 32 THEN EXIT FOR
        name_len = name_len + 1
    NEXT fn_i
    FOR fn_i = name_len TO 7
        #char_name(fn_i) = 32
    NEXT fn_i
    IF name_len = 0 OR #char_name(0) < 65 THEN
        ASM CALL say_text
        ASM DECLE $200 + 121, 2
        ASM STRING "START WITH A LETTER"
        ASM DECLE 0
        GOSUB retry_delay
        GOTO edit_name
    END IF

hero_options:
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 2, 6
    ASM STRING "CREATE YOUR HERO"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 41, 7
    ASM STRING "NAME"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 61, 7
    ASM STRING "GENDER"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 81, 7
    ASM STRING "RACE"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 101, 7
    ASM STRING "CLASS"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 121, 7
    ASM STRING "SPEC"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 141, 7
    ASM STRING "CREATE"
    ASM DECLE 0
    text_pos = 49 : text_color = 7 : GOSUB print_name
    FOR option_row = 1 TO 4
        GOSUB option_get
        text_pos = 49 + option_row * 20
        GOSUB print_option
    NEXT option_row
    option_row = 1
hero_options_draw:
    FOR menu_row = 0 TO 5
        IF menu_row = option_row THEN
            PRINT AT 40 + menu_row * 20 COLOR 6,">"
        ELSE
            PRINT AT 40 + menu_row * 20 COLOR 6," "
        END IF
    NEXT menu_row
    GOSUB option_describe
hero_options_input:
    IF char_count AND (CONT.KEY = KEY_CLEAR) THEN GOTO slot_screen
    GOSUB read_input
    IF input_code = IN_UP AND option_row > 0 THEN option_row = option_row - 1 : GOTO hero_options_draw
    IF input_code = IN_DOWN AND option_row < 5 THEN option_row = option_row + 1 : GOTO hero_options_draw
    IF input_code = IN_LEFT OR input_code = IN_RIGHT THEN
        IF option_row >= 1 AND option_row <= 4 THEN
            GOSUB option_get
            option_count = 3
            IF option_row = 1 THEN option_count = 2
            IF input_code = IN_RIGHT THEN
                option_value = option_value + 1
                IF option_value >= option_count THEN option_value = 0
            ELSE
                IF option_value = 0 THEN option_value = option_count
                option_value = option_value - 1
            END IF
            IF option_row = 1 THEN gender = option_value
            IF option_row = 2 THEN race = option_value
            IF option_row = 3 THEN hero_cls = option_value
            IF option_row = 4 THEN spec = option_value
            text_pos = 49 + option_row * 20
            GOSUB print_option
            GOSUB option_describe
        END IF
        GOTO hero_options_input
    END IF
    IF input_code <> IN_BUTTON THEN GOTO hero_options_input
    IF option_row = 0 THEN GOTO edit_name
    IF option_row <> 5 THEN GOTO hero_options_input

    ASM CALL say_text
    ASM DECLE $200 + 201, 7
    ASM STRING "CREATING...        "
    ASM DECLE 0
    request_kind = CREATE_CHARACTER
    GOSUB api_post
    IF fn_ok = 0 THEN
        ASM CALL say_text
        ASM DECLE $200 + 201, 2
        ASM STRING "NO REPLY. RETRY?   "
        ASM DECLE 0
        GOTO hero_options_input
    END IF
    IF reply_len = 5 THEN
        ' TAKEN, LIMIT or BADNM: show the server's word.
        ASM CALL say_text
        ASM DECLE $200 + 201, 2
        ASM STRING "SERVER SAYS:       "
        ASM DECLE 0
        FOR fn_i = 0 TO 4
            key_char = PEEK(FN_RX + fn_i) AND 255
            text_pos = 214 + fn_i : text_color = 2 : GOSUB print_char
        NEXT fn_i
        GOSUB api_close
        GOSUB retry_delay
        GOSUB retry_delay
        IF key_char = 84 THEN GOTO characters
        GOTO edit_name
    END IF
    GOSUB parse_characters
    GOSUB api_close
    IF char_count = 0 OR char_count = 255 THEN GOTO connect_failed
    #slot_pick = char_count - 1
    GOTO character_select


' Two lines of help for the highlighted row of the creation screen.
option_describe: PROCEDURE
    FOR #blank = 180 TO 219 : PRINT AT #blank,0 : NEXT #blank
    GOSUB option_get
    IF option_row = 0 THEN
        ASM CALL say_text
        ASM DECLE $200 + 180, 7
        ASM STRING "CHANGE NAME"
        ASM DECLE 0
    ELSEIF option_row = 1 THEN
        ASM CALL say_text
        ASM DECLE $200 + 180, 7
        ASM STRING "NO EFFECT ON STATS"
        ASM DECLE 0
    ELSEIF option_row = 2 THEN
        IF option_value = 0 THEN
            ASM CALL say_text
            ASM DECLE $200 + 180, 7
            ASM STRING "FAVORED BY FATE"
            ASM DECLE 0
        END IF
        IF option_value = 1 THEN
            ASM CALL say_text
            ASM DECLE $200 + 180, 7
            ASM STRING "STURDY MOUNTAIN FOLK"
            ASM DECLE 0
        END IF
        IF option_value = 2 THEN
            ASM CALL say_text
            ASM DECLE $200 + 180, 7
            ASM STRING "GRACEFUL FOREST FOLK"
            ASM DECLE 0
        END IF
        ASM CALL say_text
        ASM DECLE $200 + 200, 7
        ASM STRING "NO STAT EFFECT YET"
        ASM DECLE 0
    ELSEIF option_row = 3 THEN
        IF option_value = 0 THEN PRINT AT 180 COLOR 7,"FRONTLINE FIGHTER" : PRINT AT 200 COLOR 7,"PROTECTS THE PARTY"
        IF option_value = 1 THEN PRINT AT 180 COLOR 7,"HEALER" : PRINT AT 200 COLOR 7,"KEEPS THE PARTY UP"
        IF option_value = 2 THEN PRINT AT 180 COLOR 7,"SPELLCASTER (DPS)" : PRINT AT 200 COLOR 7,"DEALS MAGIC DAMAGE"
    ELSEIF option_row = 4 THEN
        IF option_value = 0 THEN PRINT AT 180 COLOR 7,"HITS HARDER" : PRINT AT 200 COLOR 7,"+2 STRENGTH"
        IF option_value = 1 THEN PRINT AT 180 COLOR 7,"FAST AND NIMBLE" : PRINT AT 200 COLOR 7,"+2 AGILITY"
        IF option_value = 2 THEN PRINT AT 180 COLOR 7,"KEEN MIND" : PRINT AT 200 COLOR 7,"+2 INTELLIGENCE"
    ELSE
        ASM CALL say_text
        ASM DECLE $200 + 180, 7
        ASM STRING "CREATE HERO"
        ASM DECLE 0
    END IF
    RETURN
END

    ASM ORG $D000

door_restore: PROCEDURE
    #box_up = 0
    FOR #di = 0 TO #box_len : IF #di < 20 THEN POKE $02DC + #di,#door_save(#di)
    NEXT #di
    RETURN
END


' Sprite 0: x = 72 + 3 * sway (double width), y = 48 + bob (4x tall), and the
' wing frame flips every 4 frames.
loading_moth: PROCEDURE
    ASM MVI var_&MOTH_T,R0
    ASM INCR R0
    ASM MVO R0,var_&MOTH_T
    ASM MVII #const_MOTH_CARD,R1
    ASM MVO R1,_mobs+16
    ASM MOVR R0,R1
    ASM SLR R1,2
    ASM ANDI #15,R1
    ASM ADDI #label_MOTH_BOB,R1
    ASM MVI@ R1,R1
    ASM ADDI #$0230,R1
    ASM MVO R1,_mobs+8
    ASM SLR R0,2
    ASM SLR R0,1
    ASM ANDI #15,R0
    ASM ADDI #label_MOTH_BOB,R0
    ASM MOVR R0,R1
    ASM MVI@ R1,R0
    ASM MOVR R0,R1
    ASM ADDR R0,R0
    ASM ADDR R1,R0
    ASM ADDI #$0648,R0
    ASM MVO R0,_mobs
    RETURN
END


option_get: PROCEDURE
    IF option_row = 1 THEN option_value = gender
    IF option_row = 2 THEN option_value = race
    IF option_row = 3 THEN option_value = hero_cls
    IF option_row = 4 THEN option_value = spec
    RETURN
END


' The full level-up screen (drawn in page 4) until the button or 15 seconds.
level_screen: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_level_screen : POKE $7FFF,$7A51
    #lx = 0
    WHILE #lx < 900
        GOSUB read_input : GOSUB sound_frame
        BORDER 0 : IF #lx < 90 THEN IF #lx AND 8 THEN BORDER 6
        #lx = #lx + 1
        IF #lx > 30 THEN IF input_code = IN_BUTTON THEN #lx = 900
    WEND
    BORDER 0
    RETURN
END



place_me_sprite: PROCEDURE
    eh = local_slot : #walk_phase = me_x + me_y + 2 : GOSUB walking_hero_card
    ' The figures face left; turn to the last way walked or aimed sideways.
    IF #facing = IN_LEFT THEN #face_flip = 0
    IF #facing = IN_RIGHT THEN #face_flip = FLIP
    ' A hit flashes the hero lavender (a color no hero wears) for a moment.
    IF hurt_flash AND 4 THEN #ecard = (#ecard AND $EFF8) + $1005
    SPRITE 0,$0208 + me_x,$0108 + me_y + 8 + #face_flip,#ecard
    RETURN
END


' Network calls stay in unpaged code: while waiting, fuji_call runs
' room_frame, which reaches page-1 procedures.
load_signs: PROCEDURE
    IF sign_mode = 0 THEN FOR #pk = 0 TO 3 : sign_cells(#pk) = 0 : NEXT #pk
    request_kind = LOAD_SIGNS : GOSUB api_post
    IF fn_ok = 0 THEN RETURN
    POKE $7FFF,$7A54 : GOSUB p4_load_signs : POKE $7FFF,$7A51
    GOSUB api_close
    RETURN
END


' Redraws map card ecell: a standing hero if one is there, else the map tile.
' Your own hero wins when several share a card.
' Each frame checks six cards of a wild room; a swaying tree shows the frame
' its own clock gives (changing every 32, 64 or 128 frames, offset by its
' cell), so the trees never move in step.
tree_frame: PROCEDURE
    tree_t = tree_t + 1
    FOR tree_k = 1 TO 6
        tree_i = tree_i + 1 : IF tree_i >= 220 THEN tree_i = 0
        #gcard = #base_cards(tree_i)
        IF #gcard = TREE_CARD OR #gcard = TREE_CARD + 8 THEN
            #gcard = TREE_CARD : IF (tree_t + tree_i * 29) AND tree_rates(tree_i AND 3) THEN #gcard = TREE_CARD + 8
            IF #gcard <> #base_cards(tree_i) THEN #base_cards(tree_i) = #gcard : ecell = tree_i : GOSUB draw_cell
        END IF
    NEXT tree_k
    RETURN
END
tree_rates:
    DATA 32,64,32,128



' #keep = 1 when ecell is among the #kn cells listed at #kp.
keep_cell: PROCEDURE
    #keep = 0
    IF #kn THEN FOR #k = 0 TO #kn - 1 : IF PEEK(#kp + #k) = ecell THEN #keep = 1
    NEXT #k
    RETURN
END


light_check: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_light_check : POKE $7FFF,$7A51
    IF #relight_due THEN
        #relight_due = 0 : GOSUB relight
        IF #notice_at THEN GOSUB show_notices  ' the relight wrote over the messages
    END IF
    RETURN
END


draw_gauges: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_draw_gauges : POKE $7FFF,$7A51
    RETURN
END

bar_px: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_bar_px : POKE $7FFF,$7A51
    RETURN
END

' #ecard for card #lx of bar #g: a space when empty, else GRAM 26-29, orange
' (10) for health and cyan (9) for energy.
bar_card: PROCEDURE
    GOSUB bar_px
    #ecard = 40 * 8 + $1802  ' an empty framed card
    IF #fill > #lx * 4 THEN
        #fill = #fill - #lx * 4 : IF #fill > 4 THEN #fill = 4
        #ecard = (25 + #fill) * 8 + $1802
    END IF
    IF #g AND 1 THEN #ecard = #ecard - 1
    RETURN
END



notice_frame: PROCEDURE
    #notice_frames = #notice_frames - 1
    IF #notice_frames THEN RETURN
    #msg_count = 0
    GOSUB clear_bottom_notice
    RETURN
END


solid_bitmap:
    BITMAP "########"
    BITMAP "########"
    BITMAP "########"
    BITMAP "########"
    BITMAP "########"
    BITMAP "########"
    BITMAP "########"
    BITMAP "########"

' Per moth: how far it trails the line, its card and color, its x.
death_line:
    DATA 0,6,2,9,4,8,1,5
    DATA MOTH_CARD,$0800 + 39 * 8 + 6,$0800 + 39 * 8 + 2,MOTH_CARD,$0800 + 39 * 8 + 6,$0800 + 39 * 8 + 2,MOTH_CARD,$0800 + 39 * 8 + 6
    DATA $0200 + 10,$0200 + 31,$0200 + 48,$0200 + 70,$0200 + 89,$0200 + 108,$0200 + 131,$0200 + 150



exchange_room: PROCEDURE
    position_ok = 0 : idle_frames = 0 : reload_area = 0
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO room_failed
    GOSUB check_reload
    IF reload_area THEN GOTO room_done
    IF reply_len = 4 THEN
        IF (PEEK(FN_RX) AND 255) = 70 AND (PEEK(FN_RX + 1) AND 255) = 85 THEN
            IF (PEEK(FN_RX + 2) AND 255) = 76 AND (PEEK(FN_RX + 3) AND 255) = 76 THEN
                IF was_full = 0 THEN
                    was_full = 1
                    ASM CALL say_text
                    ASM DECLE $200 + 85, 7
                    ASM STRING "ROOM FULL"
                    ASM DECLE 0
                    ASM CALL say_text
                    ASM DECLE $200 + 105, 7
                    ASM STRING "RETRYING"
                    ASM DECLE 0
                END IF
            END IF
        END IF
        GOTO room_done
    END IF
    #marker = PEEK(FN_RX) AND 255
    IF #ordered AND #marker <> 37 THEN GOTO room_done
    IF #marker = 33 OR #marker = 35 OR #marker = 37 THEN
        GOSUB read_combat
        IF position_ok = 0 THEN GOTO room_done
        GOTO publish_roster
    END IF
    IF reply_len = 0 OR reply_len > ROOM_BYTES OR reply_len % ROOM_RECORD <> 0 THEN GOTO room_done
    FOR hero = 0 TO 14
        #next_xy(hero) = ABSENT
    NEXT hero
    FOR record_offset = 0 TO reply_len - 1 STEP ROOM_RECORD
        hero = (PEEK(FN_RX + record_offset) AND 255) - 65
        IF hero > 14 THEN GOTO room_done
        IF #next_xy(hero) <> ABSENT THEN GOTO room_done
        pair_offset = record_offset + 1
        GOSUB decode_pair
        IF pair_ok = 0 THEN GOTO room_done
        #next_xy(hero) = pair_x * 256 + pair_y
        digit = (PEEK(FN_RX + record_offset + 7) AND 255) - 48
        IF digit > 9 THEN GOTO room_done
        #next_class(hero) = digit
        IF record_offset = 0 THEN
            next_local = hero : reply_x = pair_x : reply_y = pair_y
        END IF
    NEXT record_offset
    IF request_kind = MOVE_IN_ROOM THEN
        IF reply_x <> target_x OR reply_y <> target_y THEN GOTO room_done
    END IF
    IF #legacy_wolves = 0 THEN
        #legacy_wolves = 1 : GOSUB refresh_wolf_spawns
    END IF
    roster_size = reply_len / ROOM_RECORD
publish_roster:
    ' Publish only a completely validated snapshot.
    FOR hero = 0 TO 14
        IF #feet(hero) <> ABSENT AND #next_xy(hero) <> ABSENT THEN
            IF #hero_class(hero) <> #next_class(hero) THEN
                rh = hero : #new_cell = ABSENT : GOSUB place_peer
            END IF
        END IF
        #room_xy(hero) = #next_xy(hero)
        IF #next_xy(hero) <> ABSENT THEN #hero_class(hero) = #next_class(hero)
    NEXT hero
    local_slot = next_local
    position_ok = 1
    IF #next_social THEN GOSUB apply_social
    ' Our record's class digit says whether we walk as a spirit (3-5).
    IF local_slot < 15 THEN
        #spirit_now = (#hero_class(local_slot) >= 3) AND (#hero_class(local_slot) <= 5)
        IF #spirit_now <> #spirit THEN #spirit = #spirit_now : #corpse_due = 1 : #spirit_paint = 1
    END IF
    IF was_full THEN
        was_full = 0 : GOSUB drop_notices
        FOR ecell = 0 TO 219
            GOSUB draw_cell
        NEXT ecell
        IF #combat THEN GOSUB draw_gauges
        GOSUB draw_party
    END IF
    GOSUB update_remotes
room_done:
    GOSUB api_close
    IF position_ok AND #refresh_level THEN
        #sheet_page = 0 : GOSUB read_sheet
        IF #menu_len THEN GOSUB draw_hud
    END IF
room_failed:
    RETURN
END

decode_pair: PROCEDURE
    pair_ok = 0 : #coord = 0
    FOR fn_i = 0 TO 5
        digit = PEEK(FN_RX + pair_offset + fn_i) AND 255
        IF digit < 48 OR digit > 57 THEN RETURN
        #coord = #coord * 10 + digit - 48
        IF fn_i = 2 THEN
            IF #coord > MAX_X THEN RETURN
            pair_x = #coord : #coord = 0
        END IF
    NEXT fn_i
    IF #coord > MAX_Y THEN RETURN
    pair_y = #coord : pair_ok = 1
    RETURN
END


read_combat: PROCEDURE
    IF reply_len < 16 THEN RETURN
    FOR hero = 0 TO 14
        #next_xy(hero) = ABSENT
    NEXT hero
    FOR #i = 1 TO 10
        digit = PEEK(FN_RX + #i) AND 255
        IF digit < 48 OR digit > 57 THEN RETURN
    NEXT #i
    #i = 1 : GOSUB three_digits : #next_hp = #value
    #i = 4 : GOSUB three_digits : #next_energy = #value
    IF #next_hp > 100 OR #next_energy > 100 THEN RETURN
    #i = 7 : GOSUB three_digits : #next_serial = #value
    #result = (PEEK(FN_RX + 10) AND 255) - 48
    #incoming_fenris = ABSENT : #in_heal_lo = 0 : #in_heal_hi = 0
    #i = 11 : #incoming_count = 0 : #incoming_deaths = ABSENT
    IF #marker <> 33 THEN
        #incoming_deaths = (PEEK(FN_RX + #i) AND 255) - 48
        IF #incoming_deaths > 63 THEN RETURN
        #i = #i + 1
    END IF
    WHILE #i < reply_len
        IF (PEEK(FN_RX + #i) AND 255) = 33 THEN GOTO combat_roster
        IF #incoming_count >= 28 OR #i + 1 >= reply_len THEN RETURN
        pair_x = (PEEK(FN_RX + #i) AND 255) - 65
        pair_y = (PEEK(FN_RX + #i + 1) AND 255) - 65
        ' Lowercase column means Fenris (or a boss), a lowercase row a healer
        ' (g=1). Commit only after validating the roster.
        IF pair_x >= 32 AND pair_x <= 51 THEN
            IF #incoming_fenris <> ABSENT THEN RETURN
            #incoming_fenris = #incoming_count : pair_x = pair_x - 32
        END IF
        IF pair_y >= 32 AND pair_y <= 42 THEN
            pair_y = pair_y - 32
            IF #incoming_count < 16 THEN #in_heal_lo = #in_heal_lo OR bit_of(#incoming_count)
            IF #incoming_count >= 16 THEN #in_heal_hi = #in_heal_hi OR bit_of(#incoming_count - 16)
        END IF
        IF pair_x > 19 OR pair_y > 10 THEN RETURN
        #incoming_wolves(#incoming_count) = pair_y * 20 + pair_x
        #i = #i + 2 : #incoming_count = #incoming_count + 1
    WEND
    RETURN
combat_roster:
    #i = #i + 1
    ' Social block: "$", party slots 0-2, chat (slot, phrase, sequence), inviter.
    #next_social = 0
    IF #i + 8 <= reply_len THEN
        IF (PEEK(FN_RX + #i) AND 255) = 36 THEN
            FOR #pk = 0 TO 6 : #social(#pk) = (PEEK(FN_RX + #i + 1 + #pk) AND 255) : NEXT #pk
            #next_social = 1 : #i = #i + 8
        END IF
    END IF
    ' Bodies: "*", a count, then column and row letters.
    #next_body_count = 0
    IF #i + 2 <= reply_len THEN
        IF (PEEK(FN_RX + #i) AND 255) = 42 THEN
            #next_body_count = (PEEK(FN_RX + #i + 1) AND 255) - 48
            IF #next_body_count > 4 OR #i + 2 + #next_body_count * 2 > reply_len THEN RETURN
            #i = #i + 2
            ' (An IntyBASIC FOR always runs once, so test the count first.)
            IF #next_body_count THEN
                FOR #pk = 1 TO #next_body_count
                    pair_x = (PEEK(FN_RX + #i) AND 255) - 65 : pair_y = (PEEK(FN_RX + #i + 1) AND 255) - 65
                    IF pair_x > 19 OR pair_y > 10 THEN RETURN
                    #next_bodies(#pk - 1) = pair_y * 20 + pair_x : #i = #i + 2
                NEXT #pk
            END IF
        END IF
    END IF
    ' Harvest spots: "^", a count, then column, row and kind (C copper node,
    ' c a used one, H honeyweed, W a wolf's body).
    #next_spot_count = 0
    IF #i + 2 <= reply_len THEN
        IF (PEEK(FN_RX + #i) AND 255) = 94 THEN
            #next_spot_count = (PEEK(FN_RX + #i + 1) AND 255) - 48
            IF #next_spot_count > 6 OR #i + 2 + #next_spot_count * 3 > reply_len THEN RETURN
            #i = #i + 2
            IF #next_spot_count THEN
                FOR #pk = 1 TO #next_spot_count
                    pair_x = (PEEK(FN_RX + #i) AND 255) - 65 : pair_y = (PEEK(FN_RX + #i + 1) AND 255) - 65
                    IF pair_x > 19 OR pair_y > 10 THEN RETURN
                    #next_spots(#pk - 1) = pair_y * 20 + pair_x
                    #next_kind(#pk - 1) = PEEK(FN_RX + #i + 2) AND 255 : #i = #i + 3
                NEXT #pk
            END IF
        END IF
    END IF
    ' Combat: "~1" while a monster is after the hero, "~0" otherwise.
    #next_combat = ABSENT
    IF #i + 2 <= reply_len THEN
        IF (PEEK(FN_RX + #i) AND 255) = 126 THEN #next_combat = (PEEK(FN_RX + #i + 1) AND 255) - 48 : #i = #i + 2
    END IF
    IF #next_combat > 1 AND #next_combat <> ABSENT THEN RETURN
    GOSUB party_block : IF #parse_bad THEN RETURN  ' party vitals and lights (page 4)
    #roster_bytes = reply_len - #i
    IF #roster_bytes = 0 OR #roster_bytes > 60 OR (#roster_bytes % 4 <> 0) THEN RETURN
    FOR record_offset = #i TO reply_len - 1 STEP 4
        hero = (PEEK(FN_RX + record_offset) AND 255) - 65
        IF hero > 14 THEN RETURN
        IF #next_xy(hero) <> ABSENT THEN RETURN
        pair_x = (PEEK(FN_RX + record_offset + 1) AND 255) - 33
        pair_y = (PEEK(FN_RX + record_offset + 2) AND 255) - 33
        digit = (PEEK(FN_RX + record_offset + 3) AND 255) - 48
        IF pair_x > 38 OR pair_y > 20 OR digit > 9 THEN RETURN
        pair_x = pair_x * 4 : pair_y = pair_y * 4
        #next_xy(hero) = pair_x * 256 + pair_y : #next_class(hero) = digit
        IF record_offset = #i THEN next_local = hero : reply_x = pair_x : reply_y = pair_y
    NEXT record_offset
    IF request_kind = MOVE_IN_ROOM THEN
        IF reply_x <> target_x OR reply_y <> target_y THEN RETURN
        IF #marker = 37 AND #next_serial <> (#serial + 1) % 1000 THEN RETURN
    END IF
    IF #legacy_wolves THEN
        #legacy_wolves = 0 : GOSUB refresh_wolf_spawns
    END IF
    ' Baseline on entry. Only a fully validated newer snapshot can queue a howl.
    IF #incoming_deaths <> ABSENT AND #death_seen <> ABSENT THEN
        IF #incoming_deaths <> #death_seen AND #sent_shot AND #result >= 6 THEN #refresh_level = #realm_has_xp : #quest_tick = 8
        #deaths_waiting = #deaths_waiting + ((#incoming_deaths - #death_seen) AND 63)
    END IF
    #death_seen = #incoming_deaths
    ' Redraw only what changed: clearing a card that stays makes it flicker.
    #old_count = #body_count : #body_count = 0
    #kp = VARPTR #next_bodies(0) : #kn = #next_body_count
    IF #old_count THEN FOR #i = 0 TO #old_count - 1 : ecell = #bodies(#i) : GOSUB keep_cell : IF #keep = 0 THEN GOSUB draw_cell
    NEXT #i
    #body_count = #next_body_count
    IF #body_count THEN
        FOR #i = 0 TO #body_count - 1
            IF #i >= #old_count THEN #body_spr(#i) = 0 ELSE IF #bodies(#i) <> #next_bodies(#i) THEN #body_spr(#i) = 0
            #bodies(#i) = #next_bodies(#i) : ecell = #bodies(#i) : GOSUB draw_cell
        NEXT #i
    END IF
    IF #next_combat <> ABSENT THEN #in_combat = #next_combat
    #old_count = #spot_count : #spot_count = 0
    #kp = VARPTR #next_spots(0) : #kn = #next_spot_count
    IF #old_count THEN FOR #i = 0 TO #old_count - 1 : ecell = #spots(#i) : GOSUB keep_cell : IF #keep = 0 THEN GOSUB draw_cell
    NEXT #i
    #spot_count = #next_spot_count
    IF #spot_count THEN
        FOR #i = 0 TO #spot_count - 1
            IF #spots(#i) <> #next_spots(#i) OR #i >= #old_count THEN spot_spr(#i) = 0
            #spots(#i) = #next_spots(#i) : #spot_kind(#i) = #next_kind(#i) : ecell = #spots(#i) : GOSUB draw_cell
        NEXT #i
    END IF
    GOSUB apply_party
    #old_count = #wolf_count : #wolf_count = 0
    #kp = VARPTR #incoming_wolves(0) : #kn = #incoming_count
    IF #old_count THEN
        FOR #i = 0 TO #old_count - 1
            ecell = #wolves(#i) : GOSUB keep_cell : IF #keep = 0 THEN GOSUB draw_cell
        NEXT #i
    END IF
    ' Fenris announces himself in the messages when he appears.
    IF #fenris = ABSENT AND #incoming_fenris <> ABSENT AND #spirit = 0 THEN IF area_id < 38 THEN GOSUB fenris_rises
    #wolf_count = #incoming_count : #fenris = #incoming_fenris
    #heal_lo = #in_heal_lo : #heal_hi = #in_heal_hi
    IF #wolf_count THEN
        FOR #i = 0 TO #wolf_count - 1
            ' A step to a neighbouring card slides (mob_sprites); anything else jumps.
            ' #slide_from also keeps the way it faces (mob_sprites) while it stands.
            #slide_t(#i) = 0 : #to = #incoming_wolves(#i)
            IF #i >= #old_count OR area_id = GROBERS_LAKE THEN #slide_from(#i) = #to
            IF #i < #old_count AND area_id <> GROBERS_LAKE THEN
                #from = #wolves(#i)
                IF #to = #from + 20 OR #from = #to + 20 OR (#to / 20 = #from / 20 AND (#to = #from + 1 OR #from = #to + 1)) THEN
                    #slide_from(#i) = #from : #slide_t(#i) = SLIDE_FRAMES : #wolf_spr(#i) = 9
                ELSEIF #to <> #from THEN
                    #slide_from(#i) = #to
                END IF
            END IF
            #wolves(#i) = #incoming_wolves(#i)
        NEXT #i
        FOR #i = 0 TO #wolf_count - 1
            ecell = #wolves(#i) : GOSUB draw_cell
        NEXT #i
    END IF
    IF #combat AND #next_hp < #hp AND #spirit = 0 THEN #hurt_frames = 9 : hurt_flash = 24
    IF #combat = 0 OR #hp <> #next_hp OR #energy <> #next_energy THEN
        #hp = #next_hp : #energy = #next_energy : GOSUB draw_gauges
    END IF
    IF request_kind = MOVE_IN_ROOM AND #sent_shot THEN
        IF #sent_shot > 4 AND #sent_shot < 9 THEN
            #fish_result = #result
            IF #result = 5 THEN #catch_pending = 1 : #quest_tick = 8
        ELSE
            IF hero_cls AND (#bolt_pixels = 0) THEN SPRITE 7,0
            IF #result >= 10 THEN
                GOSUB hero_jump
            ELSEIF #result THEN
                GOSUB start_effect
            END IF
        END IF
        #shot = 0 : #sent_shot = 0 : use_sent = 0
    END IF
    #combat = 1
    IF #ordered = 0 OR #entering_area OR request_kind = MOVE_IN_ROOM THEN #serial = #next_serial
    IF #marker = 37 THEN #ordered = 1
    roster_size = #roster_bytes / 4 : position_ok = 1
    RETURN
END

bolt_inks:
    DATA 7,$1001,7,$1001,$1007,1,6,7,2,$1002,7,$1001

effect_frame: PROCEDURE
    IF #bolt_pixels THEN
        IF #bolt_dir = IN_UP THEN #bolt_y = #bolt_y - 1
        IF #bolt_dir = IN_DOWN THEN #bolt_y = #bolt_y + 1
        IF #bolt_dir = IN_LEFT THEN #bolt_x = #bolt_x - 1
        IF #bolt_dir = IN_RIGHT THEN #bolt_x = #bolt_x + 1
        #bolt_pixels = #bolt_pixels - 1
        GOSUB place_bolt
        IF #bolt_pixels THEN RETURN
        #fx_cell = #bolt_y / 8 * 20 + #bolt_x / 8
        #fx_art = #bolt_art : #fx_ticks = 4
        SPRITE 7,0
        ecell = #fx_cell : GOSUB draw_cell
        RETURN
    END IF
    IF #fx_cell = ABSENT THEN RETURN
    #fx_ticks = #fx_ticks - 1
    IF #fx_ticks THEN RETURN
    ecell = #fx_cell : #fx_cell = ABSENT
    IF #area_tiles(ecell) = 1 THEN SPRITE 7,0
    IF #fx_hit THEN
        #hit_frames = 6
        #fx_cell = ecell : #fx_hit = 0 : #fx_art = (42-32)*8+2 : #fx_ticks = 8
    END IF
    GOSUB draw_cell
    RETURN
END
sound_frame: PROCEDURE
    ' The chime takes the cast channel, leaving impacts and wolf howls audible.
    IF #chime_frames THEN
        #cast_frames = 0 : #chime_frames = #chime_frames - 1
        SOUND 2,quest_notes(#chime_frames / 8),quest_volume(#chime_frames AND 7)
    ELSEIF #cast_frames THEN
        #cast_frames = #cast_frames - 1
        SOUND 2,70 + #cast_frames * 18,#cast_frames
    END IF
    GOSUB extra_sounds
    IF #hurt_frames THEN
    ELSEIF #hit_frames THEN
        IF #whoosh_frames THEN #whoosh_frames = 0 : SOUND 4,9,$38
        #hit_frames = #hit_frames - 1
        SOUND 2,720 - #hit_frames * 95,#hit_frames * 2
    ELSEIF #whoosh_frames THEN
        GOSUB whoosh_frame
    END IF
    IF #deaths_waiting AND (#howl_frames = 0) THEN
        IF #fx_hit = 0 AND #hit_frames < 3 THEN
            #deaths_waiting = #deaths_waiting - 1 : #howl_frames = 26
            IF #room_ground = 8 THEN #howl_frames = 7
        END IF
    END IF
    IF #howl_frames THEN
        #howl_frames = #howl_frames - 1
        #howl_period = 790 - #howl_frames * 20 + (#howl_frames AND 2) * 9
        IF #room_ground = 8 THEN #howl_period = 80 - #howl_frames * 7
        #howl_volume = #howl_frames / 3 + 3
        IF #howl_frames < 4 THEN #howl_volume = #howl_frames * 2
        SOUND 2,#howl_period,#howl_volume
    END IF
    RETURN
END
read_sheet: PROCEDURE
    request_kind = LOAD_SHEET
    GOSUB fetch_menu_text
    IF #menu_len <> 108 AND #menu_len <> 128 THEN GOTO invalid_sheet
    IF #menu_text(0) <> 83 OR #menu_text(1) <> 48 + #sheet_page THEN GOTO invalid_sheet
    IF #menu_text(2) < 48 OR #menu_text(2) > 57 OR #menu_text(3) < 48 OR #menu_text(3) > 57 THEN GOTO invalid_sheet
    #sheet_level = (#menu_text(2) - 48) * 10 + #menu_text(3) - 48
    IF #sheet_level = 0 THEN GOTO invalid_sheet
    IF #sheet_level > char_level THEN level_pending = 1
    IF #menu_len = 128 THEN #realm_has_xp = 1 : GOSUB read_xp_bar
    char_level = #sheet_level : #refresh_level = 0
    RETURN
invalid_sheet:
    #menu_len = 0
    RETURN
END


basement_card: PROCEDURE
    IF #ltile = 6 THEN #ecard = $0800 + 46 * 8 + 6 : RETURN
    IF #ltile <> 2 THEN #ecard = 0 : RETURN
    GOSUB wall_card
    IF ecell < 20 OR ecell >= 200 OR #col = 0 OR #col = 19 THEN
        IF ecell = 80 OR ecell = 139 THEN #ecard = $1800 + 48 * 8 + 2
        RETURN
    END IF
    ' Paired stone piers, banded casks and stacks of braced crates.
    #ecard = $0800 + 43 * 8 + 2
    IF #col > 14 OR (ecell >= 27 AND ecell <= 30) THEN #ecard = $1800 + 44 * 8 + 2
    IF (#west OR #east) = 0 THEN #ecard = $1800 + 45 * 8
    RETURN
END

    ASM ORG $A000


back_prompt: PROCEDURE
    RETURN
END

' Keypad 3: resume, confirm the trip Home, or leave for Character Select.
game_menu: PROCEDURE
    #menu_pick = 0
game_menu_show:
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 1, 6
    ASM STRING "MENU"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 41, 7
    ASM STRING "RESUME"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 61, 7
    ASM STRING "RETURN HOME"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 81, 7
    ASM STRING "CHARACTER SELECT"
    ASM DECLE 0
    PRINT AT 121,"VOICES"
game_menu_music:
    ' MUSIC: ON or OFF (the lower side buttons switch it too).
    PRINT AT 101,"MUSIC: "
    IF music_off THEN PRINT AT 108,"OFF" ELSE PRINT AT 108,"ON "
game_menu_draw:
    ' The picked row is yellow with the marker, the other white.
    FOR #pk = 40 TO 136
        #pr = PEEK($200 + #pk) AND $FFF8
        IF #pk / 20 = #menu_pick + 2 THEN #pr = #pr + 6 ELSE #pr = #pr + 7
        IF #pk % 20 = 0 THEN #pr = 0
        POKE $200 + #pk,#pr
    NEXT #pk
    PRINT AT 40 + #menu_pick * 20 COLOR 6,">"
game_menu_wait:
    GOSUB modal_input
    IF #menu_release AND input_code <> IN_CLOSE_MENU THEN GOTO game_menu_wait  ' CLEAR from VOICES: let go first
    IF reload_area OR input_code = IN_CLOSE_MENU OR CONT.KEY = KEY_CLEAR THEN #menu_pick = 0 : RETURN
    IF input_code = IN_BUTTON AND #menu_pick = 3 THEN music_off = 1 - music_off : GOTO game_menu_music
    IF input_code = IN_BUTTON AND #menu_pick = 4 THEN GOSUB voice_test : #menu_pick = 4 : #menu_release = 1 : GOTO game_menu_show
    IF input_code = IN_BUTTON THEN RETURN
    IF input_code = IN_UP AND #menu_pick > 0 THEN #menu_pick = #menu_pick - 1 : GOTO game_menu_draw
    IF input_code = IN_DOWN AND #menu_pick < 4 THEN #menu_pick = #menu_pick + 1 : GOTO game_menu_draw
    GOTO game_menu_wait
END

' A screen the realm composes (see server/screens.py). The header is "W",
' the page count, the selectable item count, the screen ENTER opens ("-" for
' none) and the icon art version ("-" for none). Rows are split by "|"; "~"
' and a hex digit set the color, "^" and a character draw one card (0-2 class
' figure, 3-9 rarity gem, A onward GRAM 26 onward) and "{" and a character jump
' to a column. Left/Right page, Up/Down select, ENTER opens the item screen,
' CLEAR goes back, and the side button closes.
loading_room: PROCEDURE
    ' The loading moth flaps by redefining card 39 (moth_wings), so card 40
    ' keeps the bars' empty card and the status row stays whole.
    DEFINE 39,1,moth_vine_bitmaps
    WAIT
    ' Called on a cleared display before the first request for this room.
    in_world = 0 : #loading = 1
    RETURN
END

' Counts frames spent waiting on FujiNet while a room loads (no text shown).
loading_frame: PROCEDURE
    #loading = #loading + 1
    RETURN
END

refresh_wolf_spawns: PROCEDURE
    FOR ecell = 0 TO 219
        IF #base_cards(ecell) = figure_words(2) THEN GOSUB draw_cell
    NEXT ecell
    RETURN
END

print_menu_line: PROCEDURE
    #line_start = text_pos : #line_last = 19
    IF in_world THEN #line_last = 16  ' The last three HUD cards hold the player count.
    FOR digit = 0 TO #line_last
        key_char = #menu_text(#text_offset + digit)
        GOSUB print_char
        text_pos = text_pos + 1
    NEXT digit
    IF #menu_text(0) = 73 OR (#menu_text(0) = 80 AND #text_offset = 22) THEN
        #tier = #menu_text(#text_offset) - 48
        IF #tier > 6 THEN #tier = 0
        PRINT AT #line_start,rarity_cards(#tier)
    END IF
    RETURN
END

read_professions: PROCEDURE
    request_kind = LOAD_PROFESSIONS : GOSUB fetch_menu_text
    POKE $7FFF,$7A54 : GOSUB p4_read_professions : POKE $7FFF,$7A51
    RETURN
END


' ---- Menus and text ---------------------------------------------------------

browse_list: PROCEDURE
    #list_pick = 0 : #list_page = 0
fetch_list:
    request_kind = LIST_QUESTS
    IF menu_key = MENU_BAG THEN request_kind = LIST_ITEMS
    GOSUB fetch_menu_text
    IF #menu_len < 2 OR #menu_len > 122 OR (#menu_len - 2) % 30 <> 0 THEN GOTO list_error
    IF #menu_text(0) <> 76 THEN
        IF menu_key <> MENU_BAG OR #menu_text(0) <> 73 THEN GOTO list_error
    END IF
    IF #menu_text(1) <> 48 AND #menu_text(1) <> 49 THEN GOTO list_error
    #list_count = (#menu_len - 2) / 30
    IF #list_count = 0 AND #list_page > 0 THEN #list_pick = 0 : #list_page = #list_page - 1 : GOTO fetch_list
    FOR cell = 0 TO #menu_len - 1
        IF cell >= 2 AND (cell - 2) % 30 < 10 THEN
            IF #menu_text(cell) < 48 OR #menu_text(cell) > 57 THEN GOTO list_error
        END IF
    NEXT cell
    IF menu_key <> MENU_BAG OR #list_count = 0 THEN
        #list_pick = 0
    ELSEIF #list_pick >= #list_count THEN
        #list_pick = #list_count - 1
    END IF
    CLS
    IF menu_key = MENU_BAG THEN
        ASM CALL say_text
        ASM DECLE $200 + 0, 6
        ASM STRING "INVENTORY"
        ASM DECLE 0
        ASM CALL say_text
        ASM DECLE $200 + 180, 2
        ASM STRING "9: CLOSE"
        ASM DECLE 0
        IF #list_count = 0 THEN
            ASM CALL say_text
            ASM DECLE $200 + 60, 7
            ASM STRING "YOUR BAG IS EMPTY"
            ASM DECLE 0
        END IF
    ELSE
        ASM CALL say_text
        ASM DECLE $200 + 0, 6
        ASM STRING "QUEST JOURNAL"
        ASM DECLE 0
        IF #list_count = 0 THEN
            ASM CALL say_text
            ASM DECLE $200 + 60, 7
            ASM STRING "NO ACTIVE QUESTS"
            ASM DECLE 0
        END IF
    END IF
    IF #list_page OR #menu_text(1) = 49 THEN
        ASM CALL say_text
        ASM DECLE $200 + 200, 2
        ASM STRING "LEFT/RIGHT: PAGE"
        ASM DECLE 0
    END IF
    GOSUB list_controls
list_rows:
    FOR menu_row = 0 TO #list_count
        text_color = 7
        IF menu_row = #list_pick THEN text_color = 6
        IF menu_row = #list_count THEN
            PRINT AT 160 COLOR text_color,"BACK TO MAP"
        ELSE
            #text_offset = 12 + menu_row * 30
            text_pos = 40 + menu_row * 20
            GOSUB print_menu_line
        END IF
    NEXT menu_row
list_choose:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU THEN RETURN
    IF input_code = IN_UP AND #list_pick > 0 THEN #list_pick = #list_pick - 1 : GOTO list_rows
    IF input_code = IN_DOWN AND #list_pick < #list_count THEN #list_pick = #list_pick + 1 : GOTO list_rows
    IF input_code = IN_LEFT AND #list_page > 0 THEN #list_pick = 0 : #list_page = #list_page - 1 : GOTO fetch_list
    IF input_code = IN_RIGHT AND #menu_text(1) = 49 THEN #list_pick = 0 : #list_page = #list_page + 1 : GOTO fetch_list
    IF input_code <> IN_BUTTON THEN GOTO list_choose
    IF #list_pick = #list_count THEN RETURN
    FOR cell = 0 TO 9
        #entry_handle(cell) = #menu_text(2 + #list_pick * 30 + cell)
    NEXT cell
    IF menu_key = MENU_BAG THEN
        GOSUB inventory_item
        IF reload_area OR input_code = IN_CLOSE_MENU THEN RETURN
        GOTO fetch_list
    END IF
    #review_page = 0
journal_review:
    request_kind = REVIEW_QUEST
    GOSUB fetch_menu_text
    IF #menu_len = 4 AND #menu_text(0) = 71 THEN GOTO fetch_list
    IF #menu_len <> 121 OR (#menu_text(0) <> 68 AND #menu_text(0) <> 77) THEN GOTO list_error
journal_details:
    CLS
    FOR menu_row = 0 TO 5
        #text_offset = 1 + menu_row * 20
        text_pos = menu_row * 20 : text_color = 6
        IF menu_row > 0 THEN text_pos = text_pos + 20 : text_color = 7
        GOSUB print_menu_line
    NEXT menu_row
    IF #review_page OR #menu_text(0) = 77 THEN
        ASM CALL say_text
        ASM DECLE $200 + 140, 2
        ASM STRING "LEFT/RIGHT: PAGE"
        ASM DECLE 0
    END IF
    #list_pick = 0
    #confirm_drop = 0
    GOTO journal_actions
journal_confirm:
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 0, 2
    ASM STRING "ABANDON THIS QUEST?"
    ASM DECLE 0
    #text_offset = 1 : text_pos = 60 : text_color = 7 : GOSUB print_menu_line
    #list_pick = 0 : #confirm_drop = 1
journal_actions:
    text_color = 6
    IF #list_pick THEN text_color = 7
    IF #confirm_drop THEN
        PRINT AT 160 COLOR text_color,"KEEP QUEST"
    ELSE
        PRINT AT 160 COLOR text_color,"BACK TO LIST"
    END IF
    text_color = 7
    IF #list_pick THEN text_color = 6
    PRINT AT 180 COLOR text_color,"ABANDON QUEST"
journal_action_wait:
    GOSUB modal_input
    IF reload_area THEN RETURN
    IF input_code = IN_UP THEN #list_pick = 0 : GOTO journal_actions
    IF input_code = IN_DOWN THEN #list_pick = 1 : GOTO journal_actions
    IF #confirm_drop = 0 THEN
        IF input_code = IN_LEFT AND #review_page > 0 THEN #review_page = #review_page - 1 : GOTO journal_review
        IF input_code = IN_RIGHT AND #menu_text(0) = 77 THEN #review_page = #review_page + 1 : GOTO journal_review
    END IF
    IF input_code <> IN_BUTTON THEN GOTO journal_action_wait
    IF #confirm_drop = 0 THEN
        IF #list_pick THEN GOTO journal_confirm
        GOTO fetch_list
    END IF
    IF #list_pick = 0 THEN GOTO journal_details
    request_kind = DROP_QUEST
    GOSUB fetch_menu_text
    IF #menu_len <> 2 OR #menu_text(0) <> 79 OR #menu_text(1) <> 75 THEN GOTO list_error
    GOTO fetch_list
list_error:
    CLS
    IF menu_key = MENU_BAG THEN PRINT AT 40 COLOR 2,"BAG UNAVAILABLE" ELSE PRINT AT 40 COLOR 2,"JOURNAL UNAVAILABLE"
    ASM CALL say_text
    ASM DECLE $200 + 80, 7
    ASM STRING "OPEN AGAIN TO RETRY"
    ASM DECLE 0
    GOSUB back_prompt
list_error_wait:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU THEN RETURN
    IF input_code <> IN_BUTTON THEN GOTO list_error_wait
    RETURN
END

npc_screen: PROCEDURE
    #sale_pending = 0 : picked = 0
    #npc_query = 1
    #dialog_page = 0
    request_kind = TALK_NPC
fetch_dialog:
    target_x = #npc_col : target_y = #npc_row
    IF menu_key = MENU_EXIT THEN request_kind = LOAD_HOME
    GOSUB api_post
    #dialog_kind = 0
    IF fn_ok THEN
        IF request_kind = LOAD_HOME THEN GOSUB check_reload
        IF reply_len = 121 THEN
            #dialog_kind = PEEK(FN_RX) AND 255
            FOR cell = 0 TO 119
                key_char = PEEK(FN_RX + 1 + cell) AND 255
                IF key_char < 32 OR key_char > 126 THEN #dialog_kind = 0
                IF key_char >= 97 AND key_char <= 122 THEN key_char = key_char - 32
                #dialog_text(cell) = key_char
            NEXT cell
        END IF
        GOSUB api_close
    END IF
    ' The trip Home: the teleport's shimmer plays before the inn loads.
    IF reload_area = 1 AND request_kind = LOAD_HOME THEN GOSUB hearth_jingle
    IF reload_area THEN RETURN
    ' A lost confirmation may already have moved us. Read the saved area.
    IF request_kind = LOAD_HOME AND #npc_query = 2 AND #dialog_kind = 0 THEN reload_area = 1 : GOSUB hearth_jingle : RETURN
    SPRITE 0,0
    ' A page joined to the one above (dialog_join) keeps the screen; any
    ' other reply starts a clean one.
    IF dialog_join AND (#dialog_kind = 65 OR #dialog_kind = 77) THEN dialog_join = 3 ELSE dialog_join = 0 : CLS
    #dialog_pick = 0
    IF request_kind = TALK_NPC AND #npc_query >= 2 THEN
        POKE $7FFF,$7A52 : page_now = 2
        GOSUB sale_dialog
        POKE $7FFF,$7A51 : page_now = 0
        IF reload_area OR #sale_action = IN_CLOSE_MENU THEN RETURN
        IF #sale_action THEN
            #sale_pending = 1 : request_kind = #sale_action : GOTO fetch_dialog
        END IF

    END IF
    ' The coins of a completed sale.
    ' A quest accepted plays the hero's jingle; a quest finished, the triumph.
    IF request_kind = ACCEPT_QUEST AND #sale_pending = 0 AND fn_ok THEN #jingle_t = 0 : #jingle = 3
    IF request_kind = TALK_NPC AND (#dialog_kind = 65 OR #dialog_kind = 77) THEN GOSUB quest_done_check
    ' After the coins, straight back to the SELL list with the new counts.
    IF request_kind = ACCEPT_QUEST AND #sale_pending AND #dialog_kind = 65 THEN GOSUB coin_jingle : FOR #pk = 0 TO 11 : #quest_choice(#pk) = sale_back(#pk) : NEXT #pk : IF #quest_choice(0) THEN #npc_query = 2 : picked = 1 : request_kind = TALK_NPC : GOTO fetch_dialog
    IF #dialog_kind = 67 THEN
        GOSUB quest_picker
        IF #npc_query = 0 OR reload_area THEN RETURN
        picked = 1 : request_kind = TALK_NPC : GOTO fetch_dialog
    END IF
    IF #npc_query = 1 THEN #npc_query = 0
    IF #dialog_kind = 79 OR #dialog_kind = 65 OR #dialog_kind = 77 THEN
        FOR cell = 0 TO 79
            text_pos = cell
            IF cell >= 20 THEN text_pos = cell + 40 + dialog_join * 20
            key_char = #dialog_text(cell) : text_color = 7
            IF cell < 20 THEN text_color = 6
            IF cell >= 20 OR dialog_join = 0 THEN GOSUB print_char
        NEXT cell
        ' A page that ends in a blank line (a quest's finishing words, padded
        ' before the reward) is joined by the next page below it on the same
        ' screen, so the reward shows under the words. A next page that
        ' offers choices gets its own screen.
        IF #dialog_kind = 77 AND dialog_join = 0 AND #dialog_text(60) = 32 AND #dialog_text(79) = 32 THEN
            dialog_join = 1 : #dialog_page = #dialog_page + 1 : GOTO fetch_dialog
        END IF
        dialog_join = 0
        IF #dialog_kind = 79 THEN
            picked = 0 : GOSUB draw_choices
        ELSEIF #dialog_kind = 77 THEN
        ELSE
            GOSUB back_prompt
        END IF
    ELSE
        ASM CALL say_text
        ASM DECLE $200 + 60, 2
        ASM STRING "DIALOGUE UNAVAILABLE"
        ASM DECLE 0
        ASM CALL say_text
        ASM DECLE $200 + 100, 7
        ASM STRING "SPEAK AGAIN TO RETRY"
        ASM DECLE 0
        GOSUB back_prompt
    END IF
    #menu_release = 1 : idle_frames = 0
dialog_wait:
    GOSUB modal_input
    IF reload_area OR input_code = IN_CLOSE_MENU OR CONT.KEY = KEY_CLEAR THEN RETURN
    IF #dialog_kind = 79 THEN
        IF input_code = IN_UP THEN #dialog_pick = 0 : GOSUB draw_choices
        IF input_code = IN_DOWN THEN #dialog_pick = 1 : GOSUB draw_choices
    END IF
    IF input_code = IN_BUTTON THEN
        IF #dialog_kind = 77 THEN picked = 0 : #dialog_page = #dialog_page + 1 : request_kind = TALK_NPC : GOTO fetch_dialog
        ' A reply to a choice from the menu (I AM LOST, no new moves yet)
        ' goes back to the menu.
        IF #dialog_kind = 65 AND picked THEN picked = 0 : #npc_query = 1 : #dialog_page = 0 : request_kind = TALK_NPC : GOTO fetch_dialog
        IF #dialog_kind <> 79 OR #dialog_pick THEN RETURN
        ' The answer to an accept (a quest taken, a move learned) closes with
        ' one press, not back to the NPC's menu.
        picked = 0 : #dialog_page = 0 : request_kind = ACCEPT_QUEST : GOTO fetch_dialog
    END IF
    GOTO dialog_wait
END

modal_input: PROCEDURE
    GOSUB read_input
    IF #menu_release THEN
        ' The debounced key lags release by a few frames; wait for it too.
        IF CONT1 = 0 AND CONT2 = 0 AND CONT.KEY = KEY_NONE THEN #menu_release = 0
        input_code = 0
    ELSEIF menu_key = MENU_BAG OR menu_key = MENU_EXIT OR menu_key = MENU_STATS OR menu_key = MENU_JOURNAL OR menu_key = MENU_MAP THEN
        GOSUB read_map_keys
        IF (#held_menu OR (#shoot_dir AND input_code <> IN_BUTTON) OR #pad_quiet) AND #pad_key <> KEY_ENTER THEN input_code = 0
        IF #held_menu = menu_key THEN #menu_release = 1 : input_code = IN_CLOSE_MENU
    END IF
    idle_frames = idle_frames + 1
    IF idle_frames >= 100 THEN
        ' Keep presence alive without drawing a roster over the dialogue.
        request_kind = POLL_ROOM
        GOSUB api_post
        IF fn_ok THEN
            GOSUB check_reload
            GOSUB api_close
        END IF
        idle_frames = 0
    END IF
    RETURN
END

draw_choices: PROCEDURE
    FOR cell = 80 TO 119
        text_pos = cell + 80
        text_color = 7
        IF (cell - 80) / 20 = #dialog_pick THEN text_color = 6
        key_char = #dialog_text(cell) : GOSUB print_char
    NEXT cell
    RETURN
END


' Prints ASCII key_char at text_pos in text_color; unprintable bytes show as "?".
print_char: PROCEDURE
    IF key_char < 32 OR key_char > 126 THEN key_char = 63
    #card = (key_char - 32) * 8 + text_color
    PRINT AT text_pos,#card
    RETURN
END

print_name: PROCEDURE
    FOR fn_i = 0 TO 7
        key_char = #char_name(fn_i)
        GOSUB print_char
        text_pos = text_pos + 1
    NEXT fn_i
    RETURN
END

' Prints the 7-character label for option_value of option_row at text_pos.
print_option: PROCEDURE
    IF option_row = 1 THEN
        IF option_value = 0 THEN PRINT AT text_pos COLOR 7,"MALE   " ELSE PRINT AT text_pos COLOR 7,"FEMALE "
    ELSEIF option_row = 2 THEN
        IF option_value = 0 THEN PRINT AT text_pos COLOR 7,"HUMAN  "
        IF option_value = 1 THEN PRINT AT text_pos COLOR 7,"DWARF  "
        IF option_value = 2 THEN PRINT AT text_pos COLOR 7,"ELF    "
    ELSEIF option_row = 3 THEN
        IF option_value = 0 THEN PRINT AT text_pos COLOR 7,"WARRIOR"
        IF option_value = 1 THEN PRINT AT text_pos COLOR 7,"PRIEST "
        IF option_value = 2 THEN PRINT AT text_pos COLOR 7,"MAGE   "
        PRINT AT text_pos + 8,CLASS_CARD + option_value * 16 + 6
    ELSE
        IF option_value = 0 THEN PRINT AT text_pos COLOR 7,"TOUGH  "
        IF option_value = 1 THEN PRINT AT text_pos COLOR 7,"QUICK  "
        IF option_value = 2 THEN PRINT AT text_pos COLOR 7,"WISE   "
    END IF
    RETURN
END

append_sale_quantity: PROCEDURE
    ' Advertise the picker on talk only. Query 3 sends the exact count
    ' for both review and acceptance, retaining the original stack key.
    IF #npc_query <> 3 AND request_kind <> TALK_NPC THEN RETURN
    FOR fn_i = 0 TO 4
        POKE FN_TX + fn_payload,sale_query(fn_i) : fn_payload = fn_payload + 1
    NEXT fn_i
    IF #npc_query <> 3 THEN POKE FN_TX + fn_payload,48 : fn_payload = fn_payload + 1 : RETURN
    FOR fn_i = #sale_first TO 18
        POKE FN_TX + fn_payload,#sale_digits(fn_i) : fn_payload = fn_payload + 1
    NEXT fn_i
    RETURN
END
sale_query:
    DATA 38,113,116,121,61   ' &qty=

' ---- FujiNet: AppKeys ------------------------------------------------------

' Reads the master list address (AppKey 2, written by the launcher) into origin.
load_master: PROCEDURE
    key_id = SERVER_KEY
    GOSUB read_key
    IF fn_ok = 0 THEN RETURN
    origin_len = key_len
    IF origin_len = 0 THEN
        origin_len = 21
        FOR fn_i = 0 TO origin_len - 1
            #origin(fn_i) = default_server(fn_i)
        NEXT fn_i
    ELSE
        FOR fn_i = 0 TO origin_len - 1
            #origin(fn_i) = PEEK(FN_RX + 2 + fn_i) AND 255
        NEXT fn_i
    END IF
    GOSUB close_key
    RETURN
END

' Loads the credential in AppKey key_id, registering with the realm if absent.
load_credential: PROCEDURE
    profile_ready = 0
    GOSUB read_key
    IF fn_ok = 0 THEN RETURN
    registering = 0
    IF key_len = 0 THEN
        registering = 1
    ELSE
        IF key_len <> TOKEN_LEN THEN RETURN
        FOR fn_i = 0 TO TOKEN_LEN - 1
            #credential(fn_i) = PEEK(FN_RX + 2 + fn_i) AND 255
        NEXT fn_i
    END IF
    GOSUB close_key
    IF fn_ok = 0 THEN RETURN
    IF registering THEN
        request_kind = REGISTER_PLAYER
        GOSUB api_post
        IF fn_ok = 0 THEN RETURN
        IF reply_len <> TOKEN_LEN THEN GOTO invalid_token_reply
        FOR fn_i = 0 TO TOKEN_LEN - 1
            #credential(fn_i) = PEEK(FN_RX + fn_i) AND 255
        NEXT fn_i
        GOSUB api_close
    END IF

    FOR fn_i = 0 TO TOKEN_LEN - 1
        key_char = #credential(fn_i)
        IF key_char < 48 OR key_char > 102 THEN RETURN
        IF key_char > 57 AND key_char < 97 THEN RETURN
    NEXT fn_i
    IF registering THEN
        key_mode = 1
        GOSUB open_key
        IF fn_ok = 0 THEN RETURN
        FOR fn_i = 0 TO TOKEN_LEN - 1
            POKE (FN_TX + fn_i),#credential(fn_i)
        NEXT fn_i
        fn_cmd = $DE : fn_payload = TOKEN_LEN
        GOSUB fuji_call
        IF fn_ok = 0 THEN RETURN
        GOSUB close_key
        GOSUB read_key
        IF fn_ok = 0 OR key_len <> TOKEN_LEN THEN RETURN
        FOR fn_i = 0 TO TOKEN_LEN - 1
            IF (PEEK(FN_RX + 2 + fn_i) AND 255) <> #credential(fn_i) THEN RETURN
        NEXT fn_i
        GOSUB close_key
        registering = 0
    END IF

    profile_ready = 1
    RETURN
invalid_token_reply:
    GOSUB api_close
    RETURN
END

' The RS232 FujiNet READ reply includes a two-byte length before the data.
read_key: PROCEDURE
    key_len = 0 : key_mode = 0
    GOSUB open_key
    IF fn_ok = 0 THEN RETURN
    fn_cmd = $DD : fn_payload = 0
    GOSUB fuji_call
    IF fn_ok = 0 THEN RETURN
    key_len = PEEK(FN_RX) AND 255
    IF key_len > 64 OR (PEEK(FN_RX + 1) AND 255) <> 0 THEN fn_ok = 0
    IF (PEEK(FN_RX_LO) AND 255) <> key_len + 2 THEN fn_ok = 0
    IF (PEEK(FN_RX_HI) AND 255) <> 0 THEN fn_ok = 0
    RETURN
END

open_key: PROCEDURE
    ' Creator $494D, app 1; key_id selects the slot.
    POKE FN_TX,$4D : POKE (FN_TX + 1),$49 : POKE (FN_TX + 2),1
    POKE (FN_TX + 3),key_id : POKE (FN_TX + 4),key_mode : POKE (FN_TX + 5),0
    fn_dev = $70 : fn_cmd = $DC : fn_nparams = 0 : fn_payload = 6
    GOSUB fuji_call
    RETURN
END

close_key: PROCEDURE
    fn_dev = $70 : fn_cmd = $DB : fn_nparams = 0 : fn_payload = 0
    GOSUB fuji_call
    RETURN
END

' ---- FujiNet: HTTP POST ----------------------------------------------------

' Append /ddd for one coordinate. The protected POST body stays the raw token.
append_coord: PROCEDURE
    POKE (FN_TX + fn_payload),47
    POKE (FN_TX + fn_payload + 1),48 + url_coord / 100
    POKE (FN_TX + fn_payload + 2),48 + (url_coord / 10) % 10
    POKE (FN_TX + fn_payload + 3),48 + url_coord % 10
    fn_payload = fn_payload + 4
    RETURN
END

' Append /d for one creation choice.
' On success leave the reply in FN_RX until the caller has consumed it.
api_post_raw: PROCEDURE
    #ping_last = #ping_acc : #ping_acc = 0  ' frames the last exchange took
    POKE FN_TX,78 : POKE (FN_TX + 1),58
    FOR fn_i = 0 TO origin_len - 1
        POKE (FN_TX + 2 + fn_i),#origin(fn_i)
    NEXT fn_i
    fn_payload = origin_len + 2
    POKE FN_TX + fn_payload,47 : POKE FN_TX + fn_payload + 1,118  ' /v1/
    POKE FN_TX + fn_payload + 2,49 : POKE FN_TX + fn_payload + 3,47
    fn_payload = fn_payload + 4
    #path_offset = path_start(request_kind)
    FOR fn_i = 0 TO path_len(request_kind) - 1
        POKE (FN_TX + fn_payload + fn_i),path_text(#path_offset + fn_i)
    NEXT fn_i
    fn_payload = fn_payload + path_len(request_kind)
    IF request_kind = LOAD_DISCOVERY THEN GOSUB append_discovery
    IF request_kind = POLL_ROOM OR request_kind = MOVE_IN_ROOM OR request_kind = PREVIEW_GATE OR request_kind = CROSS_GATE OR (request_kind >= LOAD_FIGURES AND request_kind <= ACCEPT_QUEST) OR request_kind = LOAD_SIGNS THEN
        url_coord = area_id : GOSUB append_coord
    END IF
    IF request_kind = MOVE_IN_ROOM OR request_kind = PREVIEW_GATE OR request_kind = CROSS_GATE OR request_kind = TALK_NPC OR request_kind = ACCEPT_QUEST THEN
        url_coord = target_x : GOSUB append_coord
        url_coord = target_y : GOSUB append_coord
        IF request_kind = TALK_NPC THEN url_coord = #dialog_page : GOSUB append_coord
        IF request_kind = TALK_NPC OR request_kind = ACCEPT_QUEST THEN GOSUB append_npc_query
        IF request_kind = CROSS_GATE THEN url_coord = pending_area : GOSUB append_coord
    ELSEIF request_kind = LOAD_HOME THEN
        url_coord = area_id : GOSUB append_coord
        GOSUB append_npc_query
        POKE FN_TX + fn_payload,38 : fn_payload = fn_payload + 1
        GOSUB append_hero_query
    ELSEIF request_kind = LOAD_SAY OR request_kind = LOAD_PARTY THEN
        url_coord = #chat_arg : GOSUB append_choice
    ELSEIF request_kind = LOAD_SCREEN THEN
        url_coord = #scr_id : GOSUB append_number
        url_coord = #scr_page : GOSUB append_number
        url_coord = #scr_sel : GOSUB append_number
    ELSEIF request_kind = LOAD_SHEET THEN
        url_coord = #sheet_page : GOSUB append_choice
        FOR fn_i = 0 TO 4
            POKE FN_TX + fn_payload, xp_query(fn_i)
            fn_payload = fn_payload + 1
        NEXT fn_i
    ELSEIF request_kind >= LIST_QUESTS AND request_kind <= DISCARD_ITEM THEN
        IF request_kind <> LIST_QUESTS AND request_kind <> LIST_ITEMS THEN
            POKE FN_TX + fn_payload,47
            fn_payload = fn_payload + 1
            FOR fn_i = 0 TO 9
                POKE FN_TX + fn_payload,#entry_handle(fn_i)
                fn_payload = fn_payload + 1
            NEXT fn_i
        END IF
        IF request_kind = REVIEW_QUEST OR request_kind = LIST_QUESTS OR request_kind = LIST_ITEMS THEN
            IF request_kind = REVIEW_QUEST THEN #page_number = #review_page ELSE #page_number = #list_page
            POKE FN_TX + fn_payload,47
            FOR fn_i = 0 TO 4
                POKE FN_TX + fn_payload + 1 + fn_i,48 + (#page_number / page_divisor(fn_i)) % 10
            NEXT fn_i
            fn_payload = fn_payload + 6
            IF request_kind = LIST_ITEMS THEN
                FOR fn_i = 0 TO 8
                    POKE FN_TX + fn_payload,rarity_query(fn_i)
                    fn_payload = fn_payload + 1
                NEXT fn_i
            END IF
        END IF
    ELSEIF request_kind = REALM_ORIGIN THEN
        url_coord = realm_id / 10 : GOSUB append_choice
        POKE (FN_TX + fn_payload),48 + realm_id % 10
        fn_payload = fn_payload + 1
    ELSEIF request_kind = ENTER_CHARACTER OR request_kind = DELETE_CHARACTER THEN
        GOSUB append_hero_path
    ELSEIF request_kind = CREATE_CHARACTER THEN
        url_coord = gender : GOSUB append_choice
        url_coord = race : GOSUB append_choice
        url_coord = hero_cls : GOSUB append_choice
        url_coord = spec : GOSUB append_choice
        POKE (FN_TX + fn_payload),47
        fn_payload = fn_payload + 1
        FOR fn_i = 0 TO name_len - 1
            POKE (FN_TX + fn_payload + fn_i),#char_name(fn_i)
        NEXT fn_i
        fn_payload = fn_payload + name_len
    END IF
    IF request_kind = POLL_ROOM OR request_kind = MOVE_IN_ROOM THEN GOSUB append_fight
    IF request_kind = PREVIEW_GATE OR request_kind = CROSS_GATE THEN
        POKE FN_TX + fn_payload,63 : fn_payload = fn_payload + 1
        IF edge_dir AND gate_here = 0 THEN
            ' e=N/S/W/E: leaving by an open edge from the hero's own card.
            POKE FN_TX + fn_payload,101 : POKE FN_TX + fn_payload + 1,61
            POKE FN_TX + fn_payload + 2,edge_letters(edge_dir - 1) : POKE FN_TX + fn_payload + 3,38
            fn_payload = fn_payload + 4
        END IF
        GOSUB append_hero_query
    END IF
    fn_dev = $71 : fn_cmd = $4F : fn_nparams = 2
    fn_p0 = 13 : fn_p1 = 0
    GOSUB fuji_call
    IF fn_ok = 0 THEN RETURN
    fn_cmd = $4D : fn_nparams = 2 : fn_payload = 0
    fn_p0 = 0 : fn_p1 = 4
    GOSUB fuji_call
    IF fn_ok = 0 THEN GOTO post_failed
    IF request_kind = REGISTER_PLAYER OR request_kind = LIST_REALMS OR request_kind = REALM_ORIGIN THEN
        ' Public routes. The PC FujiNet HTTP client requires a nonempty POST body.
        POKE FN_TX,49 : fn_payload = 1
    ELSE
        FOR fn_i = 0 TO TOKEN_LEN - 1
            POKE (FN_TX + fn_i),#credential(fn_i)
        NEXT fn_i
        fn_payload = TOKEN_LEN
    END IF
    fn_cmd = $57 : fn_nparams = 1 : fn_p0 = fn_payload
    GOSUB fuji_call
    IF fn_ok = 0 THEN GOTO post_failed
    fn_cmd = $4D : fn_nparams = 2 : fn_payload = 0
    fn_p0 = 0 : fn_p1 = 0
    GOSUB fuji_call
    IF fn_ok = 0 THEN GOTO post_failed
    FOR fn_attempt = 1 TO 12
        fn_cmd = $53 : fn_nparams = 2 : fn_payload = 0
        fn_p0 = 0 : fn_p1 = 0
        GOSUB fuji_call
        IF fn_ok = 0 THEN GOTO post_failed
        IF (PEEK(FN_RX_LO) AND 255) < 4 THEN GOTO post_failed
        IF (PEEK(FN_RX + 3) AND 255) <> 1 THEN GOTO post_failed
        IF (PEEK(FN_RX + 1) AND 255) <> 0 THEN GOTO post_failed
        reply_len = PEEK(FN_RX) AND 255
        IF reply_len > MAX_REPLY THEN GOTO post_failed
        IF reply_len > 0 THEN GOTO post_read
        GOSUB room_frame
    NEXT fn_attempt
post_failed:
    GOSUB api_close
    fn_ok = 0
    RETURN
post_read:
    fn_cmd = $52 : fn_nparams = 1 : fn_payload = 0
    fn_p0 = reply_len
    GOSUB fuji_call
    IF fn_ok = 0 THEN GOTO post_failed
    IF (PEEK(FN_RX_HI) AND 255) <> 0 THEN GOTO post_failed
    IF (PEEK(FN_RX_LO) AND 255) <> reply_len THEN GOTO post_failed
    RETURN
END

fuji_call: PROCEDURE
    fn_ok = 0
    POKE (FN_DEVICE),fn_dev
    POKE (FN_COMMAND),fn_cmd
    POKE (FN_PARAM_COUNT),fn_nparams
    POKE (FN_TX_LO),fn_payload
    POKE (FN_TX_HI),0
    IF fn_nparams > 0 THEN
        IF fn_cmd = $52 OR fn_cmd = $57 THEN
            POKE (FN_PARAM_SIZE),2
            POKE (FN_PARAM_VALUE + 1),0
        ELSE
            POKE (FN_PARAM_SIZE),1
        END IF
        POKE (FN_PARAM_VALUE),fn_p0
    END IF
    IF fn_nparams = 2 THEN
        POKE (FN_PARAM_SIZE + 1),1
        POKE (FN_PARAM_VALUE + 4),fn_p1
    END IF
    fn_seq_byte = (PEEK(FN_ACKSEQ) AND 255) + 1
    IF fn_seq_byte = 0 THEN fn_seq_byte = 1
    POKE (FN_SEQ),fn_seq_byte
    #fn_frames = 0
    WHILE #fn_frames < 900
        IF ((PEEK(FN_ACKSEQ) AND 255) = fn_seq_byte) THEN GOTO fuji_answer
        GOSUB room_frame
        #fn_frames = #fn_frames + 1
    WEND
    RETURN
fuji_answer:
    #ping_acc = #ping_acc + #fn_frames
    IF ((PEEK(FN_REPLY_COMMAND) AND 255) = $06) AND ((PEEK(FN_ERROR) AND 255) = 0) THEN
        fn_ok = 1
    END IF
    RETURN
END

' ---- Data ------------------------------------------------------------------

' The character sheet borrows these patterns. The inn front uses the
' dummy (23), float and fish (36-38), three road caps (44-46) and broken
' dummy (58). The two open gate leaves (56-57) leave the courtyard on
' the first frame of the northbound slide.
map_patterns: PROCEDURE
    DEFINE 34,5,bolt_bitmap
    WAIT
    DEFINE 41,12,edge_bitmaps
    WAIT
    ' Figure 2 uses one shared card for both the map and live combat.
    ' Rats in the inn basement and the castle cellars (34-37), ghosts beyond.
    IF area_id >= 38 THEN
        DEFINE 25,1,ghost_bitmap
    ELSEIF area_id = BASEMENT OR area_id >= 34 THEN
        DEFINE 25,1,rat_bitmap
    ELSE
        DEFINE 25,1,wolf_bitmap
    END IF
    WAIT
    DEFINE 53,6,eyes_bitmap
    WAIT
    IF #inside_inn OR area_id = VILLAGE THEN
        ' Keep the runner on the way out, and the wolf eyes on the way
        ' into the village from the forest at night.
        IF area_id = COPPER_BELL THEN DEFINE 53,1,runner_trim : WAIT  ' basement rats keep their eyes
        DEFINE 59,4,inn_bitmaps
    ELSEIF area_id = GRAVEYARD THEN
        DEFINE 59,4,grave_bitmaps
    ELSEIF wild_room THEN
        DEFINE 59,2,harvest_bitmaps  ' the forest and the lake have no drawbridge
        WAIT
        DEFINE 61,2,tree_bitmaps  ' a swaying tree's two frames
    ELSE
        DEFINE 59,4,bridge_bitmaps
    END IF
    WAIT
    DEFINE 63,1,corpse_bitmap
    WAIT
    DEFINE 30,4,sign_bitmap  ' then the woodcutter and the bar starts (32-33)
    WAIT
    DEFINE 40,1,bar_empty
    WAIT
    IF #inside_inn THEN
        ' Both floors stay visible during the stair transition.
        DEFINE 43,6,cellar_bitmaps
        WAIT
    END IF
    IF #inn_exterior THEN
        DEFINE 23,1,porch_banner
        WAIT
        DEFINE 36,3,roof_tiles
        WAIT
        DEFINE 44,3,timber_tiles
        WAIT
        DEFINE 58,1,window_tile
        WAIT
        IF #door_pending = 0 THEN DEFINE 56,2,roof_ends : WAIT
    ELSEIF #old_inn_front THEN
        DEFINE 23,1,dummy_bitmap
        WAIT
    END IF
    RETURN
END

roof_tiles:
    DATA $0000,$0100,$0F03,$FF3F   ' Left pitch
    DATA $0000,$8000,$F0C0,$FFFC   ' Right pitch
    DATA $0000,$FF00,$FFFF,$FFFF   ' Ridge
timber_tiles:
    DATA $3C00,$FF18,$FFFF,$FFFF   ' Chimney
    DATA $FFF3,$FFFF,$FF3F,$FF00   ' Copper eaves
    DATA $C3FF,$BDE7,$E7BD,$FFC3   ' Timber cross
roof_ends:
    DATA $0301,$0F07,$3F1F,$FF7F
    DATA $C080,$F0E0,$FCF8,$FFFE
porch_banner:
    DATA $7E18,$7E7E,$7E7E,$4266
window_tile:
    DATA $6600,$6666,$6600,$0066

' Preserve the color stack boundaries on the rest of the row as the
' player's light moves. DIM_PLANE selects the original ink on black.
facade_field: PROCEDURE
    IF #light_row < 1 OR #light_row > 4 THEN RETURN
    IF #light_row = 1 AND #night = 0 THEN RETURN
    ' The roof stays in moonlight while the sign and windows glow.
    #shade = DIM_PLANE
    IF #night THEN IF #light_row <= 2 THEN #shade = FAR_DARK
    ASM MVI var_&FIELD_PTR,R4
    ASM MVII #array_&TOP_FIELD,R5
    ASM REPEAT 12
    ASM MVI@ R4,R0
    ASM MVO@ R0,R5
    ASM ENDR
    ASM MVI var_&SHADE,R0
    ASM REPEAT 5
    ASM MVO@ R0,R5
    ASM ENDR
    ASM ADDI #5,R4
    ASM REPEAT 3
    ASM MVI@ R4,R0
    ASM MVO@ R0,R5
    ASM ENDR
    IF #night THEN
        IF #light_row = 2 THEN
            #top_field(11) = FAR_DARK : #top_field(14) = DIM_PLANE : #top_field(17) = FAR_DARK
        ELSEIF #light_row = 3 THEN
            #top_field(11) = DIM_PLANE : #top_field(17) = DIM_PLANE
        END IF
    END IF
    #field_ptr = VARPTR #top_field(0)
    RETURN
END

' The village uses neither water nor fountain. Keep the planks and steps
' in those slots throughout the front-door slide, in either direction.
floor_patterns: PROCEDURE
    IF #inside_inn THEN
        DEFINE 18,2,inn_floor
        WAIT
        ' When leaving the village its other patterns remain in place
        ' until after the slide. The runner is already visible on entry.
        IF #old_inn_front AND #door_pending THEN DEFINE 53,1,runner_trim : WAIT
    ELSEIF area_id <> VILLAGE THEN
        DEFINE 18,2,water_tiles
        WAIT
    END IF
    RETURN
END

inn_card: PROCEDURE
    IF #ltile = 6 THEN
        IF ecell = 197 THEN #ecard = $0800 + 19 * 8 + 7  ' Stairs down
        RETURN
    END IF
    IF #ltile <> 2 THEN
        ' Stagger the joints by half a plank on alternate rows.
        ' Black plank lines on the orange floor.
        #ecard = $0800 + 51 * 8
        IF ((ecell + (ecell / 20) * 2) AND 3) = 0 THEN #ecard = $0800 + 18 * 8
        IF ecell = 29 THEN #ecard = $0800 + 50 * 8 + 6  ' Bell over the bar
        #col = ecell % 20
        IF #col = 9 AND ecell > 60 THEN #ecard = 0
        IF ecell >= 80 AND (#col = 8 OR #col = 10) THEN #ecard = $0800 + 53 * 8 + 2
        RETURN
    END IF
    GOSUB wall_card
    IF ecell < 20 OR ecell >= 180 OR #col = 0 OR #col = 19 THEN RETURN
    IF ecell < 40 THEN
        IF #west AND #east THEN #ecard = $0800 + 52 * 8 + 2  ' red tables
    ELSE
        #ecard = $0800 + 60 * 8 + 2
        IF #west = 0 THEN #ecard = $0800 + 59 * 8 + 2
        IF #east = 0 THEN #ecard = $0800 + 61 * 8 + 2
    END IF
    RETURN
END

runner_trim:
    DATA $1010,$4428,$2844,$1010
inn_floor:
    DATA $80FF,$80A0,$8080,$80A0   ' End of plank
    DATA $00FF,$007E,$007E,$003C   ' Descending treads
cellar_bitmaps:
    DATA $423C,$527E,$7E52,$3C42   ' Cask
    DATA $8EFE,$B29A,$C2E2,$00FE   ' Crate
    DATA $7EFF,$2424,$2424,$FF7E   ' Pier
    DATA $003C,$007E,$007E,$00FF   ' Ascending treads
    DATA $0000,$0018,$6000,$0000   ' Chipped stone
    DATA $3810,$7C34,$387C,$1010   ' Sconce
fire_frames:
    DATA $0800,$2C0A,$767E,$7E3C
    DATA $0400,$0C00,$3E5C,$7E3C
    DATA $0000,$5420,$6E78,$7E3C
    DATA $1000,$3850,$7A3A,$7E3C
    DATA $2010,$3420,$6E76,$7E3C
    DATA $2000,$1444,$2E3C,$7E3C
    DATA $0000,$0800,$761C,$7E3C
    DATA $0200,$0C28,$763E,$7E3C






' Keep roster, vitals and wolves in a single FujiNet exchange.

    ' Keep graphics and URL data in the standard static $F000 cartridge window.

clear_bottom_notice: PROCEDURE
    IF #notice_at = 0 THEN RETURN
    #clear_from = #notice_at - 20 : #notice_at = 0
    FOR ecell = #clear_from TO #msg_last : GOSUB draw_cell : NEXT ecell
    RETURN
END

drop_notices: PROCEDURE
    #notice_frames = 0 : #notice_at = 0 : #msg_count = 0
    RETURN
END

fishing_frame: PROCEDURE
    #shore_cell = ABSENT
    IF moving = 0 THEN
        #near_cell = me_row * 20 + me_col + fx_deltas(#facing - 1)
        IF #facing = IN_LEFT AND me_col = 0 THEN #near_cell = ABSENT
        IF #facing = IN_RIGHT AND me_col = 19 THEN #near_cell = ABSENT
        IF #near_cell < 220 THEN
            IF #area_tiles(#near_cell) = FISHING_TILE THEN #shore_cell = #near_cell
        END IF
    END IF
    IF #fish_cell <> ABSENT THEN
        IF #fish_frames THEN #fish_frames = #fish_frames - 1
        ecell = #fish_cell
        IF #fish_frames = 0 AND #shot = 0 THEN
            #fish_cell = ABSENT : #fish_feedback = 120 : SPRITE 7,0
            GOSUB draw_cell
        ELSEIF (#fish_frames AND 7) = 0 THEN
            GOSUB draw_cell
        END IF
    END IF
    #fish_label = 0
    IF #shore_cell <> ABSENT THEN #fish_label = 1
    IF #fish_feedback THEN
        #fish_feedback = #fish_feedback - 1
        IF #fish_result = 5 THEN #fish_label = 3 ELSE #fish_label = 4
    END IF
    IF #fish_label = 3 AND #menu_len = 62 THEN
        #fish_label = 5
        IF #fish_feedback < 55 AND #menu_text(1) = 49 THEN #fish_label = 6
    END IF
    IF #fish_cell <> ABSENT THEN #fish_label = 2
    IF #fish_label = #fish_message THEN RETURN
    ' Fishing news goes to the message stack at the lower left like every
    ' other message; the shore hint only when the hero first reaches the shore.
    #fish_old = #fish_message : #fish_message = #fish_label
    IF #fish_label = 0 THEN RETURN
    IF #fish_label = 2 THEN RETURN  ' the line is out: only the result is announced
    IF #fish_label = 1 AND #fish_old <> 0 THEN RETURN
    ' Reaching the shore: ask the realm whether the hero has trained first.
    IF #fish_label = 1 THEN shore_check = 1 : RETURN
    IF #fish_label = 5 THEN
        ' The catch: the species after its rarity digit.
        FOR #pk = 0 TO 19 : #notice_text(#pk) = 32 : NEXT #pk
        FOR #pk = 0 TO 18 : #notice_text(#pk) = #menu_text(23 + #pk) : NEXT #pk
        #notice_color = 6
    ELSE
        GOSUB fish_text
    END IF
    GOSUB push_notice
    RETURN
END


' Map cells of the party vitals, per member the six name letters (row 0 or
' 2) and under them its health and energy bars, two cards each.
party_at:
    DATA 0,1,2,3,4,5,20,21,22,23
    DATA 40,41,42,43,44,45,60,61,62,63
' Which party member (1 or 2) owns each map cell 0-63; 9 for none.
party_cells:
    DATA 1,1,1,1,1,1,9,9,9,9,9,9,9,9,9,9,9,9,9,9
    DATA 1,1,1,1,9,9,9,9,9,9,9,9,9,9,9,9,9,9,9,9
    DATA 2,2,2,2,2,2,9,9,9,9,9,9,9,9,9,9,9,9,9,9
    DATA 2,2,2,2

vital_inks:
    DATA 1,2,7,7

place_bolt: PROCEDURE
    ' Alternate two spark shapes in the stance's colors while moving pixel by
    ' pixel: shadow purple/blue, holy yellow/white, fire red/orange, ice
    ' white/cyan.
    #bolt_art = $0910 + bolt_inks((hero_cls * 2 + #stance) * 2)
    IF (#bolt_pixels AND 4) THEN #bolt_art = $0918 + bolt_inks((hero_cls * 2 + #stance) * 2 + 1)
    SPRITE 7,$0208 + #bolt_x,$0108 + #bolt_y + 8,#bolt_art
    RETURN
END

    ASM DATA_RETURN:

' Page 5 ($7A55): more code that needs no page-1 procedure, reached like
' page 4 through small unpaged calls that switch it in and back.
    ASM ORG $7000:5
' Bounded breadth-first search for an obstacle in both simple paths.
' parent is zero for unseen cells. Clear just the entries used by this search.
p5_find_detour: PROCEDURE
    #read_node = 0 : #write_node = 1 : #frontier(0) = #start_cell
    #parent(#start_cell) = #start_cell + 1
    WHILE #read_node < #write_node AND #parent(#new_cell) = 0
        #node = #frontier(#read_node) : #read_node = #read_node + 1
        #cx = #node % 20
        IF #cx > 0 THEN #neighbor = #node - 1 : GOSUB visit_neighbor
        IF #cx < 19 THEN #neighbor = #node + 1 : GOSUB visit_neighbor
        IF #node >= 20 THEN #neighbor = #node - 20 : GOSUB visit_neighbor
        IF #node < 200 THEN #neighbor = #node + 20 : GOSUB visit_neighbor
    WEND
    #length = 0
    IF #parent(#new_cell) THEN
        #node = #new_cell
        WHILE #node <> #start_cell AND #length < MAX_TRAIL
            #trail(#length) = #node : #length = #length + 1
            #node = #parent(#node) - 1
        WEND
        IF #node <> #start_cell THEN #length = 0
    END IF
    FOR #read_node = 0 TO #write_node - 1
        #parent(#frontier(#read_node)) = 0
    NEXT #read_node
    RETURN
END

p5_try_corner: PROCEDURE
    #cx = #gx : #cy = #gy : #length = 0
    WHILE #cx <> #sx OR #cy <> #sy
        #node = #cy * 20 + #cx
        IF #area_tiles(#node) > 1 THEN #length = 0 : RETURN
        #trail(#length) = #node : #length = #length + 1
        IF #cx = #sx OR (#vertical_first AND #cy <> #sy) THEN
            IF #cy < #sy THEN #cy = #cy + 1 ELSE #cy = #cy - 1
        ELSE
            IF #cx < #sx THEN #cx = #cx + 1 ELSE #cx = #cx - 1
        END IF
    WEND
    RETURN
END

' Prefer nearby movers. For equal distance keep an existing sprite, then slot order.
p5_choose_peer_sprites: PROCEDURE
    IF #peers_walking <= 6 THEN
        FOR #peer = 0 TO 14
            #wanted(#peer) = 1
        NEXT #peer
        RETURN
    END IF
    FOR #peer = 0 TO 14
        #wanted(#peer) = 0 : #priority(#peer) = 255
        IF #depth(#peer) THEN
            #priority(#peer) = (ABS((#feet(#peer) % 20) - me_col) + ABS((#feet(#peer) / 20) - me_row)) * 2
            IF #peer_mob(#peer) = 0 THEN #priority(#peer) = #priority(#peer) + 1
        END IF
    NEXT #peer
    FOR #rank = 1 TO 6
        #best = 255
        FOR #peer = 0 TO 14
            IF #priority(#peer) < #best THEN #best = #priority(#peer) : #pick = #peer
        NEXT #peer
        #wanted(#pick) = 1 : #priority(#pick) = 255
    NEXT #rank
    RETURN
END

' The loading moth's wing beat: card 39 swaps between its two frames every
' four frames (room_frame has just waited, so no other DEFINE is pending).
p5_moth_wings: PROCEDURE
    IF (#moth_t AND 7) = 0 THEN DEFINE 39,1,moth_vine_bitmaps
    IF (#moth_t AND 7) = 4 THEN DEFINE 39,1,moth_raised
    RETURN
END

' The greeting's sound goes out through voice_feed ($C040), which plays it
' the way the Intellivoice expects (as IntyBASIC's IV_ISR does).

' Speak through the Intellivoice, if one is plugged in: when the hero comes
' to stand beside an NPC, that NPC says its greeting once (until the hero
' greets someone else or changes rooms). Each NPC keeps one of five
' greetings by where it stands. The allophones go to the SP0256 one at a
' time whenever it asks for the next (bit 15 of $0080).
p5_greet_frame: PROCEDURE
    IF voice_state = 0 THEN
        POKE $0081,$0400
        IF PEEK($0081) AND $4000 THEN voice_state = 2 ELSE voice_state = 1
    END IF
    IF #voice_at THEN v_back = 5 : GOSUB voice_feed : RETURN
    v_last = FRAME
    #gcell = me_row * 20 + me_col
    IF #gcell = #greet_seen THEN RETURN
    #greet_seen = #gcell
    #gnpc = ABSENT
    IF me_col < 19 THEN IF #area_tiles(#gcell + 1) = NPC_TILE THEN #gnpc = #gcell + 1
    IF me_col > 0 THEN IF #area_tiles(#gcell - 1) = NPC_TILE THEN #gnpc = #gcell - 1
    IF me_row < 10 THEN IF #area_tiles(#gcell + 20) = NPC_TILE THEN #gnpc = #gcell + 20
    IF me_row > 0 THEN IF #area_tiles(#gcell - 20) = NPC_TILE THEN #gnpc = #gcell - 20
    IF #gnpc = ABSENT THEN RETURN
    ' Each NPC greets once per visit to the room (greet_done, cleared in
    ' reset_world when the room changes), so a quest screen or stepping
    ' away and back doesn't repeat it.
    FOR greet_i = 0 TO 5
        IF greet_done(greet_i) = #gnpc THEN RETURN
    NEXT greet_i
    greet_done(greet_next) = #gnpc : greet_next = greet_next + 1 : IF greet_next >= 6 THEN greet_next = 0
    ' An NPC with its own natural voice (client/voices) says its own line;
    ' the rest keep one of five allophone greetings by where they stand.
    FOR greet_i = 0 TO NPC_VOICES - 1
        IF npc_voice_at(greet_i) = area_id * 256 + #gnpc THEN
            FOR #gcell = 0 TO 19 : #notice_text(#gcell) = npc_voice_words(greet_i * 20 + #gcell) : NEXT #gcell
            greet_say = 1
            IF voice_state = 1 THEN
                POKE $0081,$0400  ' a clean FIFO for the clip
                #v_ptr = npc_voice_addr(greet_i) : #v_len = npc_voice_len(greet_i)
                v_page = npc_voice_page(greet_i) : v_need = 1 : #voice_at = 1
            END IF
            RETURN
        END IF
    NEXT greet_i
    greet_i = #gnpc % 5
    FOR #gcell = 0 TO 19 : #notice_text(#gcell) = greet_words(greet_i * 20 + #gcell) : NEXT #gcell
    greet_say = 1
    IF voice_state = 1 THEN #voice_at = greet_start(greet_i) + 1 : v_page = 5
    RETURN
END

' NPC greetings for the Intellivoice. HELLO THERE: HH1 EH LL OW PA3 DH1 EH XR PA4; WELL MET: WW EH EH LL PA2 MM EH EH PA2 TT2 PA4; GREETINGS: GG1 RR1 IY IY PA2 TT2 IH NG ZZ PA4; HAIL TRAVELER: HH1 EY LL PA3 TT2 RR1 AE AE VV AX LL ER1 PA4; WELCOME: WW EH EH EL PA2 KK1 AX AX MM PA4.
' Each greeting's words for the messages, 20 characters each.
greet_words:
    DATA 34,72,69,76,76,79,32,84,72,69,82,69,33,34,32,32,32,32,32,32  ' HELLO THERE!
    DATA 34,87,69,76,76,32,77,69,84,33,34,32,32,32,32,32,32,32,32,32  ' WELL MET!
    DATA 34,71,82,69,69,84,73,78,71,83,33,34,32,32,32,32,32,32,32,32  ' GREETINGS!
    DATA 34,72,65,73,76,44,32,84,82,65,86,69,76,69,82,33,34,32,32,32  ' HAIL, TRAVELER!
    DATA 34,87,69,76,67,79,77,69,33,34,32,32,32,32,32,32,32,32,32,32  ' WELCOME!
' greet_sounds lists entries of greet_allo, 255 ends a greeting.
greet_start:
    DATA 0,10,22,33,47
greet_sounds:
    DATA 0,1,2,3,4,5,1,6,7,255,8,1,1,2,9,10,1,1,9,11,7,255,12,13,14,14,9,11,15,16,17,7,255,0,18,2,4,11,13,19,19,20,21,2,22,7,255,8,1,1,23,9,24,21,21,10,7,255
' The allophones' speech data, fed to the Intellivoice's FIFO; each starts
' with its length. Copied from IntyBASIC's library (SP0256-AL2 set):
' The allophone data below was extracted from the SP0256-AL2 ROM image.
' The SP0256-AL2 allophones are NOT in the public domain, nor are they
' placed under the GNU General Public License. Microchip, Inc. retains the
' copyright to the data and algorithms contained in the SP0256-AL2. This
' speech data is distributed with explicit permission from Microchip, Inc.
' All such redistributions must retain this notice of copyright.
' See http://spatula-city.org/~im14u2c/sp0256-al2/ for details.
    INCLUDE "npc_voice_table.bas"
greet_allo:
    ASM DECLE al_HH1,al_EH,al_LL,al_OW,al_PA3,al_DH1,al_XR2,al_PA4
    ASM DECLE al_WW,al_PA2,al_MM,al_TT2,al_GG1,al_RR1,al_IY,al_IH
    ASM DECLE al_NG1,al_ZZ,al_EY,al_AE1,al_VV,al_AX,al_ER1,al_EL
    ASM DECLE al_KK1
    ASM al_HH1: DECLE 20
    ASM DECLE $0218,$01C9,$0000,$0095,$0127,$0060,$01D6,$0213
    ASM DECLE $0002,$01AE,$033E,$01A0,$03C4,$0122,$0001,$0218
    ASM DECLE $01E4,$03FD,$0019,$0000
    ASM al_EH: DECLE 11
    ASM DECLE $0218,$02CD,$016F,$0105,$014B,$0224,$02CF,$0274
    ASM DECLE $014C,$0005,$0000
    ASM al_LL: DECLE 16
    ASM DECLE $0318,$038C,$016D,$029E,$0333,$0260,$0221,$0294
    ASM DECLE $01C4,$0299,$025A,$00E6,$014C,$012C,$0031,$0000
    ASM al_OW: DECLE 21
    ASM DECLE $0310,$034C,$016E,$02AE,$03B1,$00CF,$0304,$0192
    ASM DECLE $018A,$022B,$0041,$0277,$015B,$0395,$03D1,$0082
    ASM DECLE $03CE,$00B6,$03BB,$02DA,$0000
    ASM al_PA3: DECLE 2
    ASM DECLE $00F7,$0000
    ASM al_DH1: DECLE 19
    ASM DECLE $0018,$034F,$016D,$030B,$0306,$0363,$017E,$006A
    ASM DECLE $0164,$019E,$01DA,$00CB,$00E8,$027A,$03E8,$01D7
    ASM DECLE $0173,$00A1,$0000
    ASM al_XR2: DECLE 43
    ASM DECLE $0318,$034C,$016E,$02A6,$03BB,$002F,$0290,$008E
    ASM DECLE $004B,$0392,$01DA,$024B,$013A,$01DA,$012F,$00B5
    ASM DECLE $02E5,$0297,$02DC,$0372,$014B,$016D,$0377,$00E7
    ASM DECLE $0376,$038A,$01CE,$026B,$02FA,$01AA,$011E,$0071
    ASM DECLE $00D5,$0297,$02BC,$02EA,$01C7,$02D7,$0135,$0155
    ASM DECLE $01DD,$0007,$0000
    ASM al_PA4: DECLE 2
    ASM DECLE $00FF,$0000
    ASM al_WW: DECLE 28
    ASM DECLE $0118,$034D,$016C,$00FA,$02C7,$0072,$03CC,$0109
    ASM DECLE $000B,$01AD,$019E,$016B,$0130,$0278,$01F8,$0314
    ASM DECLE $017E,$029E,$014D,$016D,$0205,$0147,$02E2,$001A
    ASM DECLE $010A,$026E,$0004,$0000
    ASM al_PA2: DECLE 2
    ASM DECLE $00F4,$0000
    ASM al_MM: DECLE 16
    ASM DECLE $0210,$034D,$016D,$03F5,$00B0,$002E,$0220,$0290
    ASM DECLE $03CE,$02B6,$03AA,$00F3,$00CF,$015D,$016E,$0000
    ASM al_TT2: DECLE 19
    ASM DECLE $00F5,$00C6,$01D2,$0100,$0335,$00E9,$0042,$027A
    ASM DECLE $02A4,$0000,$0062,$01D1,$014C,$03EA,$02EC,$01E0
    ASM DECLE $0007,$03A7,$0000
    ASM al_GG1: DECLE 17
    ASM DECLE $00F4,$00C6,$00C2,$0200,$0015,$03FE,$0283,$01FD
    ASM DECLE $01E6,$00B7,$030A,$0364,$0331,$017F,$033D,$0215
    ASM DECLE $0002
    ASM al_RR1: DECLE 24
    ASM DECLE $0118,$01CD,$016C,$029E,$0171,$038E,$01E0,$0190
    ASM DECLE $0245,$0299,$01AA,$02E2,$01C7,$02DE,$0125,$00B5
    ASM DECLE $02C5,$028F,$024E,$035E,$01CB,$02EC,$0005,$0000
    ASM al_IY: DECLE 48
    ASM DECLE $0318,$02CC,$016F,$0008,$030B,$01C3,$0330,$0178
    ASM DECLE $002B,$019D,$01F6,$018B,$01E1,$0010,$020D,$0358
    ASM DECLE $015F,$02A4,$02CC,$016F,$0109,$030B,$0193,$0320
    ASM DECLE $017A,$034C,$009C,$0017,$0001,$0200,$03C1,$0020
    ASM DECLE $00A7,$001D,$0001,$0104,$003D,$0040,$01A7,$01CA
    ASM DECLE $018B,$0160,$0078,$01F6,$0343,$01C7,$0090,$0000
    ASM al_IH: DECLE 11
    ASM DECLE $0118,$02CD,$016F,$0205,$0144,$02C3,$00FE,$031A
    ASM DECLE $000D,$0005,$0000
    ASM al_NG1: DECLE 19
    ASM DECLE $0118,$03CD,$016E,$00DC,$032F,$01BF,$01E0,$0116
    ASM DECLE $02AB,$029A,$0358,$01DB,$015B,$01A7,$02FD,$02B1
    ASM DECLE $03D2,$0356,$0000
    ASM al_ZZ: DECLE 25
    ASM DECLE $0218,$010D,$016F,$0225,$0351,$00B5,$02A0,$02EE
    ASM DECLE $00E9,$014D,$002C,$0360,$0008,$00EC,$004C,$0342
    ASM DECLE $03D4,$0156,$0052,$0131,$0008,$03B0,$01BE,$0172
    ASM DECLE $0000
    ASM al_EY: DECLE 28
    ASM DECLE $0310,$038C,$016E,$02A7,$00BB,$0160,$0290,$0094
    ASM DECLE $01CA,$03A9,$00C1,$02D7,$015B,$01D4,$03CE,$02FF
    ASM DECLE $00EA,$03E7,$0041,$0277,$025B,$0355,$03C9,$0103
    ASM DECLE $02EA,$03E4,$003F,$0000
    ASM al_AE1: DECLE 11
    ASM DECLE $0118,$038E,$016E,$01FC,$0149,$0043,$026F,$036E
    ASM DECLE $01CC,$0005,$0000
    ASM al_VV: DECLE 28
    ASM DECLE $0218,$030D,$016C,$010B,$010B,$0095,$034F,$03E4
    ASM DECLE $0108,$01B5,$01BE,$028B,$0160,$00AA,$03E4,$0106
    ASM DECLE $00EB,$02DE,$014C,$016E,$00F6,$0107,$00D2,$00CD
    ASM DECLE $0296,$00E4,$0006,$0000
    ASM al_AX: DECLE 11
    ASM DECLE $0218,$02CD,$016F,$02F5,$0386,$00C2,$00CD,$0094
    ASM DECLE $010C,$0005,$0000
    ASM al_ER1: DECLE 64
    ASM DECLE $0118,$034C,$016E,$001C,$0089,$01C3,$034E,$03E6
    ASM DECLE $00AB,$0095,$0001,$0000,$03FC,$0381,$0000,$0188
    ASM DECLE $01DA,$00CB,$00E7,$0048,$03A6,$0244,$016C,$01A8
    ASM DECLE $03E4,$0000,$0002,$0001,$00FC,$01DA,$02E4,$0000
    ASM DECLE $0002,$0008,$0200,$0217,$0164,$0000,$000E,$0038
    ASM DECLE $0014,$01EA,$0264,$0000,$0002,$0048,$01EC,$02F1
    ASM DECLE $03CC,$016D,$021E,$0048,$00C2,$034E,$036A,$000D
    ASM DECLE $008D,$000B,$0200,$0047,$0022,$03A8,$0000,$0000
    ASM al_EL: DECLE 28
    ASM DECLE $0118,$038D,$016E,$011C,$008B,$03D2,$030F,$0262
    ASM DECLE $006C,$019D,$01CC,$022B,$0170,$0078,$03FE,$0018
    ASM DECLE $0183,$03A3,$010D,$016E,$012E,$00C6,$00C3,$0300
    ASM DECLE $0060,$000D,$0005,$0000
    ASM al_KK1: DECLE 15
    ASM DECLE $00F4,$00C6,$00D2,$0000,$023A,$03E0,$02D1,$02E5
    ASM DECLE $0184,$0200,$0041,$0210,$0188,$00C5,$0000

p5_music_frame: PROCEDURE
    IF in_world = 0 THEN
        IF #moth_loading THEN GOSUB p5_moth_wings
        RETURN
    END IF
    GOSUB p5_greet_frame
    ' Either lower side button, pressed alone, turns the music off or on
    ' (music_isr plays it).
    IF ((#pad_now AND $E0) = $60 OR (#pad_now AND $E0) = $C0) AND #pad_key = KEY_NONE THEN
        IF music_held = 0 THEN music_off = 1 - music_off : SOUND 2,45,12 : m_fx = 3
        music_held = 1
    ELSE
        music_held = 0
    END IF
    RETURN
END


' Walls and doors share a seam. At the right border only seven pixels of
' the last card are visible, so both side walls end at pixel 6.
p5_wall_card: PROCEDURE
    #col = ecell % 20
    IF #col = 0 OR #col = 19 THEN
        IF ecell < 20 OR ecell >= 200 THEN
            IF #col = 0 THEN #ecard = $1800 + 7 * 8
        ELSE
            #ecard = $1800 + 8 * 8
            IF ecell >= 180 OR #area_tiles(ecell + 20) = 7 THEN #ecard = $1800 + 9 * 8
        END IF
        RETURN
    END IF
    #west = joins_wall(#area_tiles(ecell - 1))
    #east = joins_wall(#area_tiles(ecell + 1))
    IF #west = 0 AND #east = 0 THEN RETURN  ' Enclosed single stone.
    #ecard = $1800 + 2 * 8
    IF #west = 0 THEN #ecard = $1800 + 1 * 8
    IF #east = 0 THEN #ecard = $1800 + 3 * 8
    ' The next course supplies the bottom line. Avoid a double-width seam.
    IF ecell < 200 THEN IF #area_tiles(ecell + 20) = 2 THEN #ecard = #ecard + 3 * 8
    RETURN
END

' Only a single connection earns a rounded cap. Gates and doors count as
' connections, so turns, crossings and paths meeting an exit stay full width.
p5_path_card: PROCEDURE
    #col = ecell % 20 : #links = 0
    IF #col > 0 THEN #links = joins_path(#area_tiles(ecell - 1))
    IF #col < 19 THEN #links = #links + joins_path(#area_tiles(ecell + 1)) * 2
    IF ecell >= 20 THEN #links = #links + joins_path(#area_tiles(ecell - 20)) * 4
    IF ecell < 200 THEN #links = #links + joins_path(#area_tiles(ecell + 20)) * 8
    IF #links = 2 THEN #ecard = $0800 + 43 * 8 + 3
    IF #links = 1 THEN #ecard = $0800 + 44 * 8 + 3
    IF #links = 8 THEN #ecard = $0800 + 45 * 8 + 3
    IF #links = 4 THEN #ecard = $0800 + 46 * 8 + 3
    RETURN
END

' Terrain order: ground, path, wall, tree, water, fountain, door, gate, dummy.
joins_wall:
    DATA 0,0,1,0,0,0,1,1,0
joins_path:
    DATA 0,1,0,0,0,0,1,1,0

p5_fire_now: PROCEDURE
    IF #shot OR gate_request OR #map_menu OR #npc_request OR #fish_cell <> ABSENT THEN RETURN
    #shot = #facing : #fire_wait = FIRE_FRAMES : #after_shot = RELEASE_FRAMES
    IF hero_cls THEN #cast_frames = 10
    IF hero_cls AND (#bolt_pixels = 0) THEN
        ' Show the cast immediately, including a tap made midway through a step.
        #bolt_x = me_x : #bolt_y = me_y
        GOSUB place_bolt
    END IF
    RETURN
END

p5_hero_jump: PROCEDURE  ' see hero_jump (no drawing here)
    #qi = ecell + fx_deltas(#sent_shot - 1) * (#result - 10)
    me_row = #qi / 20 : me_col = #qi % 20
    target_x = me_col * 8 : target_y = me_row * 8 : moving = 1
    RETURN
END

p5_unbar_40: PROCEDURE
    FOR #lx = 0 TO 99
        IF (PEEK($200 + #lx) AND $09F8) = $0940 THEN POKE $200 + #lx,0
    NEXT #lx
    RETURN
END

p5_terrain_art: PROCEDURE
    #ecard = #base_cards(ecell) : #ltile = #area_tiles(ecell)
    IF #legacy_wolves = 0 AND #ecard = figure_words(2) AND #ltile <> NPC_TILE THEN #ecard = tile_words(#ltile)
    #shadow = #ecard
    IF #ltile = 1 OR #ltile = 4 OR #ltile = FISHING_TILE THEN
        #shadow = 0
    ELSEIF #ecard >= GRASS_CARD AND #ecard <= LAST_GRASS THEN
        #shadow = 0
    ELSEIF #shadow AND $0800 THEN
        #shadow = (#shadow AND $EFF8) OR 1
    END IF
    #room_art(NEAR_DARK + ecell) = #shadow : #room_art(FAR_DARK + ecell) = #shadow
    IF #quest_cards(ecell) THEN #ecard = #quest_cards(ecell)
    IF (#ecard AND $0800) THEN
        IF (#ecard AND $1007) = #ground_fg THEN #ecard = #ecard AND $EFF8
    END IF
    #room_art(ecell) = #ecard
    RETURN
END

p5_reset_world: PROCEDURE
    ' Leaving the room's play (a dialogue, a menu, another room): let a
    ' greeting finish first. Speech fed only from the play loop would stall
    ' mid-word and leave the SP0256 droning.
    WHILE #voice_at : WAIT : v_last = FRAME : v_back = 5 : GOSUB voice_feed : WEND
    #greet_seen = ABSENT
    IF area_id <> greet_area THEN
        greet_area = area_id
        FOR greet_i = 0 TO 5 : greet_done(greet_i) = 255 : NEXT greet_i
    END IF
    FOR hero = 0 TO 14
        #room_xy(hero) = ABSENT : #shown(hero) = ABSENT
        #feet(hero) = ABSENT : #depth(hero) = 0 : #peer_mob(hero) = 0
    NEXT hero
    FOR mob = 0 TO 7
        IF mob OR keep_me = 0 THEN SPRITE mob,0
        IF mob < 7 THEN #owner(mob) = ABSENT
    NEXT mob
    #light_row = 12
    #roster_age = 0 : #peers_walking = 0
    roster_size = 0 : was_full = 0 : local_ready = 0 : moving = 0 : gate_request = 0
    #npc_request = 0 : #map_menu = 0 : #release_disc = 0 : #moth_loading = 0 : #loading = 0
    #legacy_wolves = 0 : #combat = 0 : #wolf_count = 0 : #fenris = ABSENT : #shot = 0 : #sent_shot = 0
    #body_count = 0 : #spot_count = 0 : #in_combat = 0
    FOR #wi = 0 TO 27 : #wolf_spr(#wi) = 0 : #slide_t(#wi) = 0 : NEXT #wi
    #fx_cell = ABSENT : #fx_hit = 0 : #bolt_pixels = 0 : #button_held = 1
    #cast_frames = 0 : #hit_frames = 0 : #whoosh_frames = 0 : #howl_frames = 0 : #tink_frames = 0 : #hurt_frames = 0
    #death_seen = ABSENT : #deaths_waiting = 0
    #shore_cell = ABSENT : #fish_cell = ABSENT : #fish_message = 0 : #fish_feedback = 0 : #catch_pending = 0
    SOUND 0,1,0 : SOUND 1,1,0 : SOUND 2,1,0
    SOUND 4,9,$38
    local_slot = 255
    RETURN
END

    ASM ORG $7000:4
p4_read_map_keys: PROCEDURE
    ' Read the full keypad codes before interpreting their shared disc and side-button bits.
    #held_menu = 0 : #shoot_dir = 0
    GOSUB read_pad
    IF #pad_key = 1 OR #pad_key = 3 OR #pad_key = 5 OR #pad_key = 7 OR #pad_key = 8 OR #pad_key = 9 THEN #held_menu = #pad_key
    IF #pad_key = 0 THEN #held_menu = MENU_CHAT
    IF #held_menu <> MENU_TOGGLE AND #held_menu <> MENU_CHAT THEN #toggle_held = 0
    ' Keypad 4, 2 and 6 are the special move keys (slots 1-3), once per press.
    IF #pad_key = 4 OR #pad_key = 2 OR #pad_key = 6 THEN
        IF use_held = 0 AND #spirit = 0 THEN
            use_key = 1 : IF #pad_key = 2 THEN use_key = 2
            IF #pad_key = 6 THEN use_key = 3
        END IF
        use_held = 1
    ELSE
        use_held = 0
    END IF
    ' The top side button attacks the way the hero faces (or fishes, at the
    ' shore). Either lower side button turns the music off or on (music_frame).
    IF (#pad_now AND $E0) = $A0 AND #pad_key = KEY_NONE THEN #shoot_dir = #facing
    RETURN
END

p4_spot_art: PROCEDURE
    FOR ei = 1 TO #spot_count
        IF #spots(ei - 1) = ecell THEN
            #sk = #spot_kind(ei - 1)
            IF wild_room THEN
                ' Rock mound (orange, gray once mined) and honeyweed (59-60).
                #spot_lit = 1
            IF #sk = 67 THEN #ecard = $1800 + 59 * 8 + 2
                IF #sk = 99 THEN #ecard = $1800 + 59 * 8
                IF #sk = 72 THEN #ecard = $0800 + 60 * 8 + 6
            ELSE
                IF #sk = 67 THEN #ecard = (64 - 32) * 8 + 2
                IF #sk = 99 THEN #ecard = (64 - 32) * 8 + 7
                IF #sk = 72 THEN #ecard = (42 - 32) * 8 + 6
            END IF
            ' A wolf's body is red; on a road it is a sprite over the road.
            IF #sk = 87 AND spot_spr(ei - 1) = 0 THEN #ecard = (figure_words(2) AND $EFF8) OR 2
            ' A woodcutter (GRAM 31): yellow, red for a moment when a wolf bites.
            IF #sk = 76 THEN #ecard = $0800 + 31 * 8 + 6
            IF #sk = 108 THEN #ecard = $0800 + 31 * 8 + 2
        END IF
    NEXT ei
    RETURN
END

p4_walk_out: PROCEDURE  ' moves sprite 0 only (#ecard, #face_flip from place_me_sprite)
    #lx = 0 : #ly = 0
    IF edge_dir THEN
        IF edge_dir = IN_LEFT THEN #lx = $FFFF
        IF edge_dir = IN_RIGHT THEN #lx = 1
        IF edge_dir = IN_UP THEN #ly = $FFFF
        IF edge_dir = IN_DOWN THEN #ly = 1
        #lc = 10
    ELSE
        IF gate_col < me_col THEN #lx = $FFFF
        IF gate_col > me_col THEN #lx = 1
        IF gate_row < me_row THEN #ly = $FFFF
        IF gate_row > me_row THEN #ly = 1
        #lc = 8
        IF gate_col = 0 OR gate_col = 19 OR gate_row = 0 OR gate_row = 10 THEN #lc = 18
    END IF
    FOR #di = 1 TO #lc
        WAIT
        ' Going north, the hero vanishes as it reaches the status row rather
        ' than walking over the bars.
        #ly2 = $0110 + me_y + #ly * #di
        IF #ly2 < $0118 THEN SPRITE 0,0,0,0 : RETURN
        SPRITE 0,$0208 + me_x + #lx * #di,#ly2 + #face_flip,#ecard
    NEXT #di
    RETURN
END


p4_append_discovery: PROCEDURE
    url_coord = area_id : GOSUB append_coord
    POKE FN_TX + fn_payload,47 : fn_payload = fn_payload + 1
    FOR fn_i = 0 TO 9
        POKE FN_TX + fn_payload,#notice_id(fn_i) : fn_payload = fn_payload + 1
    NEXT fn_i
    POKE FN_TX + fn_payload,63 : fn_payload = fn_payload + 1
    GOSUB append_hero_query
    FOR fn_i = 0 TO 7
        POKE FN_TX + fn_payload,audio_query(fn_i) : fn_payload = fn_payload + 1
    NEXT fn_i
    RETURN
END

p4_three_digits: PROCEDURE
    #value = ((PEEK(FN_RX + #i) AND 255) - 48) * 100 + ((PEEK(FN_RX + #i + 1) AND 255) - 48) * 10 + (PEEK(FN_RX + #i + 2) AND 255) - 48
    RETURN
END

p4_cell_taken: PROCEDURE
    #taken = 0
    IF #spirit THEN RETURN  ' A spirit walks through the living.
    IF #wolf_count THEN
        FOR #tk = 0 TO #wolf_count - 1
            IF #wolves(#tk) = #tcell THEN #taken = 2
        NEXT #tk
    END IF
    FOR #tk = 0 TO 14
        IF #tk <> local_slot AND #feet(#tk) <> ABSENT AND #tail_cell(#tk) = #tcell THEN #taken = 1
    NEXT #tk
    RETURN
END

p4_grave_card: PROCEDURE
    #col = ecell % 20 : #grave_row = ecell / 20
    IF #col = 0 OR #col = 19 OR #grave_row = 0 OR #grave_row = 10 THEN RETURN
    IF (#col = 3 OR #col = 15) AND (#grave_row = 2 OR #grave_row = 8) THEN #ecard = $1800 + 61 * 8 + 1 : RETURN
    IF ((#col / 3) + (#grave_row / 2)) AND 1 THEN #ecard = $1800 + 60 * 8 + 3 : RETURN  ' Brown
    #ecard = $0800 + 59 * 8 + 7
    RETURN
END

p4_level_line: PROCEDURE  ' line #lc of level_lines into #notice_text
    FOR #pk = 0 TO 19 : #notice_text(#pk) = level_lines(#lc * 20 + #pk) : NEXT #pk
    IF #lc = 1 THEN
        IF char_level < 10 THEN
            #notice_text(18) = 48 + char_level
        ELSE
            #notice_text(18) = 48 + char_level / 10 : #notice_text(19) = 48 + char_level % 10
        END IF
    END IF
    RETURN
END

level_lines:
    DATA 76,69,86,69,76,32,85,80,33,32,32,32,32,32,32,32,32,32,32,32  ' LEVEL UP!
    DATA 89,79,85,32,65,82,69,32,78,79,87,32,76,69,86,69,76,32,32,32  ' YOU ARE NOW LEVEL
    DATA 72,69,65,76,84,72,32,65,78,68,32,69,78,69,82,71,89,32,32,32  ' HEALTH AND ENERGY
    DATA 82,69,83,84,79,82,69,68,32,32,32,32,32,32,32,32,32,32,32,32  ' RESTORED
    DATA 78,69,87,32,84,65,76,69,78,84,32,80,79,73,78,84,32,32,32,32  ' NEW TALENT POINT
    DATA 80,82,69,83,83,32,55,32,84,79,32,83,80,69,78,68,32,32,32,32  ' PRESS 7 TO SPEND
    DATA 89,79,85,32,72,65,86,69,32,68,73,69,68,46,32,32,32,32,32,32  ' YOU HAVE DIED.
    DATA 82,69,84,85,82,78,32,89,79,85,82,32,83,79,85,76,32,32,32,32  ' RETURN YOUR SOUL
    DATA 66,65,67,75,32,84,79,32,89,79,85,82,32,66,79,68,89,46,32,32  ' BACK TO YOUR BODY.

p4_level_screen: PROCEDURE  ' text only: level_screen waits and plays the chime
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 22, 6
    ASM STRING "CONGRATULATIONS!"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 62, 7
    ASM STRING "YOU HAVE REACHED"
    ASM DECLE 0
    PRINT AT 86 COLOR 6,"LEVEL"
    PRINT AT 92 COLOR 6,<>char_level
    ASM CALL say_text
    ASM DECLE $200 + 121, 7
    ASM STRING "HEALTH AND ENERGY"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 146, 7
    ASM STRING "RESTORED"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 182, 7
    ASM STRING "NEW TALENT POINT"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 202, 7
    ASM STRING "PRESS 7 TO SPEND"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 222, 2
    ASM STRING "BUTTON: CONTINUE"
    ASM DECLE 0
    RETURN
END

p4_draw_gauges: PROCEDURE  ' in page 4: no draw_cell, so it prints straight to the status row
    ' Solid bars, no numbers, in 2-pixel steps: GRAM 26-29 are a bar 2, 4, 6
    ' and 8 pixels wide shared by every bar; an empty card is a space. After
    ' your name and (level), yours are 20 pixels each, 4 pixels apart, from
    ' pixel 4 of cards 10, 13 and 16 (GRAM 32-33 start them) through two more
    ' cards: health, energy, XP. The party's bars are two cards.
    ' Every bar has a frame (top and bottom lines) in its own color, so an
    ' empty one shows how far it goes: GRAM 40 is an empty card, 33 an empty
    ' first card and 32 a filled one (its 4 pixels are one step).
    FOR #g = 0 TO 3
        #lc = fill_bits(#g * 2 + 2)
        #gauge(#g * 4) = #lc * 256 + 255 : #gauge(#g * 4 + 1) = #lc * 257
        #gauge(#g * 4 + 2) = #lc * 257 : #gauge(#g * 4 + 3) = #lc + $FF00
    NEXT #g
    DEFINE 26,4,#gauge
    FOR #g = 0 TO 2
        IF #g = 2 THEN #fill = #xp_cells : #glyph = $0801 ELSE GOSUB p4_bar_px : #glyph = $1802 - #g
        IF #g < 2 AND #spirit THEN #fill = 0  ' a spirit has neither
        IF #fill = 0 THEN #fill = 1  ' every bar keeps a sliver, even empty
        FOR #lx = 0 TO 2
            #ecard = 40 * 8 + #glyph : #lc = 0
            IF #lx = 0 THEN
                #ecard = 33 * 8 + #glyph : IF #fill THEN #ecard = 32 * 8 + #glyph
            ELSEIF #fill > #lx * 4 - 2 THEN
                #lc = #fill - (#lx * 4 - 2) : IF #lc > 4 THEN #lc = 4
            END IF
            IF #lc THEN #ecard = (25 + #lc) * 8 + #glyph
            PRINT AT HUD_ROW + 10 + #g * 3 + #lx,#ecard
        NEXT #lx
    NEXT #g
    PRINT AT HUD_ROW + 19," "
    RETURN
END


p4_read_professions: PROCEDURE
    ' t=1 adds a last character: 1 once the hero has trained to fish.
    IF #menu_len = 63 THEN fish_trained = #menu_text(62) = 49 : #menu_len = 62
    IF #menu_len <> 62 OR #menu_text(0) <> 80 THEN #menu_len = 0
    RETURN
END


' Bar #g (0 your health, 1 your energy, 2 + 2 * member + 0/1 the party's):
' #fill lit 2-pixel steps out of #index cards (4 yours, 2 the party's).
p4_bar_px: PROCEDURE
    #val = #hp : #index = 4
    IF #g = 1 THEN #val = #energy
    IF #g >= 2 THEN
        #val = 0 : #index = 2 : #glyph = (#g - 2) / 2
        IF #glyph < #party_n THEN
            #pf = #glyph * 13 + 7 + (#g AND 1) * 3
            FOR #lc = 0 TO 2
                IF #pv(#pf + #lc) >= 48 AND #pv(#pf + #lc) <= 57 THEN #val = #val * 10 + #pv(#pf + #lc) - 48
            NEXT #lc
        END IF
    END IF
    #fill = (#val * #index * 4 + 99) / 100 : IF #fill > #index * 4 THEN #fill = #index * 4
    IF #g < 2 THEN #fill = (#val * 10 + 99) / 100 : IF #fill > 10 THEN #fill = 10  ' yours: 10 steps
    RETURN
END


' 1 when the hero stands on a harvest spot.
p4_on_spot: PROCEDURE
    #on_spot = 0
    IF #spot_count THEN
        FOR #sk = 0 TO #spot_count - 1
            IF #spots(#sk) = me_row * 20 + me_col THEN #on_spot = 1
        NEXT #sk
    END IF
    RETURN
END


' Up, down, left or right from the disc (#pad_now), or 0.
p4_disc_way: PROCEDURE
    #aim = 0
    IF #pad_now AND 4 THEN #aim = IN_UP
    IF #pad_now AND 1 THEN #aim = IN_DOWN
    IF #pad_now AND 8 THEN #aim = IN_LEFT
    IF #pad_now AND 2 THEN #aim = IN_RIGHT
    RETURN
END



p4_xp_parse: PROCEDURE  ' #xp_cells from the sheet's XP n / m; #xm = 0 for no change
    #xn = 0 : #xm = 0 : #qi = 108
    WHILE #qi < 127 AND (#menu_text(#qi) < 48 OR #menu_text(#qi) > 57) : #qi = #qi + 1 : WEND
    WHILE #qi < 128 AND #menu_text(#qi) >= 48 AND #menu_text(#qi) <= 57
        #xn = #xn * 10 + #menu_text(#qi) - 48 : #qi = #qi + 1
    WEND
    WHILE #qi < 127 AND (#menu_text(#qi) < 48 OR #menu_text(#qi) > 57) : #qi = #qi + 1 : WEND
    WHILE #qi < 128 AND #menu_text(#qi) >= 48 AND #menu_text(#qi) <= 57
        #xm = #xm * 10 + #menu_text(#qi) - 48 : #qi = #qi + 1
    WEND
    IF #xm = 0 THEN RETURN
    IF #xm < 3000 THEN #xn = #xn * 10 / #xm ELSE #xn = #xn / ((#xm + 9) / 10)
    IF #xn > 10 THEN #xn = 10
    IF #xn = #xp_cells THEN #xm = 0 : RETURN
    #xp_cells = #xn
    RETURN
END

' ---- Page 4: torches (only through light_block, light_check, mix_light) ----
' Your light slot sets your own lit radius (1-3 cards, #light_lit is the
' squared distance build_light_field uses); party members in the room add
' their own torch's light around them, row by row, in mix_row.

' Party vitals: "$" (f=1), a count, then per other member its position, two
' letters of its name, and health and energy as three characters each. A
' realm without f=1 sends "%" with one digit each: skipped. Then the lights.
p4_party_block: PROCEDURE
    #parse_bad = 0 : #next_party = 0
    IF #i + 2 > reply_len THEN RETURN
    #pf = PEEK(FN_RX + #i) AND 255
    IF #pf < 35 OR #pf > 37 THEN RETURN
    #next_party = (PEEK(FN_RX + #i + 1) AND 255) - 48
    ' "#" (w=1): 13 bytes a member; "$": 9 (two letters); "%": 5, skipped.
    #pk = 9 : IF #pf = 37 THEN #pk = 5
    IF #pf = 35 THEN #pk = 13
    IF #next_party > 2 OR #i + 2 + #next_party * #pk > reply_len THEN #parse_bad = 1 : RETURN
    ' Kept as 13 a member: position, six letters, health (3), energy (3).
    FOR #lq = 0 TO 25 : #next_pv(#lq) = 32 : NEXT #lq
    IF #pf <> 37 AND #next_party THEN
        FOR #lq = 0 TO #next_party - 1
            #lc = FN_RX + #i + 2 + #lq * #pk : #lx = #lq * 13
            #next_pv(#lx) = PEEK(#lc) AND 255
            IF #pk = 13 THEN
                FOR #ly = 1 TO 12 : #next_pv(#lx + #ly) = PEEK(#lc + #ly) AND 255 : NEXT #ly
            ELSE
                #next_pv(#lx + 1) = PEEK(#lc + 1) AND 255 : #next_pv(#lx + 2) = PEEK(#lc + 2) AND 255
                FOR #ly = 3 TO 8 : #next_pv(#lx + #ly + 4) = PEEK(#lc + #ly) AND 255 : NEXT #ly
            END IF
        NEXT #lq
    END IF
    #i = #i + 2 + #next_party * #pk
    IF #pf = 37 THEN #next_party = 0 : RETURN
    GOSUB p4_light_block
    RETURN
END

' "*", your light radius, then one per party member listed in the vitals.
p4_light_block: PROCEDURE
    IF #i + 2 + #next_party > reply_len THEN RETURN
    IF (PEEK(FN_RX + #i) AND 255) <> 42 THEN RETURN
    #own_torch = (PEEK(FN_RX + #i + 1) AND 255) - 48 : IF #own_torch > 3 THEN #own_torch = 1
    #ptorch(0) = 1 : #ptorch(1) = 1 : #ptorch(2) = 1
    IF #next_party THEN
        FOR #lq = 0 TO #next_party - 1
            #lx = (#next_pv(#lq * 13) - 48) AND 3 : IF #lx > 2 THEN #lx = 2
            #ly = (PEEK(FN_RX + #i + 2 + #lq) AND 255) - 48 : IF #ly > 3 THEN #ly = 1
            #ptorch(#lx) = #ly
        NEXT #lq
    END IF
    #i = #i + 2 + #next_party
    RETURN
END

' Each frame in the world: your radius, then the party torches in the room at
' night. A change asks for a relight (not while a step is lighting rows).
p4_light_check: PROCEDURE
    #lx = light_lits(#own_torch AND 3)
    IF #lx <> #light_lit THEN #light_lit = #lx : GOSUB build_light_field : #light_sig = $FFFF
    #ls_n = 0 : #lc = #light_lit
    IF #night <> 0 AND #party_n <> 0 THEN
        FOR #lq = 0 TO 14
            IF #party_ink(#lq) <> 0 AND #ls_n < 2 AND #lq <> local_slot THEN
                IF #room_xy(#lq) <> ABSENT THEN
                    #ly = ((#room_xy(#lq) AND 255) / 8) * 20 + (#room_xy(#lq) / 2048)
                    #lx = 0 : IF #party_ink(#lq) = 2 THEN #lx = 1
                    IF #party_ink(#lq) = 7 THEN #lx = 2
                    #ls_cell(#ls_n) = #ly : #ls_r(#ls_n) = #ptorch(#lx)
                    IF #ls_r(#ls_n) = 0 OR #ls_r(#ls_n) > 3 THEN #ls_r(#ls_n) = 1
                    #lc = #lc + (#ly + 1) * 5 + #ls_r(#ls_n) * 3 + #ls_n * 1000
                    #ls_n = #ls_n + 1
                END IF
            END IF
        NEXT #lq
    END IF
    IF #lc <> #light_sig AND #light_row = 12 THEN #light_sig = #lc : #relight_due = 1
    RETURN
END

' Light this row's cells within each party torch's reach: copy the row's
' field into #top_field (free once row 0 is done) and mark them lit.
p4_mix_row: PROCEDURE
    #mixed = 0
    FOR #lq = 0 TO #ls_n - 1
        #ly = ABS(#light_row - #ls_cell(#lq) / 20)
        IF #ly < 5 THEN
            #lw = light_widths(#ls_r(#lq) * 5 + #ly)
            IF #lw THEN
                IF #mixed = 0 THEN
                    FOR #lx = 0 TO 19 : #top_field(#lx) = PEEK(#field_ptr + #lx) : NEXT #lx
                    #mixed = 1
                END IF
                #lc = #ls_cell(#lq) % 20 + 1
                #lx = 1 : IF #lc > #lw THEN #lx = #lc - #lw + 1
                #ly = #lc + #lw - 1 : IF #ly > 20 THEN #ly = 20
                FOR #lx = #lx TO #ly : #top_field(#lx - 1) = EDGE_PLANE : NEXT #lx
            END IF
        END IF
    NEXT #lq
    IF #mixed THEN #field_ptr = VARPTR #top_field(0)
    RETURN
END


' The combat poll's query (see api_post).
p4_append_fight: PROCEDURE
    FOR fn_i = 0 TO 64
        POKE FN_TX + fn_payload, fight_query(fn_i)
        fn_payload = fn_payload + 1
    NEXT fn_i
    ' m= the last exchange's round trip in frames, for the party screen.
    #pk = #ping_last : IF #pk > 99 THEN #pk = 99
    POKE FN_TX + fn_payload,109 : POKE FN_TX + fn_payload + 1,61
    POKE FN_TX + fn_payload + 2,48 + #pk / 10 : POKE FN_TX + fn_payload + 3,48 + #pk % 10
    POKE FN_TX + fn_payload + 4,38 : fn_payload = fn_payload + 5
    GOSUB append_hero_query
    IF request_kind = MOVE_IN_ROOM THEN
        POKE FN_TX + fn_payload,38 : POKE FN_TX + fn_payload + 1,100
        POKE FN_TX + fn_payload + 2,61 : POKE FN_TX + fn_payload + 3,48 + #sent_shot
        POKE FN_TX + fn_payload + 4,38 : POKE FN_TX + fn_payload + 5,115
        POKE FN_TX + fn_payload + 6,61
        POKE FN_TX + fn_payload + 7,48 + #serial / 100
        POKE FN_TX + fn_payload + 8,48 + (#serial / 10) % 10
        POKE FN_TX + fn_payload + 9,48 + #serial % 10
        POKE FN_TX + fn_payload + 10,38 : POKE FN_TX + fn_payload + 11,116  ' &t= stance
        POKE FN_TX + fn_payload + 12,61 : POKE FN_TX + fn_payload + 13,48 + #stance
        POKE FN_TX + fn_payload + 14,38 : POKE FN_TX + fn_payload + 15,117  ' &u= move key
        POKE FN_TX + fn_payload + 16,61 : POKE FN_TX + fn_payload + 17,48 + use_sent
        fn_payload = fn_payload + 18
    END IF
    RETURN
END

' The fishing message for #fish_label into #notice_text and #notice_color.
' The room's signposts: `N`, a count, then per sign a 3-digit cell and 20
' characters. Mode 0 places them (sign_cells, SIGN_CARD); mode 1 copies the
' text of the sign at sign_hit into #notice_text. Older realms have none.
p4_load_signs: PROCEDURE
    IF reply_len >= 2 AND (PEEK(FN_RX) AND 255) = 78 THEN
        #lc = (PEEK(FN_RX + 1) AND 255) - 48
        IF #lc > 4 OR reply_len < 2 + #lc * 23 THEN #lc = 0
        WHILE #lc
            #lc = #lc - 1 : #pf = FN_RX + 2 + #lc * 23
            #lq = ((PEEK(#pf) AND 255) - 48) * 100 + ((PEEK(#pf + 1) AND 255) - 48) * 10 + (PEEK(#pf + 2) AND 255) - 48
            IF #lq < 220 THEN
                IF sign_mode = 0 THEN
                    sign_cells(#lc) = #lq : #base_cards(#lq) = SIGN_CARD
                ELSEIF #lq = sign_hit THEN
                    FOR #pk = 0 TO 19 : #notice_text(#pk) = PEEK(#pf + 3 + #pk) AND 255 : NEXT #pk
                END IF
            END IF
        WEND
    END IF
    RETURN
END

p4_fish_text: PROCEDURE
    #pf = #fish_label - 1 : IF #pf = 5 THEN #pf = 4 ELSE IF #pf >= 6 THEN #pf = #pf - 1
    FOR #pk = 0 TO 19 : #notice_text(#pk) = fish_lines(#pf * 20 + #pk) : NEXT #pk
    #notice_color = fish_inks(#pf)
    RETURN
END

fish_lines:
    DATA 70,73,82,69,32,43,32,68,73,83,67,32,84,79,32,70,73,83,72,32  ' FIRE + DISC TO FISH
    DATA 76,73,78,69,32,67,65,83,84,46,46,46,32,32,32,32,32,32,32,32  ' LINE CAST...
    DATA 67,65,85,71,72,84,32,65,32,70,73,83,72,33,32,32,32,32,32,32  ' CAUGHT A FISH!
    DATA 78,79,32,66,73,84,69,32,32,32,32,32,32,32,32,32,32,32,32,32  ' NO BITE
    DATA 70,73,83,72,73,78,71,32,76,69,86,69,76,32,85,80,33,32,32,32  ' FISHING LEVEL UP!
    DATA 84,82,65,73,78,32,84,79,32,70,73,83,72,32,32,32,32,32,32,32  ' TRAIN TO FISH
    DATA 78,73,71,72,84,32,70,65,76,76,83,32,85,80,79,78,32,32,32,32  ' NIGHT FALLS UPON
    DATA 84,72,69,32,76,65,78,68,32,32,32,32,32,32,32,32,32,32,32,32  ' THE LAND
    DATA 84,72,69,32,83,85,78,32,72,65,83,32,82,69,84,85,82,78,69,68  ' THE SUN HAS RETURNED
fish_inks:
    DATA 2,7,6,7,5,7,7,7,7

' Squared lit distance by radius (0 means the starter torch): 1 card lights
' the 3x3 around you, 2 a 5x5 without its corners, 3 the old torch.
light_lits:
    DATA 2,2,5,12
' Half-width plus one of a torch's light at each row distance 0-4, by radius.
light_widths:
    DATA 0,0,0,0,0, 2,2,0,0,0, 3,3,2,0,0, 4,4,3,2,0

    ASM ORG $F000
tree_bitmaps:
    BITMAP "..X...X."
    BITMAP "X.X..X.."
    BITMAP ".X...X.."
    BITMAP ".XX.X..X"
    BITMAP "..X.X.X."
    BITMAP "..XXXXX."
    BITMAP "...XX..."
    BITMAP "...XX..."
    BITMAP "...X...."
    BITMAP ".XX..XX."
    BITMAP ".X...X.."
    BITMAP ".XX.X..."
    BITMAP "..X.X.XX"
    BITMAP "..XXXXX."
    BITMAP "...XX..."
    BITMAP "...XX..."
sign_bitmap:
    BITMAP "...XX..."
    BITMAP "XXXXXXXX"
    BITMAP "X..XX..X"
    BITMAP "XXXXXXXX"
    BITMAP "...XX..."
    BITMAP "...XX..."
    BITMAP "...XX..."
    BITMAP "...XX..."
woodcutter_bitmap:
    BITMAP "..XX...."
    BITMAP "..XX..XX"
    BITMAP ".XXXXXX."
    BITMAP "X.XX..X."
    BITMAP "..XX...."
    BITMAP "..XX...."
    BITMAP ".X..X..."
    BITMAP ".X..X..."
' GRAM 32-33: the first card of your bars from pixel 4, filled or an empty frame.
' GRAM 40 (bar_empty, after them): an empty framed card.
bar_starts:
    DATA $0F0F,$0F0F,$0F0F,$0F0F
    DATA $000F,$0000,$0000,$0F00
bar_empty:
    DATA $00FF,$0000,$0000,$FF00



fish_text: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_fish_text : POKE $7FFF,$7A51
    RETURN
END


' Torch light lives in page 4 of the $7000 window. These calls switch it in
' and back to page 1 (the world's page); page-4 code calls only unpaged code
' that never switches pages, and asks for a relight through #relight_due.
party_block: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_party_block : POKE $7FFF,$7A51
    RETURN
END
mix_light: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_mix_row : POKE $7FFF,$7A51
    RETURN
END
append_choice: PROCEDURE
    POKE (FN_TX + fn_payload),47
    POKE (FN_TX + fn_payload + 1),48 + url_coord
    fn_payload = fn_payload + 2
    RETURN
END



' A short high tink (stance change) on the cast channel, and a burst of noise
' when a bite lands (#hurt_frames), sharing channel B's noise mix with the swing.
extra_sounds: PROCEDURE
    IF #tink_frames THEN
        #tink_frames = #tink_frames - 1
        SOUND 2,40 + (8 - #tink_frames) * 2,#tink_frames + 4
        IF #tink_frames = 0 THEN SOUND 2,1,0
    END IF
    IF #hurt_frames THEN
        #hurt_frames = #hurt_frames - 1
        IF #hurt_frames THEN
            SOUND 4,hurt_noise(#hurt_frames),$1C
            SOUND 2,,#hurt_frames + 5
        ELSE
            SOUND 2,,0 : SOUND 4,9,$38
        END IF
    END IF
    RETURN
END

hurt_noise:
    DATA 0,14,12,10,8,6,4,3,2


' The character sheet borrows GRAM 26 and up for its labels, including the
' moth, vine and gray letters at 39-51; menus and the loading moth need them back.
restore_menu_art: PROCEDURE
    DEFINE 39,4,moth_vine_bitmaps
    WAIT
    DEFINE 43,9,gray_font
    WAIT
    DEFINE 52,1,bar_bitmap
    WAIT
    RETURN
END



' ---- Gray prompts ---------------------------------------------------------------
' Prints gray line #gray_line (20 columns) at text_pos using GRAM letters 30-50.
print_gray: PROCEDURE
    #gray_ptr = #gray_line * 10
    FOR fn_i = 0 TO 9
        #gray_w = gray_lines(#gray_ptr + fn_i)
        #gray_c = gray_map(#gray_w / 256)
        IF #gray_c THEN #gray_c = GRAY_CARD + #gray_c * 8
        PRINT AT text_pos + fn_i * 2,#gray_c
        #gray_c = gray_map(#gray_w AND 255)
        IF #gray_c THEN #gray_c = GRAY_CARD + #gray_c * 8
        PRINT AT text_pos + fn_i * 2 + 1,#gray_c
    NEXT fn_i
    RETURN
END

' Classic EXEC-style title card: the eight primary-color bars across the top
' (the eight sprites), white text on the EXEC's color-11 background.
show_splash: PROCEDURE
    ' MODE takes effect at the next frame and borrows PRINT's color until then.
    MODE 0,11,11,11,11 : BORDER 11 : WAIT
    DEFINE 52,1,bar_bitmap : WAIT
    CLS
    FOR fn_i = 0 TO 7
        SPRITE fn_i,$0208 + 16 + fn_i * 16 + (fn_i / 4) * 12,$0110,$0800 + 52 * 8 + 7 - fn_i
    NEXT fn_i
    ASM CALL say_text
    ASM DECLE $200 + 63, 7
    ASM STRING "Part12 Studios"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 86, 7
    ASM STRING "presents"
    ASM DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 144, 7
    ASM STRING "LELIA ONLINE"
    ASM DECLE 0
    ' Center the ROM release version below the title at assembly time.
    ASM CALL say_text
    ASM DECLE $200 + 160 + (20 - (@@version_end - @@version)) / 2, 7
    ASM @@version: STRING "v0.2.67"
    ASM @@version_end: DECLE 0
    ASM CALL say_text
    ASM DECLE $200 + 201, 7
    ASM STRING "Copyright @ 2026"
    ASM DECLE 0
    FOR #story_c = 0 TO 239
        GOSUB read_input
        IF input_code THEN EXIT FOR
    NEXT #story_c
    FOR fn_i = 0 TO 7
        SPRITE fn_i,0
    NEXT fn_i
    MODE 0,0,0,0,0 : BORDER 0 : WAIT
    CLS
    RETURN
END

bar_bitmap:
    BITMAP "11110000"
    BITMAP "11110000"
    BITMAP "11110000"
    BITMAP "11110000"
    BITMAP "11110000"
    BITMAP "11110000"
    BITMAP "11110000"
    BITMAP "11110000"

gray_map:
    ' ASCII 32-90: glyph number in gray_font, 0 for a blank.
    DATA 0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,7,0,5,0,3,0,0,6,0,0,0,0,0,2,0,0,0,8,0,9,0,0,4,0,0,0
gray_lines:
    DATA PACKED "  + NEW CHARACTER   "

story_entry:
    POKE $7FFF,$7A52  ' the story lives in page 2 of the $7000 window
    GOTO story

story_exit:
    IF #story_replay THEN #story_replay = 0 : POKE $7FFF,$7A53 : GOTO find_server
    POKE $7FFF,$7A53  ' back to page 3, to mark the story seen
    GOTO story_seen

' Where a spirit's body lies: area (2 digits), x and y (3 digits each), or
' NONE. The body is drawn only in its own room.
' A body on the server means this hero is a spirit, which show_area needs
' before painting so the room appears in grays from the first frame.
fetch_corpse: PROCEDURE
    #old_corpse = #corpse_cell : #corpse_cell = ABSENT : #corpse_found = 0
    request_kind = LOAD_CORPSE
    GOSUB api_post
    IF fn_ok THEN
        IF reply_len = 8 THEN
            #corpse_found = $FFFF  ' True as the roster check computes it.
            FOR #ck = 0 TO 7 : #corpse_d(#ck) = (PEEK(FN_RX + #ck) AND 255) - 48 : NEXT #ck
            IF #corpse_d(0) * 10 + #corpse_d(1) = area_id THEN
                #cx = #corpse_d(2) * 100 + #corpse_d(3) * 10 + #corpse_d(4)
                #cy = #corpse_d(5) * 100 + #corpse_d(6) * 10 + #corpse_d(7)
                #corpse_cell = (#cy / 8) * 20 + #cx / 8
            END IF
        END IF
        GOSUB api_close
    END IF
    #corpse_ok = fn_ok
    ' Before the room is painted (show_area), painting will draw the body.
    IF in_world = 0 THEN RETURN
    IF #corpse_cell = ABSENT THEN SPRITE 7,0
    IF #old_corpse <> ABSENT AND #old_corpse <> #corpse_cell THEN ecell = #old_corpse : GOSUB draw_cell
    IF #corpse_cell <> ABSENT THEN ecell = #corpse_cell : GOSUB draw_cell
    RETURN
END

' One frame of the moth: it drifts left to right along the top vine, bobbing
' and beating its wings, then wraps around.
' Three moths (orange, yellow, red) fly a third of the screen apart, each
' bobbing on its own beat; never green, so they show against the vine. (The
' console's "brown" and tan both look greenish, so yellow takes that place.)
moth_frame: PROCEDURE
    #moth_t = #moth_t + 1
    IF #moth_t >= 352 THEN #moth_t = 0
    FOR #moth_i = 0 TO 2
        #moth_x = #moth_t + #moth_i * 117
        IF #moth_x >= 352 THEN #moth_x = #moth_x - 352
        SPRITE #moth_i,$0200 + #moth_x / 2,$0100 + 10 + moth_bob((#moth_x / 4 + #moth_i * 5) AND 15),moth_cards(#moth_i) + ((#moth_x / 6) AND 1) * 8
    NEXT #moth_i
    RETURN
END

moth_cards:
    DATA MOTH_CARD, $0800 + 39 * 8 + 6, $0800 + 39 * 8 + 2

' A row of alternating vine tiles starting at text_pos (column 0 of a row).
draw_vine: PROCEDURE
    FOR fn_i = 0 TO 19
        PRINT AT text_pos + fn_i,VINE_CARD + (fn_i AND 1) * 8
    NEXT fn_i
    RETURN
END

moth_bob:
    DATA 0,1,2,3,3,4,3,3,2,1,0,0,1,1,1,0

moth_vine_bitmaps:
    ' Moth, wings open.
    BITMAP "01000010"
    BITMAP "00100100"
    BITMAP "11011011"
    BITMAP "11111111"
    BITMAP "01111110"
    BITMAP "00111100"
    BITMAP "01011010"
    BITMAP "00000000"
    ' Moth, wings raised.
moth_raised:
    BITMAP "01000010"
    BITMAP "00100100"
    BITMAP "00011000"
    BITMAP "01111110"
    BITMAP "00111100"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00000000"
    ' Vine rising, leaf above. Its stem leaves on row 3 and enters on row 5.
    BITMAP "00000000"
    BITMAP "01100000"
    BITMAP "11110000"
    BITMAP "01101011"
    BITMAP "00001100"
    BITMAP "11110000"
    BITMAP "00000000"
    BITMAP "00000000"
    ' Vine falling, leaf below. Rows 3 and 5 meet the rising tile.
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "11000000"
    BITMAP "00110000"
    BITMAP "00001111"
    BITMAP "00001110"
    BITMAP "00000110"

' ---- Character slots ----------------------------------------------------------
' Three slots, two rows each, in creation order. The button plays a hero or, on
' an empty slot, opens the creation screen; CLEAR then ENTER deletes a hero.
' This code lives in the $F000 window because the other code segments are full.
slot_screen:
    POKE $7FFF,$7A51  ' leaving page 3: the slots may open screens in page 1
    CLS
    ASM CALL say_text
    ASM DECLE $200 + 2, 6
    ASM STRING "CHARACTER SELECT"
    ASM DECLE 0
    text_pos = 20 : GOSUB draw_vine
    text_pos = 80 : GOSUB draw_vine
    text_pos = 140 : GOSUB draw_vine
    IF #slot_pick > 2 THEN #slot_pick = 0
    #slot_confirm = 0
    ' A key still held from the previous screen (such as 3) must be released first.
    #key_last = CONT.KEY : #pad_quiet = PAD_QUIET
slot_draw:
    FOR #slot_i = 0 TO 2
        GOSUB draw_slot
    NEXT #slot_i
    GOSUB draw_slot_help
slot_wait:
    GOSUB slot_keys
    IF #slot_cmd = 0 THEN GOTO slot_wait
    IF #slot_confirm THEN
        IF #slot_cmd = SLOT_CLEAR THEN #slot_confirm = 0 : GOSUB draw_slot_help
        IF #slot_cmd = SLOT_ENTER OR #slot_cmd = SLOT_BUTTON THEN GOTO delete_slot
        GOTO slot_wait
    END IF
    IF #slot_cmd <= 3 THEN #slot_pick = #slot_cmd - 1 : GOTO slot_draw
    IF #slot_cmd = SLOT_UP AND #slot_pick > 0 THEN #slot_pick = #slot_pick - 1 : GOTO slot_draw
    IF #slot_cmd = SLOT_DOWN AND #slot_pick < 2 THEN #slot_pick = #slot_pick + 1 : GOTO slot_draw
    IF #slot_cmd = SLOT_BUTTON OR #slot_cmd = SLOT_ENTER THEN
        IF #slot_pick >= char_count THEN POKE $7FFF,$7A53 : GOTO create_hero
        GOTO enter_slot
    END IF
    IF #slot_cmd = SLOT_CLEAR AND #slot_pick < char_count THEN
        #slot_confirm = 1 : GOSUB draw_slot_help
    END IF
    GOTO slot_wait

enter_slot:
    #slot_i = #slot_pick : GOSUB load_slot
    ASM CALL say_text
    ASM DECLE $200 + 200, 7
    ASM STRING "ENTERING...         "
    ASM DECLE 0
    request_kind = ENTER_CHARACTER
    GOSUB api_post
    IF fn_ok = 0 THEN
        ASM CALL say_text
        ASM DECLE $200 + 200, 2
        ASM STRING "NO REPLY. TRY AGAIN "
        ASM DECLE 0
        GOTO slot_wait
    END IF
    IF reply_len <> 2 OR (PEEK(FN_RX) AND 255) <> 79 THEN
        ' GONE or BADNM: the list changed elsewhere, so fetch it again.
        GOSUB api_close
        ASM CALL say_text
        ASM DECLE $200 + 200, 2
        ASM STRING "HERO UNAVAILABLE    "
        ASM DECLE 0
        GOSUB retry_delay
        POKE $7FFF,$7A53  ' page 3
        GOTO characters
    END IF
    GOSUB api_close
    #scr_id = 9 : GOSUB screen_view  ' pick a chapter (skipped while there is only one)
    #sheet_page = 0 : GOSUB read_sheet
    GOTO enter_world

delete_slot:
    #slot_i = #slot_pick : GOSUB load_slot
    #slot_confirm = 0
    ASM CALL say_text
    ASM DECLE $200 + 220, 7
    ASM STRING "DELETING...         "
    ASM DECLE 0
    request_kind = DELETE_CHARACTER
    GOSUB api_post
    IF fn_ok = 0 THEN
        ASM CALL say_text
        ASM DECLE $200 + 220, 2
        ASM STRING "NO REPLY. TRY AGAIN "
        ASM DECLE 0
        GOSUB retry_delay
        GOTO slot_draw
    END IF
    GOSUB parse_characters
    GOSUB api_close
    IF char_count = 255 THEN POKE $7FFF,$7A53 : GOTO connect_failed
    GOTO slot_draw

' Draws slot #slot_i on screen rows 2-3, 5-6 or 8-9.
draw_slot: PROCEDURE
    #slot_pos = 40 + #slot_i * 60
    FOR #blank = #slot_pos TO #slot_pos + 39 : PRINT AT #blank,0 : NEXT #blank
    text_color = 7
    IF #slot_i = #slot_pick THEN text_color = 6 : PRINT AT #slot_pos COLOR 6,">"
    IF #slot_i < char_count THEN
        FOR fn_i = 0 TO 7
            key_char = #slot_name(#slot_i * 8 + fn_i)
            text_pos = #slot_pos + 1 + fn_i
            GOSUB print_char
        NEXT fn_i
        PRINT AT #slot_pos + 13 COLOR 7,"LV"
        PRINT AT #slot_pos + 16 COLOR 7,<>#slot_lv(#slot_i)
        option_row = 2 : option_value = #slot_r(#slot_i) : text_pos = #slot_pos + 22 : GOSUB print_option
        option_row = 3 : option_value = #slot_c(#slot_i) : text_pos = #slot_pos + 29 : GOSUB print_option
    ELSEIF #slot_i = #slot_pick THEN
        PRINT AT #slot_pos + 2 COLOR 6,"+ NEW CHARACTER"
    ELSE
        text_pos = #slot_pos : #gray_line = GRAY_NEW_CHAR : GOSUB print_gray
    END IF
    RETURN
END

draw_slot_help: PROCEDURE
    PRINT AT 200,"                    "
    IF #slot_confirm THEN
        ASM CALL say_text
        ASM DECLE $200 + 200, 7
        ASM STRING "DELETE"
        ASM DECLE 0
        #slot_i = #slot_pick : GOSUB load_slot
        text_pos = 207 : text_color = 7 : GOSUB print_name
        FOR fn_i = 1 TO 7
            IF #char_name(fn_i) = 32 THEN EXIT FOR
        NEXT fn_i
        PRINT AT 207 + fn_i COLOR 7,"?"
        RETURN
    END IF
    IF NOT (#slot_pick < char_count) THEN
        ASM CALL say_text
        ASM DECLE $200 + 200, 7
        ASM STRING "NEW CHARACTER"
        ASM DECLE 0
    END IF
    RETURN
END

' Copies slot #slot_i into the current hero variables used by the world and URLs.
load_slot: PROCEDURE
    gender = #slot_g(#slot_i) : race = #slot_r(#slot_i)
    hero_cls = #slot_c(#slot_i) : spec = #slot_s(#slot_i)
    char_level = #slot_lv(#slot_i)
    FOR fn_i = 0 TO 7
        #char_name(fn_i) = #slot_name(#slot_i * 8 + fn_i)
    NEXT fn_i
    RETURN
END

' Sets #slot_cmd from a fresh press: 1-3, SLOT_CLEAR, SLOT_ENTER (keypad), or
' SLOT_UP, SLOT_DOWN, SLOT_BUTTON (disc and side buttons).
slot_keys: PROCEDURE
    #slot_cmd = 0
    GOSUB read_pad
    IF #pad_key <> #key_last THEN
        IF #pad_key >= 1 AND #pad_key <= 3 THEN #slot_cmd = #pad_key
        IF #pad_key = KEY_CLEAR THEN #slot_cmd = SLOT_CLEAR
        IF #pad_key = KEY_ENTER THEN #slot_cmd = SLOT_ENTER
        #key_last = #pad_key
    END IF
    GOSUB read_input
    IF input_code = IN_UP THEN #slot_cmd = SLOT_UP
    IF input_code = IN_DOWN THEN #slot_cmd = SLOT_DOWN
    IF input_code = IN_BUTTON AND #slot_cmd = 0 THEN #slot_cmd = SLOT_BUTTON
    RETURN
END

' Fresh presses only; directions auto-repeat when held, the button never does.
read_input: PROCEDURE
    WAIT
    input_code = 0
    ' ENTER works like a side button everywhere (one press, no repeat).
    IF CONT.KEY = KEY_ENTER THEN
        IF #enter_down = 0 THEN #enter_down = 1 : input_code = IN_BUTTON : last_input = IN_BUTTON : held_frames = 0 : RETURN
    ELSE
        #enter_down = 0
    END IF
    ' A keypad contact (one column bit) is never the disc or a side button.
    #pad_now = (CONT1 OR CONT2) AND $FF
    #pad_raw = #pad_now AND $E0
    IF #pad_raw = $80 OR #pad_raw = $40 OR #pad_raw = $20 THEN #pad_quiet = PAD_QUIET
    IF #pad_quiet THEN
        IF #pad_raw = 0 THEN #pad_quiet = #pad_quiet - 1
        last_input = 0 : held_frames = 0
        RETURN
    END IF
    IF #pad_raw THEN
        ' Any side button selects in menus and dialogue.
        IF #pad_raw = $A0 OR #pad_raw = $60 OR #pad_raw = $C0 THEN input_code = IN_BUTTON
    ELSEIF #pad_now AND 4 THEN
        input_code = IN_UP
    ELSEIF #pad_now AND 1 THEN
        input_code = IN_DOWN
    ELSEIF #pad_now AND 8 THEN
        input_code = IN_LEFT
    ELSEIF #pad_now AND 2 THEN
        input_code = IN_RIGHT
    END IF
    IF input_code = 0 OR input_code <> last_input THEN
        last_input = input_code : held_frames = 0
        IF input_code = IN_BUTTON THEN SOUND 2,45,12 : m_fx = 3  ' a side button's tick
        RETURN
    END IF
    held_frames = held_frames + 1
    IF input_code = IN_BUTTON OR held_frames < 20 THEN input_code = 0 : RETURN
    held_frames = 14
    RETURN
END

' Reads the debounced keypad key into #pad_key, and into #pad_now the disc and
' side buttons of each controller that has shown no keypad contact (one column
' bit, as partial codes can look like the disc) for PAD_QUIET frames. So in
' dual action the keypad on one controller never stops the disc on the other.
read_pad: PROCEDURE
    #pad_key = CONT.KEY
    ASM CLRR R2
    ASM MVII #$1FE,R4
    ASM MVII #array_&PAD_Q,R3
    ASM MVII #2,R5
    ASM @@side: MVI@ R4,R0
    ASM XORI #$FF,R0
    ASM MOVR R0,R1
    ASM ANDI #$E0,R1
    ASM CMPI #$80,R1
    ASM BEQ @@key
    ASM CMPI #$40,R1
    ASM BEQ @@key
    ASM CMPI #$20,R1
    ASM BNEQ @@quiet
    ASM @@key: MVII #const_PAD_QUIET,R1
    ASM MVO@ R1,R3
    ASM @@quiet: MVI@ R3,R1
    ASM TSTR R1
    ASM BEQ @@use
    ASM DECR R1
    ASM MVO@ R1,R3
    ASM B @@next
    ' A reading counts only when it matches the last frame's: the first
    ' frame of a keypad press can read as part of its code (5 as the disc
    ' east, 7 as north) before the keypad bits arrive.
    ASM @@use: MOVR R3,R1
    ASM ADDI #2,R1
    ASM PSHR R5
    ASM MVI@ R1,R5
    ASM MVO@ R0,R1
    ASM CMPR R0,R5
    ASM PULR R5
    ASM BNEQ @@next
    ASM MOVR R0,R1
    ASM COMR R1
    ASM ANDR R1,R2
    ASM XORR R0,R2
    ASM @@next: INCR R3
    ASM DECR R5
    ASM BNEQ @@side
    ASM MVO R2,var_&PAD_NOW
    RETURN
END

' Prints the text that follows its CALL: a BACKTAB address, a color (0-7),
' then one word per character ending in 0. Returns past the text. A long
' PRINT AT costs about four words per character; this costs about one.
    ASM say_text: MVI@ R5,R4
    ASM MVI@ R5,R1
    ASM @@char: MVI@ R5,R0
    ASM TSTR R0
    ASM BEQ @@done
    ASM SUBI #32,R0
    ASM SLL R0,2
    ASM SLL R0,1
    ASM ADDR R1,R0
    ASM MVO@ R0,R4
    ASM B @@char
    ASM @@done: JR R5


' Reads "<count><18-byte records>" from FN_RX into the slots (up to three).
' char_count is 255 when the reply is malformed.
parse_characters: PROCEDURE
    char_count = 255
    digit = (PEEK(FN_RX) AND 255) - 48
    IF digit > 9 THEN RETURN
    IF reply_len <> 1 + digit * 18 THEN RETURN
    FOR #slot_i = 0 TO 2
        IF #slot_i >= digit THEN EXIT FOR
        #slot_rec = FN_RX + 1 + #slot_i * 18
        gender = (PEEK(#slot_rec + 4) AND 255) - 48
        race = (PEEK(#slot_rec + 5) AND 255) - 48
        hero_cls = (PEEK(#slot_rec + 6) AND 255) - 48
        spec = (PEEK(#slot_rec + 7) AND 255) - 48
        IF gender > 1 OR race > 2 OR hero_cls > 2 OR spec > 2 THEN RETURN
        #slot_g(#slot_i) = gender : #slot_r(#slot_i) = race
        #slot_c(#slot_i) = hero_cls : #slot_s(#slot_i) = spec
        #slot_lv(#slot_i) = ((PEEK(#slot_rec + 8) AND 255) - 48) * 10 + (PEEK(#slot_rec + 9) AND 255) - 48
        FOR fn_i = 0 TO 7
            #slot_name(#slot_i * 8 + fn_i) = PEEK(#slot_rec + 10 + fn_i) AND 255
        NEXT fn_i
    NEXT #slot_i
    char_count = digit
    IF char_count > 3 THEN char_count = 3
    RETURN
END

' Appends /{name}/enter or /{name}/delete for the hero in #char_name.
append_hero_path: PROCEDURE
    POKE FN_TX + fn_payload,47
    fn_payload = fn_payload + 1
    FOR fn_i = 0 TO 7
        IF #char_name(fn_i) = 32 THEN EXIT FOR
        POKE FN_TX + fn_payload,#char_name(fn_i)
        fn_payload = fn_payload + 1
    NEXT fn_i
    IF request_kind = ENTER_CHARACTER THEN
        FOR fn_i = 0 TO 5
            POKE FN_TX + fn_payload + fn_i,enter_suffix(fn_i)
        NEXT fn_i
        fn_payload = fn_payload + 6
    ELSE
        FOR fn_i = 0 TO 6
            POKE FN_TX + fn_payload + fn_i,delete_suffix(fn_i)
        NEXT fn_i
        fn_payload = fn_payload + 7
    END IF
    RETURN
END

enter_suffix:
    DATA 47,101,110,116,101,114   ' /enter
delete_suffix:
    DATA 47,100,101,108,101,116,101   ' /delete


edge_letters:
    DATA 78,83,87,69  ' N S W E, by IN_UP, IN_DOWN, IN_LEFT, IN_RIGHT

append_hero_query: PROCEDURE
    POKE FN_TX + fn_payload,104 : POKE FN_TX + fn_payload + 1,61  ' h=
    fn_payload = fn_payload + 2
    FOR fn_i = 0 TO 7
        IF #char_name(fn_i) = 32 THEN EXIT FOR
        POKE FN_TX + fn_payload,#char_name(fn_i) : fn_payload = fn_payload + 1
    NEXT fn_i
    RETURN
END

check_reload: PROCEDURE
    IF reply_len = 8 THEN
        FOR fn_i = 0 TO 7
            IF (PEEK(FN_RX + fn_i) AND 255) <> reselect_text(fn_i) THEN RETURN
        NEXT fn_i
        reload_area = 2 : RETURN
    END IF
    IF reply_len <> 6 THEN RETURN
    FOR fn_i = 0 TO 5
        IF (PEEK(FN_RX + fn_i) AND 255) <> reload_text(fn_i) THEN RETURN
    NEXT fn_i
    reload_area = 1
    RETURN
END

reselect_text:
    DATA 82,69,83,69,76,69,67,84  ' RESELECT
reload_text:
    DATA 82,69,76,79,65,68  ' RELOAD
blocked_text:
    DATA 66,76,79,67,75,69,68  ' BLOCKED

bolt_bitmap:
    BITMAP "00010000"
    BITMAP "00010000"
    BITMAP "00111000"
    BITMAP "11111110"
    BITMAP "00111000"
    BITMAP "00010000"
    BITMAP "00010000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "01000100"
    BITMAP "00111000"
    BITMAP "00111000"
    BITMAP "00111000"
    BITMAP "01000100"
    BITMAP "00000000"
    BITMAP "00000000"
    ' GRAM 36-37: a fishing float with its tip above the surface.
    BITMAP "00000000"
    BITMAP "00010000"
    BITMAP "00010000"
    BITMAP "00111000"
    BITMAP "00010000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00010000"
    BITMAP "00010000"
    BITMAP "00111000"
    BITMAP "00010000"
    BITMAP "00000000"
    BITMAP "00000000"
    ' GRAM 38: silhouette used to mark a catch in its rarity color.
    BITMAP "00000000"
    BITMAP "00011000"
    BITMAP "10111100"
    BITMAP "11111010"
    BITMAP "11111110"
    BITMAP "10111100"
    BITMAP "00010000"
    BITMAP "00000000"
rarity_cards:
    ' Wire codes: empty, gray, white, blue, purple, gold, green.
    DATA 0,$1930,$0937,$0931,$1935,$0936,$0935
fx_deltas:
    DATA -20,20,-1,1

fill_bits:
    DATA 0,128,192,224,240,248,252,254,255
gauge_chars:
    ' Blank top row, then five rows of digits 0-9, H, E or space.
    DATA $7000,$5050,$7050
    DATA $2000,$2060,$7020
    DATA $7000,$2010,$7040
    DATA $7000,$2010,$7010
    DATA $5000,$7050,$1010
    DATA $7000,$6040,$7010
    DATA $7000,$6040,$7050
    DATA $7000,$2010,$2020
    DATA $7000,$7050,$7050
    DATA $7000,$7050,$7010
    DATA $5000,$7050,$5050
    DATA $7000,$6040,$7040
    DATA 0,0,0

xp_query:
    DATA 63,120,112,61,49  ' ?xp=1
fight_query:
    DATA 63,102,105,103,104,116,61,49
audio_query:
    DATA 38,97,117,100,105,111,61,49  ' &audio=1
    DATA 38,111,114,100,101,114,61,49  ' &order=1
    DATA 38,101,108,105,116,101,61,49,38  ' &elite=1&
    DATA 98,61,49,38  ' b=1& (bodies on the ground)
    DATA 110,61,49,38  ' n=1& (harvest spots)
    DATA 107,61,49,38  ' k=1& (combat flag)
    DATA 112,61,49,38  ' p=1& (party vitals)
    DATA 102,61,49,38  ' f=1& (full health and energy)
    DATA 119,61,49,38  ' w=1& (six-letter names)
    DATA 108,61,49,38  ' l=1& (light radii)
    DATA 103,61,49,38  ' g=1& (bosses and healers marked)

rarity_query:
    DATA 63,114,97,114,105,116,121,61,49   ' ?rarity=1
default_server:
    DATA 104,116,116,112,58,47,47,49,50,55,46,48,46,48,46,49,58,56,48,48,48

path_text:  ' each path follows /v1/ (api_post writes the prefix)
    DATA 112,108,97,121,101,114,115   ' players
    DATA 112,108,97,121   ' play
    DATA 114,101,97,108,109,115   ' realms
    DATA 99,104,97,114,97,99,116,101,114,115   ' characters
    DATA 109,97,112   ' map
    DATA 103,97,116,101   ' gate
    DATA 99,114,111,115,115   ' cross
    DATA 102,105,103,117,114,101,115   ' figures
    DATA 111,98,106,101,99,116,115   ' objects
    DATA 116,97,108,107   ' talk
    DATA 97,99,99,101,112,116   ' accept
    DATA 106,111,117,114,110,97,108   ' journal
    DATA 113,117,101,115,116   ' quest
    DATA 97,98,97,110,100,111,110   ' abandon
    DATA 115,104,101,101,116   ' sheet
    DATA 105,110,118,101,110,116,111,114,121   ' inventory
    DATA 105,116,101,109,47,117,115,101   ' item/use
    DATA 105,116,101,109,47,100,105,115,99,97,114,100   ' item/discard
    DATA 112,114,111,102,101,115,115,105,111,110,115,63,116,61,49   ' professions?t=1
    DATA 99,108,111,99,107   ' clock
    DATA 100,105,115,99,111,118,101,114,121   ' discovery
    DATA 99,111,114,112,115,101   ' corpse
    DATA 115,99,114,101,101,110   ' screen
    DATA 115,97,121               ' say
    DATA 112,97,114,116,121       ' party
    DATA 104,111,109,101           ' home
    DATA 115,105,103,110,115       ' signs
path_start:
    DATA 0,0,0,11,11,17,17,27,30,34,39,46,53,57,63,70,75,82,87,96,104,116,17,17,131,136,145,151,157,160,165,169
path_len:
    DATA 7,4,4,6,6,10,10,3,4,5,7,7,4,6,7,5,7,5,9,8,12,15,10,10,5,9,6,6,3,5,4,5
page_divisor:
    DATA 10000,1000,100,10,1

' Day ground color per area id: dark green grass (training grounds, village,
' lake shore), gray courtyard stone, olive forest floor. Others use grass.
area_ground:
    ' Graveyard (6) is gray. The four forest rooms share olive ground.
    DATA 4,4,8,4,11,4,8,11,11,11

' Ground, path, wall, tree, water, fountain, door, gate and training dummy.
tile_words:
    DATA $0000,$08B3,$1880,$088A,$0891,$1899,$08A3,$08AB,$08BB

' Figure codes: terrain, elder (white), wolf or rat (gray), warrior (yellow).
figure_words:
    DATA 0,$08C7,$18C8,$0856

figure_bitmaps:
    INCLUDE "village_elder.bas"
wolf_bitmap:
    INCLUDE "forest_wolf.bas"
rat_bitmap:
    INCLUDE "cellar_rat.bas"
ghost_bitmap:
    INCLUDE "ghost.bas"

grave_bitmaps:
    ' GRAM 59: headstone. 60: cross. 61: statue on a plinth. 62: the angel.
    BITMAP "00111100"
    BITMAP "01111110"
    BITMAP "01111110"
    BITMAP "01011010"
    BITMAP "01111110"
    BITMAP "01111110"
    BITMAP "01111110"
    BITMAP "11111111"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "01111110"
    BITMAP "01111110"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "01111110"
    BITMAP "00011000"
    BITMAP "10111101"
    BITMAP "11111111"
    BITMAP "01111110"
    BITMAP "00111100"
    BITMAP "00111100"
    BITMAP "01111110"
    BITMAP "11111111"
    BITMAP "00111100"
    BITMAP "00000000"
    BITMAP "00011000"
    BITMAP "11011011"
    BITMAP "11111111"
    BITMAP "01111110"
    BITMAP "00111100"
    BITMAP "01111110"

bridge_bitmaps:
    ' GRAM 59-60: planks and side rails. 61-62: upright braced panels.
    BITMAP "11011111"
    BITMAP "10011111"
    BITMAP "11011111"
    BITMAP "11000000"
    BITMAP "11011111"
    BITMAP "10011111"
    BITMAP "11011111"
    BITMAP "11000000"
    BITMAP "11111011"
    BITMAP "11111001"
    BITMAP "11111011"
    BITMAP "00000011"
    BITMAP "11111011"
    BITMAP "11111001"
    BITMAP "11111011"
    BITMAP "00000011"
    BITMAP "11111111"
    BITMAP "11001001"
    BITMAP "10101001"
    BITMAP "10011001"
    BITMAP "10001101"
    BITMAP "10001011"
    BITMAP "10001001"
    BITMAP "11111111"
    BITMAP "11111111"
    BITMAP "10010011"
    BITMAP "10010101"
    BITMAP "10011001"
    BITMAP "10110001"
    BITMAP "11010001"
    BITMAP "10010001"
    BITMAP "11111111"

bridge_words:
    DATA 0,0,$09E3,$09DB,$09F3,$09EB

hero_wall_bitmaps:
    ' The fallback hero uses only card 0. Class figures start at card 10.
    BITMAP "01110000"
    BITMAP "01110000"
    BITMAP "00100000"
    BITMAP "11111000"
    BITMAP "10101000"
    BITMAP "01010000"
    BITMAP "01010000"
    BITMAP "00000000"

    ' GRAM 1-3: capped left, middle and capped right. 4-6: their upper
    ' courses. Rows are packed low byte first, two per word.
    DATA $81FF,$FF81,$9090,$FF90
    DATA $01FF,$FF01,$1010,$FF10
    DATA $02FE,$FE02,$1212,$FE12
    DATA $81FF,$8181,$90FF,$9090
    DATA $01FF,$0101,$10FF,$1010
    DATA $02FE,$0202,$12FE,$1212
    ' GRAM 7-9: left corner, side wall, side wall above a gate or corner.
    DATA $82FF,$FF82,$9292,$FF92
    DATA $8282,$FE82,$9292,$FE92
    DATA $8282,$FE82,$9292,$9292

' GRAM 10-15 in character-menu order. Each standing pose is followed by its stride.
class_bitmaps:
    INCLUDE "warrior.bas"
    INCLUDE "warrior_step.bas"
    INCLUDE "priest.bas"
    INCLUDE "priest_step.bas"
    INCLUDE "mage.bas"
    INCLUDE "mage_step.bas"

' GRAM 16-23: wall, tree, water, fountain, door, gate, path, training dummy.
tile_bitmaps:
    ' A single stone also closes the right corners in the last visible column.
    BITMAP "11111110"
    BITMAP "10000010"
    BITMAP "10000010"
    BITMAP "11111110"
    BITMAP "10010010"
    BITMAP "10010010"
    BITMAP "10010010"
    BITMAP "11111110"

    BITMAP "00111100"
    BITMAP "01111110"
    BITMAP "11111111"
    BITMAP "11111111"
    BITMAP "01111110"
    BITMAP "00111100"
    BITMAP "00011000"
    BITMAP "00011000"

water_tiles:
    BITMAP "11111111"
    BITMAP "11000111"
    BITMAP "11111011"
    BITMAP "11111111"
    BITMAP "11111111"
    BITMAP "11111100"
    BITMAP "11111111"
    BITMAP "11111111"

    BITMAP "00011000"
    BITMAP "01011010"
    BITMAP "10011001"
    BITMAP "00011000"
    BITMAP "00111100"
    BITMAP "11111111"
    BITMAP "10000001"
    BITMAP "11111111"

    ' Arched doors with a square frame against the masonry.
    BITMAP "11111111"
    BITMAP "10111101"
    BITMAP "11000011"
    BITMAP "11011011"
    BITMAP "11011011"
    BITMAP "11011111"
    BITMAP "11011011"
    BITMAP "11111111"

    BITMAP "11111111"
    BITMAP "10100101"
    BITMAP "10100101"
    BITMAP "11111111"
    BITMAP "10100101"
    BITMAP "10100101"
    BITMAP "10100101"
    BITMAP "11111111"

    BITMAP "11111111"
    BITMAP "11011111"
    BITMAP "11111111"
    BITMAP "11111101"
    BITMAP "11111111"
    BITMAP "10111111"
    BITMAP "11111111"
    BITMAP "11111011"

dummy_bitmap:
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "01111110"
    BITMAP "00011000"
    BITMAP "00111100"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00111100"

    ' Text and letter data in the $C040-$CFFF window (part of the JLP 42K map;
    ' $C000-$C03F mirrors the STIC, so never start below $C040).
' After about a second of loading, the moth flies over the old room, which
' stays on screen until the push slides the new room in.
door_slow: PROCEDURE
    IF #moth_loading THEN RETURN
    #push_wait = #push_wait + 1
    IF #push_wait < 60 THEN RETURN
    #moth_loading = 1 : #moth_t = 0
    RETURN
END

' Slide the new room (#new_map) in from #push_dir, pushing the old one
' (#old_map) out: a card row per step up or down, two columns sideways.
push_rooms: PROCEDURE
    #psrc = VARPTR #new_map(0) : #pdst = #psrc : GOSUB save_parity
    IF #push_dir <= IN_DOWN THEN #pn = 11 ELSE #pn = 10
    FOR #pk = 1 TO #pn
        ' Compose off-screen, then copy it in one go ahead of the beam.
        #pdst = VARPTR #mix_map(0) : #pprev = 0
        FOR #pr = 0 TO 10
            #prow = #pr * 20
            IF #push_dir = IN_UP THEN
                IF #pr < #pk THEN #psrc = VARPTR #new_map(#prow + (11 - #pk) * 20) ELSE #psrc = VARPTR #old_map(#prow - #pk * 20)
                #plen = 20 : GOSUB push_copy
            ELSEIF #push_dir = IN_DOWN THEN
                IF #pr < 11 - #pk THEN #psrc = VARPTR #old_map(#prow + #pk * 20) ELSE #psrc = VARPTR #new_map(#prow - (11 - #pk) * 20)
                #plen = 20 : GOSUB push_copy
            ELSEIF #push_dir = IN_LEFT THEN
                #psrc = VARPTR #new_map(#prow + 20 - #pk * 2) : #plen = #pk * 2 : GOSUB push_copy
                #psrc = VARPTR #old_map(#prow) : #plen = 20 - #pk * 2 : GOSUB push_copy
            ELSE
                #psrc = VARPTR #old_map(#prow + #pk * 2) : #plen = 20 - #pk * 2 : GOSUB push_copy
                #psrc = VARPTR #new_map(#prow) : #plen = #pk * 2 : GOSUB push_copy
            END IF
        NEXT #pr
        IF #inn_exterior AND #pk = 1 THEN DEFINE 56,2,roof_ends
        WAIT
        ASM MVII #array_&MIX_MAP,R4
        ASM MVII #$214,R5
        ASM MVII #220,R2
        ASM @@blit: MVI@ R4,R0
        ASM MVO@ R0,R5
        ASM DECR R2
        ASM BNEQ @@blit
        WAIT : WAIT
    NEXT #pk
    RETURN
END

' Copies 220 map cards from #psrc to #pdst, turning each card's stack-advance
' bit ($2000) into the room's absolute color there: $2000 for ground, 0 for
' black. Then rows from two rooms can be joined without losing their colors.
save_parity: PROCEDURE
    ASM MVI var_&PSRC,R4
    ASM MVI var_&PDST,R5
    ASM CLRR R1
    ASM MVII #220,R2
    ASM @@card: MVI@ R4,R0
    ASM MOVR R0,R3
    ASM ANDI #$2000,R3
    ASM XORR R3,R1
    ASM ANDI #$DFFF,R0
    ASM XORR R1,R0
    ASM MVO@ R0,R5
    ASM DECR R2
    ASM BNEQ @@card
    RETURN
END

' Copies #plen cards from #psrc to the screen at #pdst, turning absolute
' colors back into stack advances against the card before (#pprev).
push_copy: PROCEDURE
    ASM MVI var_&PSRC,R4
    ASM MVI var_&PDST,R5
    ASM MVI var_&PPREV,R1
    ASM MVI var_&PLEN,R2
    ASM TSTR R2
    ASM BEQ @@done
    ASM @@card: MVI@ R4,R0
    ASM MOVR R0,R3
    ASM ANDI #$2000,R3
    ASM XORR R3,R1
    ASM ANDI #$DFFF,R0
    ASM XORR R1,R0
    ASM MVO@ R0,R5
    ASM MOVR R3,R1
    ASM DECR R2
    ASM BNEQ @@card
    ASM MVO R1,var_&PPREV
    ASM MVO R5,var_&PDST
    ASM @@done: NOP
    RETURN
END

    ASM ORG $C040

' Show the stride pose through the middle four pixels of each eight-pixel step.
walking_hero_card: PROCEDURE
    GOSUB hero_card
    IF #hero_class(eh) < 6 THEN #ecard = #ecard + ((#walk_phase AND 4) * 2)
    RETURN
END


overlay_art: PROCEDURE
    #room_art(ecell) = #ecard
    #room_art(NEAR_DARK + ecell) = #ecard : #room_art(FAR_DARK + ecell) = #ecard
    RETURN
END


level_line: PROCEDURE
    #lc = level_no
    POKE $7FFF,$7A54 : GOSUB p4_level_line : POKE $7FFF,$7A51
    RETURN
END


three_digits: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_three_digits : POKE $7FFF,$7A51
    RETURN
END


' Messages stack at the lower left: the newest on the bottom row, older ones
' pushed up, at most four. All of them go three seconds after the last push.
' Each cell keeps its color-stack bit so the room's lighting stays in step.
push_notice: PROCEDURE
    ' The same message again while it still shows only keeps it up longer.
    IF #msg_count THEN
        #pr = 0
        FOR #pk = 0 TO 9 : IF #msg_text(30 + #pk) <> #notice_text(#pk * 2) + #notice_text(#pk * 2 + 1) * 256 THEN #pr = 1
        NEXT #pk
        IF #pr = 0 AND #msg_ink(3) = #notice_color THEN #notice_frames = 180 : RETURN
    END IF
    ' Two characters per word: JLP RAM is nearly full.
    FOR #pk = 0 TO 29 : #msg_text(#pk) = #msg_text(#pk + 10) : NEXT #pk
    FOR #pk = 0 TO 9 : #msg_text(30 + #pk) = #notice_text(#pk * 2) + #notice_text(#pk * 2 + 1) * 256 : NEXT #pk
    #msg_ink(0) = #msg_ink(1) : #msg_ink(1) = #msg_ink(2) : #msg_ink(2) = #msg_ink(3) : #msg_ink(3) = #notice_color
    IF #msg_count < 4 THEN #msg_count = #msg_count + 1
    #notice_frames = 180 : GOSUB show_notices
    RETURN
END


' Paint the stack: newest on the bottom row, or one row up (three at most)
' while a corner box (ENTER?, JOIN PARTY?, the chat strip) holds that row.
show_notices: PROCEDURE
    GOSUB clear_bottom_notice
    #msg_base = 220 : IF #box_up THEN #msg_base = 200 : IF #msg_count > 3 THEN #msg_count = 3
    #notice_at = #msg_base + 20 - #msg_count * 20 : #msg_last = #msg_base - 1
    GOSUB notice_letters
    RETURN
END


' The notices' letters. Also after a relight (publish_light): its writes
' would otherwise leave the darkness's color, or the ground, on letters.
notice_letters: PROCEDURE
    FOR #qi = 0 TO #msg_count - 1
        #pk = (3 - #qi) * 10 : text_pos = #msg_base - #qi * 20 : text_color = #msg_ink(3 - #qi)
        FOR ei = 0 TO 19
            #mc = #msg_text(#pk + ei / 2) : IF ei AND 1 THEN #mc = #mc / 256 ELSE #mc = #mc AND 255
            #notice_text(ei) = #mc
        NEXT ei
        #notice_len = 0
        FOR ei = 0 TO 19 : IF #notice_text(ei) <> 32 THEN #notice_len = ei + 1
        NEXT ei
        IF #notice_len THEN
            FOR ei = 0 TO #notice_len - 1
                POKE $0200 + text_pos + ei,(PEEK($0200 + text_pos + ei) AND $2000) + #notice_text(ei) * 8 - 256 + text_color
            NEXT ei
        END IF
    NEXT #qi
    RETURN
END


append_number: PROCEDURE  ' "/n" or "/nn" for 10-99
    IF url_coord < 10 THEN
        POKE FN_TX + fn_payload, 47 : POKE FN_TX + fn_payload + 1, 48 + url_coord : fn_payload = fn_payload + 2
    ELSE
        POKE FN_TX + fn_payload, 47 : POKE FN_TX + fn_payload + 1, 48 + url_coord / 10
        POKE FN_TX + fn_payload + 2, 48 + url_coord % 10 : fn_payload = fn_payload + 3
    END IF
    RETURN
END


' ---- Remote walk playback (expansion ROM) -----------------------------------
' First sight, a departure, or a discontinuity. Release only this hero's sprite.
place_peer: PROCEDURE
    IF #depth(rh) THEN #peers_walking = #peers_walking - 1
    #depth(rh) = 0 : #head(rh) = 0 : #stride(rh) = 0
    #arrival_dir(rh) = 0 : #warm(rh) = 0
    ra = #peer_mob(rh)
    IF ra THEN SPRITE ra,0 : #owner(ra) = ABSENT : #peer_mob(rh) = 0
    #old_cell = #shown(rh) : #shown(rh) = #new_cell
    #feet(rh) = #new_cell : #tail_cell(rh) = #new_cell
    IF #old_cell <> ABSENT THEN ecell = #old_cell : GOSUB draw_cell
    IF #new_cell <> ABSENT THEN
        #px(rh) = (#new_cell % 20) * 8 : #py(rh) = (#new_cell / 20) * 8
        ecell = #new_cell : GOSUB draw_cell
        IF #area_tiles(#new_cell) = 1 THEN GOSUB peer_road
    END IF
    RETURN
END

' A Charge or Blink moved the hero #result - 10 cards the way it attacked:
' slide there (step_local) and send that card from now on.
hero_jump: PROCEDURE
    ecell = me_row * 20 + me_col
    POKE $7FFF,$7A55 : GOSUB p5_hero_jump : POKE $7FFF,$7A51
    GOSUB draw_cell
    IF #night THEN GOSUB start_relight
    RETURN
END

voice_test: PROCEDURE
    POKE $7FFF,$7A5F : page_now = 15
    GOSUB p15_voice_test
    page_now = 0 : POKE $7FFF,$7A51
    RETURN
END

screen_view: PROCEDURE
    POKE $7FFF,$7A56 : page_now = 6
    GOSUB p6_screen_view
    page_now = 0 : POKE $7FFF,$7A51
    RETURN
END

' Network calls run with page 1 in (their helpers' trampolines return to
' page 1), then switch back to the page that called (page_now: 2 the sale
' screen, 6 the screen viewer).
api_post: PROCEDURE
    IF page_now THEN POKE $7FFF,$7A51
    GOSUB api_post_raw
    IF page_now THEN POKE $7FFF,$7A50 + page_now
    RETURN
END


api_close: PROCEDURE
    fn_cmd = $43 : fn_nparams = 0 : fn_payload = 0
    GOSUB fuji_call
    RETURN
END

' Short jingles on channel C (#jingle: 1 the coins of a sale, 2 loot),
' a frame at a time: from sound_frame in the world, or in a WAIT loop.
jingle_frame: PROCEDURE
    ' Called by music_isr every frame: it uses only its own #m_jw.
    #jingle_t = #jingle_t + 1
    IF #jingle_t > jingle_len(#jingle - 1) THEN #jingle = 0 : #jingle_t = 0 : SOUND 2,1,0 : RETURN
    #m_jw = jingle_notes(jingle_start(#jingle - 1) + #jingle_t - 1)
    SOUND 2,#m_jw / 16,#m_jw AND 15
    RETURN
END

' Waits for the sale's cha-ching before going back to the SELL list.
coin_jingle: PROCEDURE
    #jingle_t = 0 : #jingle = 1 : #sale_pending = 0
    WHILE #jingle : WAIT : WEND
    RETURN
END

' Monster #wi's card: gray wolves, black rats on stone, white ghosts and
' green healers in the Haunted Cellar (areas 38-49), a gold Fenris or boss.
monster_art: PROCEDURE
    #wolf_art = figure_words(2)
    IF #room_ground = 8 THEN #wolf_art = $08C8
    IF area_id >= 38 THEN
        #wolf_art = $08CF
        IF #wi < 16 THEN IF #heal_lo AND bit_of(#wi) THEN #wolf_art = $08CD
        IF #wi >= 16 THEN IF #heal_hi AND bit_of(#wi - 16) THEN #wolf_art = $08CD
    END IF
    IF #wi = #fenris THEN #wolf_art = $08CE
    RETURN
END
bit_of:
    DATA 1,2,4,8,16,32,64,128,256,512,1024,2048,4096,8192,16384,32768

' Feed the Intellivoice's FIFO from the clip or allophone being spoken:
' #v_len words at #v_ptr in page v_page (5 for the allophone greetings, 7
' and up for NPC clips), then switch page v_back back in for the caller.
' After the data, address 0 tells the SP0256 to speak from the FIFO; an
' allophone greeting then moves on to its next sound (page 5's tables).
voice_feed: PROCEDURE
    ' If the main loop stopped calling here for a while (a long screen), the
    ' FIFO may have run dry mid-word: reset it and drop the greeting rather
    ' than let the SP0256 read garbage.
    IF ((FRAME - v_last) AND 255) > 20 THEN POKE $0081,$0400 : #voice_at = 0 : #v_len = 0 : v_need = 0 : RETURN
    v_last = FRAME
    IF #v_len THEN
        POKE $7FFF,$7A50 + v_page
        WHILE #v_len
            IF PEEK($0081) AND $8000 THEN GOTO voice_full
            POKE $0081,PEEK(#v_ptr) : #v_ptr = #v_ptr + 1 : #v_len = #v_len - 1
        WEND
voice_full:
        POKE $7FFF,$7A50 + v_back
    END IF
    IF (PEEK($0080) AND $8000) = 0 THEN RETURN
    IF v_need THEN POKE $0080,0 : v_need = 0 : RETURN
    IF #v_len THEN RETURN
    IF v_page <> 5 THEN #voice_at = 0 : RETURN  ' a clip is one long sound
    v_c = greet_sounds(#voice_at - 1)
    IF v_c = 255 THEN #voice_at = 0 : RETURN
    #voice_at = #voice_at + 1
    #v_ptr = greet_allo(v_c)
    #v_len = PEEK(#v_ptr) : #v_ptr = #v_ptr + 1 : v_need = 1
    RETURN
END

' The trip Home: a rising, sparkling sweep (jingle 5), waited out.
hearth_jingle: PROCEDURE
    #jingle_t = 0 : #jingle = 5
    WHILE #jingle : WAIT : WEND
    RETURN
END

' A finished quest's page lists its XP ("100 XP"): the triumphant jingle.
quest_done_check: PROCEDURE
    FOR #pk = 21 TO 77
        IF #dialog_text(#pk) = 32 AND #dialog_text(#pk + 1) = 88 AND #dialog_text(#pk + 2) = 80 THEN
            IF #dialog_text(#pk - 1) >= 48 AND #dialog_text(#pk - 1) <= 57 THEN #jingle_t = 0 : #jingle = 4 : RETURN
        END IF
    NEXT #pk
    RETURN
END

jingle_notes:
    DATA 1148,1146,1144,781,780,779,778,777,776,774,772,770  ' cha-ching
    DATA 1706,1705,1704,1355,1354,1353,1148,1147,1145,1143,1141,1139  ' loot: a rising C, E, G
    DATA 1532,1532,1531,1531,1520,1532,1532,1531,1531,1520,1148,1148,1147,1147,1146,1037  ' a quest accepted: D, D, G, A
    DATA 1037,1036,1036,1035,1035,1034,1034,1033,1033,1032,1032,1031,1031,1030,1030
    DATA 1724,1724,1723,1723,1722,1372,1372,1371,1371,1370,1148,1148,1147,1147,1146,862  ' a quest done: C, E, G, high C
    DATA 862,861,861,860,860,859,859,858,858,857,857,856,856,855,855,854
    DATA 854,853,853,852,852
    DATA 4813,3117,4541,2941,4285,2093,4045,2637,3837,2477,3613,1757,3421,2221,3229,2093  ' the trip Home: a rising shimmer
    DATA 3053,1485,2877,1869,2717,1773,2573,1261,2429,1581,2301,1485,2173,1053,2045,1325
    DATA 1933,1261,1837,893,1725,1117,1629,1069,1549,749,1469,957,1373,893,1308,636
    DATA 1227,795,1162,762,1097,537,1032,664,983,631,918,454,869,565,820,532
    DATA 771,371
jingle_start:
    DATA 0,12,24,55,92
jingle_len:
    DATA 12,12,31,37,66



' A short rising blip. The old room stays on screen and is saved for the push
' into the next one; the moth only shows if loading is slow (door_slow),
' flying over the old room.
start_door: PROCEDURE
    GOSUB door_restore
    FOR #di = 12 TO 1 STEP -1 : WAIT : SOUND 2,#di * 16 + 60,#di : NEXT #di
    SOUND 2,1,0
    GOSUB reset_world
    ' The old room goes black at once; the next one slides in over it.
    FOR #di = 0 TO 219 : #old_map(#di) = 0 : POKE $214 + #di,0 : NEXT #di
    ' The next room comes in from the gate's side: north from the top.
    #push_dir = IN_UP
    IF gate_row = 10 OR (area_id = COPPER_BELL AND gate_row = 9) THEN #push_dir = IN_DOWN
    IF gate_col = 0 THEN #push_dir = IN_LEFT
    IF gate_col = 19 THEN #push_dir = IN_RIGHT
    IF edge_dir THEN #push_dir = edge_dir
    #door_pending = 1 : #push_wait = 0
    RETURN
END

' Once a frame in the world: the music button, the moth's wings and the
' NPC greetings (page 5). A greeting's words go in the messages here, since
' page-5 code can't draw.
music_frame: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_music_frame : POKE $7FFF,$7A51
    IF greet_say THEN greet_say = 0 : #notice_color = 7 : GOSUB push_notice
    RETURN
END

find_detour: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_find_detour : POKE $7FFF,$7A51
    RETURN
END

try_corner: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_try_corner : POKE $7FFF,$7A51
    RETURN
END

choose_peer_sprites: PROCEDURE
    POKE $7FFF,$7A55 : GOSUB p5_choose_peer_sprites : POKE $7FFF,$7A51
    RETURN
END

' The music, played by the interrupt each frame (ON FRAME GOSUB, set when
' the title starts) so its timing never depends on the main loop. Voices A
' and B at half volume: a note starts at 8 and fades one step every three
' frames. Everything it reads is unpaged, since the interrupt can come while
' any page is switched in; it uses only its own variables.
music_isr: PROCEDURE
    ' A side button's tick (read_input) ends after three frames.
    IF m_fx THEN m_fx = m_fx - 1 : IF m_fx = 0 THEN SOUND 2,,0
    IF #jingle THEN GOSUB jingle_frame
    IF music_off THEN
        IF m_sound THEN m_sound = 0 : SOUND 0,1,0 : SOUND 1,1,0
        RETURN
    END IF
    m_sound = 1
    IF m_tick THEN m_tick = m_tick - 1
    IF m_tick = 0 THEN
        m_tick = 12
        IF song_steps(m_step) / 256 THEN note_a = song_steps(m_step) / 256 : vol_a = 8 : sub_a = 3
        IF song_steps(m_step) AND 255 THEN note_b = song_steps(m_step) AND 255 : vol_b = 8 : sub_b = 3
        m_step = m_step + 1 : IF m_step >= 96 THEN m_step = 0
    END IF
    sub_a = sub_a - 1 : IF sub_a = 0 THEN sub_a = 3 : IF vol_a THEN vol_a = vol_a - 1
    sub_b = sub_b - 1 : IF sub_b = 0 THEN sub_b = 3 : IF vol_b THEN vol_b = vol_b - 1
    SOUND 0,song_periods(note_a),vol_a
    SOUND 1,song_periods(note_b),vol_b
    RETURN
END

' The song (Inty Music Box, "haunting fantasy minor"): 96 steps of 12
' frames, a note index per voice (A high byte, B low byte; 0 holds the note).
' Unpaged: music_isr reads it during the interrupt.
song_steps:
    DATA 2818,7,5,3335,3842,7,3591,7,3336,5,2,5,2824,5,2818,5
    DATA 3329,6,2819,3078,3329,6,6,6,3847,4,3585,4,3335,4,2305,4
    DATA 2818,7,3333,7,3842,7,2567,4103,3848,5,3330,5,3080,5,3330,5
    DATA 3585,6,2563,6,3329,6,3334,6,3847,4,2817,4,3591,4,3329,4
    DATA 2818,7,3333,7,3842,7,4359,7,4104,5,3842,5,3336,5,3330,5
    DATA 3073,6,2819,6,2817,6,6,6,3330,7,3077,7,2818,7,2309,7
' PSG periods of the song's notes, lowest first (C2 D2 D2# E2 F2 G2 A2 A2# A4 C5 D5 E5 F5 G5 A5 A5# C6).
song_periods:
    DATA 0,1710,1524,1438,1357,1281,1141,1017,960,254,214,190,170,160,143,127,120,107


wolf_art: PROCEDURE
    FOR #wi = 0 TO #wolf_count - 1
        IF #wolves(#wi) = ecell THEN
            ' The lake's lone wolf uses a sprite in light, normal eyes in shadow.
            ' So does a wolf that is sliding to its card or standing on a road
            ' while mob_sprites has a sprite for it (#wolf_spr): the card shows
            ' the ground, as under a hero.
            IF area_id <> GROBERS_LAKE AND #wolf_spr(#wi) = 0 THEN
                GOSUB monster_art : #room_art(ecell) = #wolf_art
            END IF
            IF race = 1 THEN #room_art(NEAR_DARK + ecell) = EYES_CARD
            RETURN
        END IF
    NEXT #wi
    RETURN
END


' NIGHT FALLS UPON / THE LAND, or THE SUN HAS RETURNED, in the message stack
' (their text is with the fishing lines in page 4).
sky_notice: PROCEDURE
    #lc = sky_say : sky_say = 0
    IF #lc = 2 THEN
        #fish_label = 8 : GOSUB fish_text : GOSUB push_notice
        #fish_label = 9
    ELSE
        #fish_label = 10
    END IF
    GOSUB fish_text : GOSUB push_notice
    RETURN
END


fetch_clock: PROCEDURE
    request_kind = LOAD_CLOCK
    GOSUB api_post
    #clock_night = #night
    IF fn_ok THEN
        IF reply_len = 5 THEN #clock_night = (PEEK(FN_RX) AND 255) = 78
        GOSUB api_close
    END IF
    IF #clock_night THEN #clock_night = 1
    ' The realm's own nightfall and dawn are announced (not the first look).
    IF sky_night <> #clock_night + 1 THEN
        IF sky_night <> 0 AND #spirit = 0 THEN sky_say = 1 + #clock_night
        sky_night = #clock_night + 1  ' 0 until the first look
    END IF
    IF #inside_inn OR area_id = TRAINERS_HALL OR area_id >= 19 THEN #clock_night = 0  ' Indoor lighting.
    IF area_id = BASEMENT THEN #clock_night = 1  ' The cellar is always dark.
    IF #spirit THEN #clock_night = 0
    IF #clock_night <> #night THEN
        #night = #clock_night
        IF in_world AND local_ready THEN GOSUB relight
    END IF
    RETURN
END


append_fight: PROCEDURE
    POKE $7FFF,$7A54 : GOSUB p4_append_fight : POKE $7FFF,$7A51
    RETURN
END







gray_font:
    ' +
    BITMAP "00000000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "01111110"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00000000"
    BITMAP "00000000"
    ' N
    BITMAP "01100110"
    BITMAP "01110110"
    BITMAP "01111110"
    BITMAP "01101110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "00000000"
    ' E
    BITMAP "01111110"
    BITMAP "01100000"
    BITMAP "01100000"
    BITMAP "01111100"
    BITMAP "01100000"
    BITMAP "01100000"
    BITMAP "01111110"
    BITMAP "00000000"
    ' W
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01111110"
    BITMAP "01111110"
    BITMAP "01111110"
    BITMAP "01100110"
    BITMAP "00000000"
    ' C
    BITMAP "00111100"
    BITMAP "01100110"
    BITMAP "01100000"
    BITMAP "01100000"
    BITMAP "01100000"
    BITMAP "01100110"
    BITMAP "00111100"
    BITMAP "00000000"
    ' H
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01111110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "00000000"
    ' A
    BITMAP "00111100"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01111110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "00000000"
    ' R
    BITMAP "01111100"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "01111100"
    BITMAP "01111000"
    BITMAP "01101100"
    BITMAP "01100110"
    BITMAP "00000000"
    ' T
    BITMAP "01111110"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00000000"



append_npc_query: PROCEDURE
    IF #npc_query = 1 THEN
        FOR fn_i = 0 TO 6
            POKE FN_TX + fn_payload, npc_menu_query(fn_i) : fn_payload = fn_payload + 1
        NEXT fn_i
    ELSEIF #npc_query >= 2 THEN
        POKE FN_TX + fn_payload,63 : POKE FN_TX + fn_payload + 1,113
        POKE FN_TX + fn_payload + 2,61 : fn_payload = fn_payload + 3
        FOR fn_i = 0 TO 11
            POKE FN_TX + fn_payload,#quest_choice(fn_i) : fn_payload = fn_payload + 1
        NEXT fn_i
        GOSUB append_sale_quantity
    END IF
    RETURN
END
npc_menu_query:
    DATA 63,109,101,110,117,61,49    ' ?menu=1

quest_picker: PROCEDURE
    #npc_rows = 1
    IF #dialog_text(40) <> 32 THEN #npc_rows = 2
    IF #dialog_text(60) <> 32 THEN #npc_rows = 3
    #menu_release = 1 : idle_frames = 0
    IF #dialog_page OR #dialog_text(116) = 49 THEN
        ASM CALL say_text
        ASM DECLE $200 + 200, 2
        ASM STRING "LEFT/RIGHT: PAGE"
        ASM DECLE 0
    END IF
    GOSUB picker_prompt
quest_picker_draw:
    FOR cell = 0 TO 79
        text_pos = cell : text_color = 6
        IF cell >= 20 THEN
            text_pos = cell + 40 : text_color = 7
            IF cell / 20 = #dialog_pick + 1 THEN text_color = 6
        END IF
        key_char = #dialog_text(cell) : GOSUB print_char
    NEXT cell
    IF #dialog_pick = #npc_rows THEN PRINT AT 140 COLOR 6,"BACK" ELSE PRINT AT 140 COLOR 7,"BACK"
quest_picker_wait:
    GOSUB modal_input
    IF reload_area THEN RETURN
    IF input_code = IN_CLOSE_MENU OR CONT.KEY = KEY_CLEAR THEN #npc_query = 0 : RETURN
    IF input_code = IN_UP AND #dialog_pick > 0 THEN #dialog_pick = #dialog_pick - 1 : GOTO quest_picker_draw
    IF input_code = IN_DOWN AND #dialog_pick < #npc_rows THEN #dialog_pick = #dialog_pick + 1 : GOTO quest_picker_draw
    IF input_code = IN_LEFT AND #dialog_page > 0 THEN #dialog_page = #dialog_page - 1 : RETURN
    IF input_code = IN_RIGHT AND #dialog_text(116) = 49 THEN #dialog_page = #dialog_page + 1 : RETURN
    IF input_code <> IN_BUTTON THEN GOTO quest_picker_wait
    IF #dialog_pick = #npc_rows THEN #npc_query = 0 : RETURN
    FOR fn_i = 0 TO 11
        #quest_choice(fn_i) = #dialog_text(80 + #dialog_pick * 12 + fn_i)
    NEXT fn_i
    #npc_query = 2 : #dialog_page = 0
    RETURN
END

' ---- Day and night --------------------------------------------------------------
' Asks the realm clock for day (D) or night (N). Realms without /v1/clock stay day.
' A change while in the world relights the room.
' A field row covers horizontal offsets -19..19 for one vertical distance.
' Distances beyond seven use the final, uniformly dark row.
build_light_field: PROCEDURE
    FOR #fy = 0 TO 7
        FOR #fx = 0 TO 19
            #distance = #fx * #fx + #fy * #fy
            #style = FAR_DARK
            IF #distance <= NIGHT_SIGHT THEN #style = NEAR_DARK
            IF #distance <= #light_lit THEN #style = EDGE_PLANE  ' your torch (light_check)
            #light_field(#fy * 39 + 19 - #fx) = #style
            #light_field(#fy * 39 + 19 + #fx) = #style
        NEXT #fx
    NEXT #fy
    FOR #fx = 312 TO 331 : #light_field(#fx) = FAR_DARK : NEXT #fx
    #field_ready = 1
    RETURN
END

' Room entry and phase changes need the whole light immediately. Walking uses
' the same rows over six animation frames and publishes before the step ends.
relight: PROCEDURE
    GOSUB start_relight
    WHILE #light_row < 11 : GOSUB stage_light_row : WEND
    WAIT
    GOSUB publish_light
    RETURN
END

start_relight: PROCEDURE
    #light_row = 0 : #previous_lit = 0
    #write_ptr = VARPTR #light_writes(0)
    #read_styles = #active_styles
    #page_delta = #next_styles - #active_styles
    #art_delta = VARPTR #room_art(0) - #active_styles
    #screen_delta = MAP_BACKTAB - #active_styles
    RETURN
END

stage_light_row: PROCEDURE
    #fy = ABS(#light_row - me_row)
    IF #night = 0 THEN
        #field_ptr = VARPTR day_field(0)
    ELSEIF #fy > 7 THEN
        #field_ptr = VARPTR #light_field(312)
    ELSE
        #field_ptr = VARPTR #light_field(#fy * 39 + 19 - me_col)
    END IF
    IF #ls_n THEN IF #light_row THEN GOSUB mix_light  ' party torches
    IF #inn_exterior THEN GOSUB facade_field
    ' R4 reads the field, R2 reads active pointers, R5 fills the next page.
    ' XOR the lit bit with its predecessor (R3) to select the stack advance.
    ASM MVI var_&FIELD_PTR,R4
    ASM MVI var_&READ_STYLES,R2
    ASM MOVR R2,R5
    ASM ADD var_&PAGE_DELTA,R5
    ASM MOVR R2,R0
    ASM ADDI #20,R0
    ASM MVO R0,var_&READ_STYLES
    ASM MVI var_&PREVIOUS_LIT,R3
    ASM light_scan:
    ASM MVI@ R4,R1
    ASM MOVR R1,R0
    ASM XORR R3,R1
    ASM ANDI #const_EDGE_PLANE,R0
    ASM MOVR R0,R3
    ASM MOVR R2,R0
    ASM ADD var_&ART_DELTA,R0
    ASM ADDR R0,R1
    ASM MVO@ R1,R5
    ASM CMP@ R2,R1
    ASM BEQ light_next
    ' Queue this BACKTAB address and its new source.
    ASM MOVR R2,R0
    ASM ADD var_&SCREEN_DELTA,R0
    ASM PSHR R4
    ASM MVI var_&WRITE_PTR,R4
    ASM MVO@ R0,R4
    ASM MVO@ R1,R4
    ASM MVO R4,var_&WRITE_PTR
    ASM PULR R4
    ASM light_next:
    ASM INCR R2
    ASM CMP var_&READ_STYLES,R2
    ASM BNEQ light_scan
    ASM MVO R3,var_&PREVIOUS_LIT
    #light_row = #light_row + 1
    RETURN
END

' Called just after WAIT. Drawing a hero, gauge or quest marker during a walk
' updates its cached art, so this fetch always sees the latest foreground.
publish_light: PROCEDURE
    #light_row = 12
    #swap_page = #active_styles : #active_styles = #next_styles : #next_styles = #swap_page
    IF #write_ptr = VARPTR #light_writes(0) THEN RETURN
    ASM MVII #array_&LIGHT_WRITES,R4
    ASM MVI var_&WRITE_PTR,R3
    ASM light_publish:
    ASM MVI@ R4,R1
    ASM MVI@ R4,R2
    ASM MVI@ R2,R0
    ASM CMP@ R1,R0
    ASM BEQ light_unchanged
    ASM MVO@ R0,R1
    ASM light_unchanged:
    ASM CMPR R3,R4
    ASM BNEQ light_publish
    IF #notice_frames THEN GOSUB notice_letters
    RETURN
END

day_field:
    ASM REPEAT 20
    ASM DECLE const_EDGE_PLANE
    ASM ENDR

eyes_bitmap:
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "01100110"
    BITMAP "01100110"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"

    ' GRAM 54: gold !. GRAM 55: the same ? in gray or gold.
    BITMAP "00000000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00000000"
    BITMAP "00011000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00111100"
    BITMAP "01100110"
    BITMAP "00001100"
    BITMAP "00011000"
    BITMAP "00000000"
    BITMAP "00011000"
    BITMAP "00000000"

    ' GRAM 56-57: open leaves keep the closed gate's rails on rows 0, 3 and 7.
    BITMAP "11100000"
    BITMAP "10100000"
    BITMAP "10100000"
    BITMAP "11100000"
    BITMAP "10100000"
    BITMAP "10100000"
    BITMAP "10100000"
    BITMAP "11100000"
    BITMAP "00000111"
    BITMAP "00000101"
    BITMAP "00000101"
    BITMAP "00000111"
    BITMAP "00000101"
    BITMAP "00000101"
    BITMAP "00000101"
    BITMAP "00000111"
    ' GRAM 58: broken straw and base.
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000010"
    BITMAP "01010100"
    BITMAP "00111010"
    BITMAP "01111100"

quest_glyphs:
    DATA 0,$09B6,$19B8,$09BE

' PSG tone periods for G5, E5, C5; the frame countdown plays them in reverse.
quest_notes:
    DATA 143,170,214
quest_volume:
    DATA 0,5,7,8,9,10,11,12

reset_notice: PROCEDURE
    GOSUB drop_notices
    #ready_seen = ABSENT : #chime_frames = 0
    FOR #qi = 0 TO 9 : #notice_id(#qi) = 48 : NEXT #qi
    RETURN
END

poll_discovery: PROCEDURE
    IF position_ok = 0 THEN RETURN
    #quest_tick = #quest_tick + 1
    IF #quest_tick >= 8 THEN GOSUB fetch_discovery
    RETURN
END

fetch_discovery: PROCEDURE
    #quest_tick = 0 : request_kind = LOAD_DISCOVERY
    GOSUB api_post
    IF fn_ok = 0 THEN RETURN
    GOSUB check_reload
    IF reply_len <> 107 AND reply_len <> 108 THEN GOTO discovery_done
    IF (PEEK(FN_RX) AND 255) <> 81 THEN GOTO discovery_done
    IF (PEEK(FN_RX+1) AND 255) <> 48 + area_id / 10 THEN GOTO discovery_done
    IF (PEEK(FN_RX+2) AND 255) <> 48 + area_id % 10 THEN GOTO discovery_done
    #new_notice = 0
    FOR #qi = 0 TO 9
        #qbyte = PEEK(FN_RX+3+#qi) AND 255
        IF #qbyte < 48 OR #qbyte > 57 THEN GOTO discovery_done
        IF #qbyte <> #notice_id(#qi) THEN #new_notice = 1
    NEXT #qi
    FOR #qi = 13 TO 32
        #qbyte = PEEK(FN_RX+#qi) AND 255
        IF #qbyte < 32 OR #qbyte > 126 THEN GOTO discovery_done
    NEXT #qi
    FOR #qi = 33 TO 106
        #qbyte = PEEK(FN_RX+#qi) AND 255
        IF #qbyte < 33 OR #qbyte > 96 THEN GOTO discovery_done
    NEXT #qi
    IF reply_len = 108 THEN
        #qbyte = PEEK(FN_RX+107) AND 255
        IF #qbyte < 33 OR #qbyte > 96 THEN GOTO discovery_done
        IF #ready_seen <> ABSENT AND #ready_seen <> #qbyte THEN #chime_frames = 24
        #ready_seen = #qbyte
    END IF
    ' NPC states paint the card above them. Scenery states repaint the solid tile itself.
    IF #discovery_count THEN
        FOR #qi = 0 TO #discovery_count - 1
            #qcell = #discovery_cells(#qi)
            #qbyte = (PEEK(FN_RX+33+#qcell/3) AND 255) - 33
            #qstate = (#qbyte / quest_divisors(#qcell % 3)) AND 3
            IF #area_tiles(#qcell) = NPC_TILE THEN
                #qcard = quest_glyphs(#qstate)
                ecell = #qcell - 20
                IF #quest_cards(ecell) <> #qcard THEN
                    #quest_cards(ecell) = #qcard : IF disc_quiet = 0 THEN GOSUB draw_cell
                END IF
            ELSE
                ecell = #qcell : GOSUB scenery_state
                IF #base_cards(ecell) <> #qcard THEN
                    #base_cards(ecell) = #qcard : IF disc_quiet = 0 THEN GOSUB draw_cell
                END IF
            END IF
        NEXT #qi
    END IF
    IF #new_notice AND (PEEK(FN_RX+13) AND 255) <> 32 AND disc_quiet = 0 THEN
        FOR #qi = 0 TO 9 : #notice_id(#qi) = PEEK(FN_RX+3+#qi) AND 255 : NEXT #qi
        FOR #qi = 0 TO 19 : #notice_text(#qi) = PEEK(FN_RX+13+#qi) AND 255 : NEXT #qi
        ' Loot ("+5C", "+WOLF PELT") jingles as it lands in the bag.
        IF #notice_text(0) = 43 THEN #jingle_t = 0 : #jingle = 2
        #notice_color = 7 : GOSUB push_notice
        #quest_tick = 8
    END IF
discovery_done:
    GOSUB api_close
    RETURN
END

quest_divisors:
    DATA 1,4,16







visit_neighbor: PROCEDURE
    IF #write_node >= 80 OR #area_tiles(#neighbor) > 1 OR #parent(#neighbor) THEN RETURN
    #parent(#neighbor) = #node + 1
    #frontier(#write_node) = #neighbor : #write_node = #write_node + 1
    RETURN
END


' A black strip at the start of screen row 11: #box_len cards of door_text
' from #box_off ("ENTER?", "JOIN PARTY?", or blanks for the chat strip),
' saving those cards and the one after. Each $2000 card advances the color
' stack (black, ground, black, ground): the first card switches to black if
' needed, and the card after is adjusted so the rest of the row keeps its
' colors. #dp is the stack parity ($2000 = on ground).
door_box: PROCEDURE
    #box_len = 6 : #box_off = 0 : GOSUB corner_box
    RETURN
END

corner_box: PROCEDURE
    #box_up = 1 : IF #notice_at THEN GOSUB show_notices  ' messages move up a row
    #dp = 0
    FOR #di = 0 TO 219 : #dp = #dp XOR (PEEK($0200 + #di) AND $2000) : NEXT #di
    #dw = #dp  ' black is parity 0, so the first card advances only from ground
    FOR #di = 0 TO #box_len
        IF #di < 20 THEN #door_save(#di) = PEEK($02DC + #di) : #dp = #dp XOR (#door_save(#di) AND $2000)
        IF #di < #box_len THEN POKE $02DC + #di,door_text(#box_off + #di) + #dw : #dw = 0
    NEXT #di
    ' The card after returns from black to the parity the row had after it.
    IF #box_len < 20 THEN POKE $02DC + #box_len,(#door_save(#box_len) AND $DFFF) + #dp
    RETURN
END

' Cards: "ENTER?" (0), "JOIN PARTY?" (6), twenty blanks (17).
door_text:
    DATA 303,375,423,303,407,255
    DATA 343,383,335,375,0,391,271,407,423,463,255
    DATA 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0

    ASM ORG DATA_RETURN
