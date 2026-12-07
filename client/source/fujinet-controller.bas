' Intellivision MMORPG client.
' Flow: title -> server list (master list) -> connect -> create or select a
' character -> the training grounds outside Finkeep, shared with other players.
' The server assigns the same palette slot to a hero on every client.
' Code stays in $5000-$6FFF; menus and data go to $A000 (below). $7000 is
' probed by the EXEC at boot and $9C00-$9F3F is the FujiNet mailbox.
' Build with tools/build_rom.py: arrays live in JLP RAM ($8040-$9BFF), so the
' ROM needs --jlp plus the mailbox-safe startup patch that script applies.
    DIM #credential(32), #origin(64)
    DIM #room_xy(15), #next_xy(15), #mob_players(15), #hero_class(15)
    DIM #realm_ids(8), #char_name(8)
    DIM #area_tiles(220), #pending_pairs(110)
    CONST ABSENT = $FFFF
    CONST MAX_REPLY = 129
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
CONST MAX_X = 152
CONST MAX_Y = 80
CONST STRIDE = 4
' read_input codes
CONST IN_UP = 1
CONST IN_DOWN = 2
CONST IN_LEFT = 3
CONST IN_RIGHT = 4
CONST IN_BUTTON = 5
CONST HUD_ROW = 220

    MODE 0,0,0,0,0
    CLS
    ' GRAM 0-9 generic hero, 10-15 class heroes, 16-23 map tiles.
    DEFINE 0,10,avatar_bitmap
    WAIT
    DEFINE 10,6,class_bitmaps
    WAIT
    DEFINE 16,8,tile_bitmaps
    WAIT
    FOR hero = 0 TO 14
        #room_xy(hero) = ABSENT
    NEXT hero
    idle_frames = 0 : mob_count = 0 : bg_count = 0 : roster_size = 0 : was_full = 0
    last_input = 0 : held_frames = 0

' ---- 1. Title --------------------------------------------------------------
title:
    CLS
    PRINT AT 45 COLOR 6,"PARALELLIA"
    PRINT AT 83 COLOR 2,"KINGDOM OF THE"
    PRINT AT 103 COLOR 2,"CRIMSON FOREST"
    PRINT AT 221 COLOR 5,"ONLINE VIA FUJINET"
title_link:
    IF (PEEK(FN_MAGIC0) AND 255) = 70 AND (PEEK(FN_MAGIC1) AND 255) = 78 THEN
        IF (PEEK(FN_LINK) AND 255) = 1 THEN GOTO title_ready
    END IF
    PRINT AT 141 COLOR 2,"FUJINET OFFLINE"
    GOSUB retry_delay
    GOTO title_link
title_ready:
    PRINT AT 141 COLOR 7,"  PRESS BUTTON "
title_wait:
    GOSUB read_input
    IF input_code <> IN_BUTTON THEN GOTO title_wait

' ---- 2. Find a server: ask the master list ---------------------------------
find_server:
    CLS
    PRINT AT 2 COLOR 6,"CHOOSE A SERVER"
    PRINT AT 82 COLOR 7,"SEARCHING..."
    GOSUB load_master
    IF fn_ok = 0 THEN GOTO master_failed
    request_kind = LIST_REALMS
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO master_failed
    ' Reply: count digit, then 16 bytes each: id(2) players(2) name(12).
    realm_count = (PEEK(FN_RX) AND 255) - 48
    IF realm_count = 0 OR realm_count > 8 THEN GOTO master_bad_reply
    IF reply_len <> 1 + realm_count * 16 THEN GOTO master_bad_reply
    PRINT AT 82 COLOR 7,"            "
    PRINT AT 42 COLOR 5,"SERVER"
    PRINT AT 54 COLOR 5,"ONLINE"
    FOR menu_row = 0 TO realm_count - 1
        record_offset = 1 + menu_row * 16
        #realm_ids(menu_row) = ((PEEK(FN_RX + record_offset) AND 255) - 48) * 10 + (PEEK(FN_RX + record_offset + 1) AND 255) - 48
        text_pos = 62 + menu_row * 20
        FOR fn_i = 0 TO 11
            key_char = PEEK(FN_RX + record_offset + 4 + fn_i) AND 255
            text_color = 7 : GOSUB print_char
        NEXT fn_i
        FOR fn_i = 0 TO 1
            key_char = PEEK(FN_RX + record_offset + 2 + fn_i) AND 255
            text_pos = 76 + menu_row * 20 + fn_i
            text_color = 5 : GOSUB print_char
        NEXT fn_i
    NEXT menu_row
    GOSUB api_close
    PRINT AT 222 COLOR 6,"BUTTON: CONNECT"
    menu_pick = 0
pick_server:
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
    IF input_code = IN_DOWN AND menu_pick < realm_count - 1 THEN menu_pick = menu_pick + 1 : GOTO pick_server
    IF input_code <> IN_BUTTON THEN GOTO pick_server_input
    realm_id = #realm_ids(menu_pick)
    GOTO connect_realm
master_bad_reply:
    GOSUB api_close
master_failed:
    PRINT AT 82 COLOR 2,"NO SERVER LIST"
    PRINT AT 102 COLOR 7,"RETRYING..."
    GOSUB retry_delay
    GOSUB retry_delay
    GOTO find_server

' ---- 3. Connect: realm address, then this realm's credential --------------
connect_realm:
    CLS
    PRINT AT 82 COLOR 7,"CONNECTING..."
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
    PRINT AT 102 COLOR 2,"SERVER NOT FOUND"
    GOSUB retry_delay
    GOSUB retry_delay
    GOTO find_server

' ---- 4. Characters ---------------------------------------------------------
characters:
    request_kind = LIST_CHARACTERS
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO connect_failed
    GOSUB parse_characters
    GOSUB api_close
    IF char_count = 255 THEN GOTO connect_failed
    IF char_count = 0 THEN GOTO create_hero

character_select:
    CLS
    PRINT AT 2 COLOR 6,"CHARACTER SELECT"
    PRINT AT 61 COLOR 6,">"
    text_pos = 62 : text_color = 6 : GOSUB print_name
    PRINT AT 83 COLOR 7,"LEVEL "
    PRINT AT 89 COLOR 7,<>char_level
    option_row = 2 : option_value = race : text_pos = 92 : GOSUB print_option
    option_row = 3 : option_value = hero_cls : text_pos = 103 : GOSUB print_option
    option_row = 4 : option_value = spec : text_pos = 123 : GOSUB print_option
    option_row = 1 : option_value = gender : text_pos = 112 : GOSUB print_option
    PRINT AT 201 COLOR 6,"BUTTON: ENTER WORLD"
select_wait:
    GOSUB read_input
    IF input_code <> IN_BUTTON THEN GOTO select_wait
    GOTO enter_world

' ---- 4a. Create a hero (Quicksilver-style choices) ------------------------
create_hero:
    #char_name(0) = 65
    FOR fn_i = 1 TO 7
        #char_name(fn_i) = 32
    NEXT fn_i
    gender = 0 : race = 0 : hero_cls = 0 : spec = 0
edit_name:
    CLS
    PRINT AT 2 COLOR 6,"NAME YOUR HERO"
    PRINT AT 162 COLOR 7,"UP/DOWN: LETTER"
    PRINT AT 182 COLOR 7,"LEFT/RIGHT: MOVE"
    PRINT AT 202 COLOR 7,"BUTTON: DONE"
    name_pos = 0
edit_name_draw:
    FOR fn_i = 0 TO 7
        key_char = #char_name(fn_i)
        IF key_char = 32 THEN key_char = 45
        text_pos = 86 + fn_i
        IF fn_i = name_pos THEN text_color = 6 ELSE text_color = 7
        GOSUB print_char
    NEXT fn_i
edit_name_input:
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
        IF name_pos < 7 THEN name_pos = name_pos + 1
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
    FOR fn_i = 0 TO 7
        IF #char_name(fn_i) = 32 THEN EXIT FOR
        name_len = name_len + 1
    NEXT fn_i
    FOR fn_i = name_len TO 7
        #char_name(fn_i) = 32
    NEXT fn_i
    IF name_len = 0 OR #char_name(0) < 65 THEN
        PRINT AT 121 COLOR 2,"START WITH A LETTER"
        GOSUB retry_delay
        GOTO edit_name
    END IF

hero_options:
    CLS
    PRINT AT 2 COLOR 6,"CREATE YOUR HERO"
    PRINT AT 41 COLOR 7,"NAME"
    PRINT AT 61 COLOR 7,"GENDER"
    PRINT AT 81 COLOR 7,"RACE"
    PRINT AT 101 COLOR 7,"CLASS"
    PRINT AT 121 COLOR 7,"SPEC"
    PRINT AT 141 COLOR 7,"CREATE"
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

    PRINT AT 201 COLOR 7,"CREATING...        "
    request_kind = CREATE_CHARACTER
    GOSUB api_post
    IF fn_ok = 0 THEN
        PRINT AT 201 COLOR 2,"NO REPLY. RETRY?   "
        GOTO hero_options_input
    END IF
    IF reply_len = 5 THEN
        ' TAKEN, LIMIT or BADNM: show the server's word.
        PRINT AT 201 COLOR 2,"SERVER SAYS:       "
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
    GOTO character_select

' ---- 5. The world: training grounds outside Finkeep ----------------------------------------
enter_world:
    CLS
    PRINT AT 84 COLOR 7,"LOADING MAP"
load_current_area:
    request_kind = LOAD_MAP
    GOSUB fetch_map
    IF map_ok = 0 THEN
        PRINT AT 82 COLOR 7,"MAP UNAVAILABLE"
        GOSUB retry_delay
        GOTO load_current_area
    END IF
show_area:
    area_id = pending_area
    FOR cell = 0 TO 109
        #area_tiles(cell * 2) = #pending_pairs(cell) / 9
        #area_tiles(cell * 2 + 1) = #pending_pairs(cell) % 9
    NEXT cell
    FOR hero = 0 TO 14
        #room_xy(hero) = ABSENT
    NEXT hero
    FOR mob = 0 TO 7
        SPRITE mob,0
    NEXT mob
    mob_count = 0 : bg_count = 0 : roster_size = 0 : was_full = 0
    CLS
    GOSUB draw_map
    GOSUB draw_hud
restore_avatar:
    request_kind = POLL_ROOM
    GOSUB exchange_room
    IF reload_area THEN GOTO load_current_area
    IF position_ok = 0 THEN
        GOSUB retry_delay
        GOTO restore_avatar
    END IF
    avatar_x = reply_x : avatar_y = reply_y

play:
    GOSUB room_frame
    target_x = avatar_x : target_y = avatar_y
    IF CONT.left THEN
        IF target_x >= STRIDE THEN target_x = target_x - STRIDE ELSE target_x = 0
    ELSEIF CONT.right THEN
        IF target_x <= MAX_X - STRIDE THEN target_x = target_x + STRIDE ELSE target_x = MAX_X
    END IF
    IF CONT.up THEN
        IF target_y >= STRIDE THEN target_y = target_y - STRIDE ELSE target_y = 0
    ELSEIF CONT.down THEN
        IF target_y <= MAX_Y - STRIDE THEN target_y = target_y + STRIDE ELSE target_y = MAX_Y
    END IF
    ' Check the map here too, so a wall bump never costs a network round trip.
    IF target_x <> avatar_x OR target_y <> avatar_y THEN
        GOSUB check_walkable
        IF gate_hit THEN GOTO try_gate
        IF walk_ok = 0 THEN
            ' Sliding: keep whichever single axis is still open.
            target_y_save = target_y
            target_y = avatar_y
            GOSUB check_walkable
            IF walk_ok = 0 THEN
                target_x = avatar_x : target_y = target_y_save
                GOSUB check_walkable
                IF walk_ok = 0 THEN target_y = avatar_y
            END IF
        END IF
    END IF
    IF target_x = avatar_x AND target_y = avatar_y THEN
        idle_frames = idle_frames + 1
        IF idle_frames < 22 THEN GOTO play
        request_kind = POLL_ROOM
        GOSUB exchange_room
        IF reload_area THEN GOTO load_current_area
        IF position_ok THEN
            avatar_x = reply_x : avatar_y = reply_y
        END IF
        GOTO play
    END IF

save_step:
    request_kind = MOVE_IN_ROOM
    GOSUB exchange_room
    IF reload_area THEN GOTO load_current_area
    IF position_ok = 0 THEN
        ' A lost reply can follow a successful save. Retry the same absolute position.
        GOSUB retry_delay
        GOTO save_step
    END IF
    ' The server is authoritative; if it refused the step, stay where it says.
    avatar_x = reply_x : avatar_y = reply_y
    GOTO play

try_gate:
    request_kind = PREVIEW_GATE
    GOSUB fetch_map
    IF map_ok = 0 THEN GOTO gate_failed
    IF pending_area = area_id THEN GOTO gate_failed
confirm_gate:
    request_kind = CROSS_GATE
    GOSUB api_post
    IF fn_ok THEN
        gate_ack = 0
        IF reply_len = 2 THEN
            IF (PEEK(FN_RX) AND 255) = 79 AND (PEEK(FN_RX + 1) AND 255) = 75 THEN gate_ack = 1
        END IF
        IF reply_len = 7 AND (PEEK(FN_RX) AND 255) = 66 THEN gate_ack = 2
        GOSUB api_close
        IF gate_ack = 1 THEN GOTO show_area
        IF gate_ack = 2 THEN GOTO load_current_area
    END IF
    ' A lost acknowledgement may follow a successful crossing.
    GOSUB retry_delay
    GOTO confirm_gate
gate_failed:
    PRINT AT HUD_ROW COLOR 7,"GATE CLOSED - RETRY "
    GOSUB retry_delay
    FOR cell = HUD_ROW TO 239
        PRINT AT cell,0
    NEXT cell
    GOSUB draw_hud
    GOSUB draw_room
    GOTO play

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

' ---- Map drawing and collision --------------------------------------------

draw_map: PROCEDURE
    FOR cell = 0 TO 219
        PRINT AT cell,tile_words(#area_tiles(cell))
    NEXT cell
    RETURN
END

draw_hud: PROCEDURE
    text_pos = HUD_ROW : text_color = 6 : GOSUB print_name
    option_row = 3 : option_value = hero_cls : text_pos = HUD_ROW + 9 : GOSUB print_option
    RETURN
END

' Sets walk_ok when every tile under the 5x7 hero at target_x,target_y is open.
check_walkable: PROCEDURE
    walk_ok = 0 : gate_hit = 0
    FOR walk_row = target_y / 8 TO (target_y + 6) / 8
        FOR walk_col = target_x / 8 TO (target_x + 4) / 8
            tile = #area_tiles(walk_row * 20 + walk_col)
            IF tile = 6 OR tile = 7 THEN gate_hit = 1
            IF tile >= 2 THEN RETURN
        NEXT walk_col
    NEXT walk_row
    walk_ok = 1
    RETURN
END

draw_room: PROCEDURE
    ' Background heroes use the same bitmap split at the four-pixel movement grid.
    ' Reserve MOBs for tile conflicts and for positions off that grid (older saves).
    IF bg_count OR was_full THEN GOSUB draw_map
    was_full = 0 : mob_count = 0 : bg_count = 0
    FOR hero = 0 TO 14
        IF #room_xy(hero) <> ABSENT THEN
            painted = 0
            IF roster_size > 8 THEN
                IF bg_count < roster_size - 8 THEN GOSUB try_background
            END IF
            IF painted THEN
                bg_count = bg_count + 1
            ELSE
                #mob_players(mob_count) = hero : mob_count = mob_count + 1
            END IF
        END IF
    NEXT hero
    mob_page = 0
    FOR mob = 0 TO 7
        IF mob < mob_count THEN
            actor = #mob_players(mob)
            GOSUB draw_mob
        ELSE
            SPRITE mob,0
        END IF
    NEXT mob
    PRINT AT HUD_ROW + 17 COLOR 5,<2>roster_size
    PRINT AT HUD_ROW + 19 COLOR 5,"P"
    RETURN
END

try_background: PROCEDURE
    px = #room_xy(hero) / 256 : py = #room_xy(hero) AND 255
    IF (px AND 3) OR (py AND 3) THEN RETURN
    cell = (py / 8) * 20 + px / 8
    phase_index = (px AND 4) + (py AND 4) * 2
    ' Check every occupied tile before writing any of them.
    FOR quad = 0 TO 3
        IF tile_cards(phase_index + quad) <> 255 THEN
            IF PEEK($0200 + cell + tile_offsets(quad)) AND $0800 THEN RETURN
        END IF
    NEXT quad
    FOR quad = 0 TO 3
        tile = tile_cards(phase_index + quad)
        IF tile <> 255 THEN
            #card = $0800 + tile * 8 + stic_colors(hero)
            PRINT AT cell + tile_offsets(quad),#card
        END IF
    NEXT quad
    painted = 1
    RETURN
END

draw_mob: PROCEDURE
    ' Classes 0-2 have their own sprite pair at GRAM 10-15; others use the generic hero.
    IF #hero_class(actor) < 3 THEN
        #card = $0800 + (10 + #hero_class(actor) * 2) * 8 + stic_colors(actor)
    ELSE
        #card = $0800 + stic_colors(actor)
    END IF
    ' Let the rear hero's head show when two hardware sprites coincide.
    FOR behind = mob + 1 TO 7
        IF behind >= mob_count THEN EXIT FOR
        IF #room_xy(#mob_players(behind)) = #room_xy(actor) THEN
            #card = #card + 8
            EXIT FOR
        END IF
    NEXT behind
    SPRITE mob,$0208 + #room_xy(actor) / 256,$0108 + (#room_xy(actor) AND 255),#card
    RETURN
END

room_frame: PROCEDURE
    WAIT
    ' A dense group can occupy the same background tiles. Alternate just the
    ' excess MOBs across frames, including while waiting on FujiNet.
    IF mob_count > 8 THEN
        mob_page = 1 - mob_page
        FOR mob = 0 TO mob_count - 9
            actor = #mob_players(mob + mob_page * 8)
            GOSUB draw_mob
        NEXT mob
    END IF
    RETURN
END

retry_delay: PROCEDURE
    FOR retry_frame = 1 TO 45
        GOSUB room_frame
    NEXT retry_frame
    RETURN
END

exchange_room: PROCEDURE
    position_ok = 0 : idle_frames = 0 : reload_area = 0
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO room_failed
    IF reply_len = 6 AND (PEEK(FN_RX) AND 255) = 82 THEN reload_area = 1 : GOTO room_done
    IF reply_len = 4 THEN
        IF (PEEK(FN_RX) AND 255) = 70 AND (PEEK(FN_RX + 1) AND 255) = 85 THEN
            IF (PEEK(FN_RX + 2) AND 255) = 76 AND (PEEK(FN_RX + 3) AND 255) = 76 THEN
                IF was_full = 0 THEN
                    FOR mob = 0 TO 7
                        SPRITE mob,0
                    NEXT mob
                    mob_count = 0 : was_full = 1
                    PRINT AT 85 COLOR 7,"ROOM FULL"
                    PRINT AT 105 COLOR 7,"RETRYING"
                END IF
            END IF
        END IF
        GOTO room_done
    END IF
    IF reply_len = 0 OR reply_len > ROOM_BYTES OR reply_len % ROOM_RECORD <> 0 THEN GOTO room_done
    FOR hero = 0 TO 14
        #next_xy(hero) = ABSENT
    NEXT hero
    changed = was_full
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
        IF #hero_class(hero) <> digit THEN changed = 1
        #hero_class(hero) = digit
        IF record_offset = 0 THEN
            next_local = hero : reply_x = pair_x : reply_y = pair_y
        END IF
    NEXT record_offset
    ' Publish only a completely validated snapshot.
    FOR hero = 0 TO 14
        IF #room_xy(hero) <> #next_xy(hero) THEN changed = 1
        #room_xy(hero) = #next_xy(hero)
    NEXT hero
    local_slot = next_local : roster_size = reply_len / ROOM_RECORD
    IF changed THEN GOSUB draw_room
    position_ok = 1
room_done:
    GOSUB api_close
room_failed:
    IF position_ok = 0 AND was_full = 0 AND roster_size > 1 THEN
        FOR hero = 0 TO 14
            IF hero <> local_slot THEN #room_xy(hero) = ABSENT
        NEXT hero
        roster_size = 1
        GOSUB draw_room
    END IF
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

    ASM ORG $A000

' ---- Menus and text ---------------------------------------------------------

' Fresh presses only; directions auto-repeat when held, the button never does.
read_input: PROCEDURE
    WAIT
    input_code = 0
    IF CONT.BUTTON THEN
        input_code = IN_BUTTON
    ELSEIF CONT.UP THEN
        input_code = IN_UP
    ELSEIF CONT.DOWN THEN
        input_code = IN_DOWN
    ELSEIF CONT.LEFT THEN
        input_code = IN_LEFT
    ELSEIF CONT.RIGHT THEN
        input_code = IN_RIGHT
    END IF
    IF input_code = 0 OR input_code <> last_input THEN
        last_input = input_code : held_frames = 0
        RETURN
    END IF
    held_frames = held_frames + 1
    IF input_code = IN_BUTTON OR held_frames < 20 THEN input_code = 0 : RETURN
    held_frames = 14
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

option_get: PROCEDURE
    IF option_row = 1 THEN option_value = gender
    IF option_row = 2 THEN option_value = race
    IF option_row = 3 THEN option_value = hero_cls
    IF option_row = 4 THEN option_value = spec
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
        IF option_value = 0 THEN PRINT AT text_pos COLOR 7,"PALADIN"
        IF option_value = 1 THEN PRINT AT text_pos COLOR 7,"PRIEST "
        IF option_value = 2 THEN PRINT AT text_pos COLOR 7,"MAGE   "
    ELSE
        IF option_value = 0 THEN PRINT AT text_pos COLOR 7,"TOUGH  "
        IF option_value = 1 THEN PRINT AT text_pos COLOR 7,"QUICK  "
        IF option_value = 2 THEN PRINT AT text_pos COLOR 7,"WISE   "
    END IF
    RETURN
END

' Two lines of help for the highlighted row of the creation screen.
option_describe: PROCEDURE
    PRINT AT 180 COLOR 5,"                    "
    PRINT AT 200 COLOR 5,"                    "
    GOSUB option_get
    IF option_row = 0 THEN
        PRINT AT 180 COLOR 5,"BUTTON: CHANGE NAME"
    ELSEIF option_row = 1 THEN
        PRINT AT 180 COLOR 5,"NO EFFECT ON STATS"
    ELSEIF option_row = 2 THEN
        IF option_value = 0 THEN PRINT AT 180 COLOR 5,"FAVORED BY FATE"
        IF option_value = 1 THEN PRINT AT 180 COLOR 5,"STURDY MOUNTAIN FOLK"
        IF option_value = 2 THEN PRINT AT 180 COLOR 5,"GRACEFUL FOREST FOLK"
        PRINT AT 200 COLOR 5,"NO STAT EFFECT YET"
    ELSEIF option_row = 3 THEN
        IF option_value = 0 THEN PRINT AT 180 COLOR 5,"HOLY KNIGHT (TANK)" : PRINT AT 200 COLOR 5,"PROTECTS THE PARTY"
        IF option_value = 1 THEN PRINT AT 180 COLOR 5,"HEALER" : PRINT AT 200 COLOR 5,"KEEPS THE PARTY UP"
        IF option_value = 2 THEN PRINT AT 180 COLOR 5,"SPELLCASTER (DPS)" : PRINT AT 200 COLOR 5,"DEALS MAGIC DAMAGE"
    ELSEIF option_row = 4 THEN
        IF option_value = 0 THEN PRINT AT 180 COLOR 5,"HITS HARDER" : PRINT AT 200 COLOR 5,"+2 STRENGTH"
        IF option_value = 1 THEN PRINT AT 180 COLOR 5,"FAST AND NIMBLE" : PRINT AT 200 COLOR 5,"+2 AGILITY"
        IF option_value = 2 THEN PRINT AT 180 COLOR 5,"KEEN MIND" : PRINT AT 200 COLOR 5,"+2 INTELLIGENCE"
    ELSE
        PRINT AT 180 COLOR 5,"BUTTON: CREATE HERO"
    END IF
    RETURN
END

' Reads "<count><18-byte records>" from FN_RX; keeps the first character.
' char_count is 255 when the reply is malformed.
parse_characters: PROCEDURE
    char_count = 255
    digit = (PEEK(FN_RX) AND 255) - 48
    IF digit > 9 THEN RETURN
    IF reply_len <> 1 + digit * 18 THEN RETURN
    IF digit > 0 THEN
        gender = (PEEK(FN_RX + 5) AND 255) - 48
        race = (PEEK(FN_RX + 6) AND 255) - 48
        hero_cls = (PEEK(FN_RX + 7) AND 255) - 48
        spec = (PEEK(FN_RX + 8) AND 255) - 48
        IF gender > 1 OR race > 2 OR hero_cls > 2 OR spec > 2 THEN RETURN
        char_level = ((PEEK(FN_RX + 9) AND 255) - 48) * 10 + (PEEK(FN_RX + 10) AND 255) - 48
        FOR fn_i = 0 TO 7
            #char_name(fn_i) = PEEK(FN_RX + 11 + fn_i) AND 255
        NEXT fn_i
    END IF
    char_count = digit
    RETURN
END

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
append_choice: PROCEDURE
    POKE (FN_TX + fn_payload),47
    POKE (FN_TX + fn_payload + 1),48 + url_coord
    fn_payload = fn_payload + 2
    RETURN
END

' On success leave the reply in FN_RX until the caller has consumed it.
api_post: PROCEDURE
    POKE FN_TX,78 : POKE (FN_TX + 1),58
    FOR fn_i = 0 TO origin_len - 1
        POKE (FN_TX + 2 + fn_i),#origin(fn_i)
    NEXT fn_i
    fn_payload = origin_len + 2
    record_offset = path_start(request_kind)
    FOR fn_i = 0 TO path_len(request_kind) - 1
        POKE (FN_TX + fn_payload + fn_i),path_text(record_offset + fn_i)
    NEXT fn_i
    fn_payload = fn_payload + path_len(request_kind)
    IF request_kind = POLL_ROOM OR request_kind = MOVE_IN_ROOM OR request_kind = PREVIEW_GATE OR request_kind = CROSS_GATE THEN
        url_coord = area_id : GOSUB append_coord
    END IF
    IF request_kind = MOVE_IN_ROOM OR request_kind = PREVIEW_GATE OR request_kind = CROSS_GATE THEN
        url_coord = target_x : GOSUB append_coord
        url_coord = target_y : GOSUB append_coord
        IF request_kind = CROSS_GATE THEN url_coord = pending_area : GOSUB append_coord
    ELSEIF request_kind = REALM_ORIGIN THEN
        url_coord = realm_id / 10 : GOSUB append_choice
        POKE (FN_TX + fn_payload),48 + realm_id % 10
        fn_payload = fn_payload + 1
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

api_close: PROCEDURE
    fn_cmd = $43 : fn_nparams = 0 : fn_payload = 0
    GOSUB fuji_call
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
    IF ((PEEK(FN_REPLY_COMMAND) AND 255) = $06) AND ((PEEK(FN_ERROR) AND 255) = 0) THEN
        fn_ok = 1
    END IF
    RETURN
END

' ---- Data ------------------------------------------------------------------

default_server:
    DATA 104,116,116,112,58,47,47,49,50,55,46,48,46,48,46,49,58,56,48,48,48

path_text:
    DATA 47,118,49,47,112,108,97,121,101,114,115   ' /v1/players
    DATA 47,118,49,47,112,108,97,121   ' /v1/play
    DATA 47,118,49,47,114,101,97,108,109,115   ' /v1/realms
    DATA 47,118,49,47,99,104,97,114,97,99,116,101,114,115   ' /v1/characters
    DATA 47,118,49,47,109,97,112   ' /v1/map
    DATA 47,118,49,47,103,97,116,101   ' /v1/gate
    DATA 47,118,49,47,99,114,111,115,115   ' /v1/cross
path_start:
    DATA 0,0,0,19,19,29,29,43,50,58
path_len:
    DATA 11,8,8,10,10,14,14,7,8,9

stic_colors:
    ' Yellow, cyan, red, green, white, orange, pink, light blue, purple,
    ' yellow-green, tan, blue, dark green, gray, brown.
    DATA $0006,$1001,$0002,$0005,$0007,$1002,$1004,$1005,$1007,$1006,$0003,$0001,$0004,$1000,$1003
tile_offsets:
    DATA 0,1,20,21
tile_cards:
    ' Four quadrants per (x mod 8, y mod 8) phase; 255 is a transparent tile.
    DATA 0,255,255,255
    DATA 2,3,255,255
    DATA 4,255,5,255
    DATA 6,7,8,9

' Ground, path, wall, tree, water, fountain, door, gate and training dummy.
tile_words:
    DATA $0000,$08B3,$1880,$088A,$0891,$1899,$08A3,$08AB,$08BB

avatar_bitmap:
    BITMAP "01110000"
    BITMAP "01110000"
    BITMAP "00100000"
    BITMAP "11111000"
    BITMAP "10101000"
    BITMAP "01010000"
    BITMAP "01010000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00100000"
    BITMAP "11111000"
    BITMAP "10101000"
    BITMAP "01010000"
    BITMAP "01010000"
    BITMAP "00000000"
    DATA $0707,$0F02,$050A,$0005
    DATA $0000,$8000,$0080,$0000
    DATA $0000,$0000,$7070,$F820
    DATA $50A8,$0050,$0000,$0000
    DATA $0000,$0000,$0707,$0F02
    DATA $0000,$0000,$0000,$8000
    DATA $050A,$0005,$0000,$0000
    DATA $0080,$0000,$0000,$0000

' Each class: the hero, then the same hero without its head (for stacking).
class_bitmaps:
    ' Paladin: helm and raised sword.
    BITMAP "01101000"
    BITMAP "01101000"
    BITMAP "00101000"
    BITMAP "11111000"
    BITMAP "11100000"
    BITMAP "01010000"
    BITMAP "11011000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00101000"
    BITMAP "11111000"
    BITMAP "11100000"
    BITMAP "01010000"
    BITMAP "11011000"
    BITMAP "00000000"
    ' Priest: hood and long robe.
    BITMAP "01110000"
    BITMAP "11011000"
    BITMAP "01110000"
    BITMAP "01110000"
    BITMAP "11111000"
    BITMAP "11111000"
    BITMAP "11111000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "01110000"
    BITMAP "01110000"
    BITMAP "11111000"
    BITMAP "11111000"
    BITMAP "11111000"
    BITMAP "00000000"
    ' Mage: pointed hat and robe.
    BITMAP "00100000"
    BITMAP "01110000"
    BITMAP "11111000"
    BITMAP "01010000"
    BITMAP "01110000"
    BITMAP "11111000"
    BITMAP "01110000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "01010000"
    BITMAP "01110000"
    BITMAP "11111000"
    BITMAP "01110000"
    BITMAP "00000000"

' GRAM 16-23: wall, tree, water, fountain, door, gate, path, training dummy.
tile_bitmaps:
    BITMAP "11111111"
    BITMAP "10001000"
    BITMAP "10001000"
    BITMAP "11111111"
    BITMAP "00100010"
    BITMAP "00100010"
    BITMAP "11111111"
    BITMAP "10001000"

    BITMAP "00111100"
    BITMAP "01111110"
    BITMAP "11111111"
    BITMAP "11111111"
    BITMAP "01111110"
    BITMAP "00111100"
    BITMAP "00011000"
    BITMAP "00011000"

    BITMAP "00000000"
    BITMAP "01100110"
    BITMAP "10011001"
    BITMAP "00000000"
    BITMAP "00000000"
    BITMAP "01100110"
    BITMAP "10011001"
    BITMAP "00000000"

    BITMAP "00011000"
    BITMAP "01011010"
    BITMAP "10011001"
    BITMAP "00011000"
    BITMAP "00111100"
    BITMAP "11111111"
    BITMAP "10000001"
    BITMAP "11111111"

    BITMAP "00111100"
    BITMAP "01100110"
    BITMAP "11011011"
    BITMAP "11011011"
    BITMAP "11011011"
    BITMAP "11011111"
    BITMAP "11011011"
    BITMAP "11011011"

    BITMAP "11111111"
    BITMAP "01010101"
    BITMAP "01010101"
    BITMAP "11111111"
    BITMAP "01010101"
    BITMAP "01010101"
    BITMAP "11111111"
    BITMAP "01010101"

    BITMAP "00000000"
    BITMAP "00100000"
    BITMAP "00000000"
    BITMAP "00000010"
    BITMAP "00000000"
    BITMAP "01000000"
    BITMAP "00000000"
    BITMAP "00000100"

    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "01111110"
    BITMAP "00011000"
    BITMAP "00111100"
    BITMAP "00011000"
    BITMAP "00011000"
    BITMAP "00111100"
