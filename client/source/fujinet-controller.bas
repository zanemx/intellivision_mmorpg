' The server assigns the same palette slot to a hero on every client.
    DIM credential(32), origin(64)
    DIM #room_xy(15), #next_xy(15), mob_players(15)
    CONST ABSENT = $FFFF
    CONST ROOM_BYTES = 105
    CONST GRAM_COUNT = 10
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
CONST PLAYER_KEY = 1
CONST SERVER_KEY = 2
CONST REGISTER_PLAYER = 1
CONST RECORD_LAUNCH = 2
CONST POLL_ROOM = 3
CONST MOVE_IN_ROOM = 4
CONST MAX_X = 152
CONST MAX_Y = 80
CONST STRIDE = 4

    MODE 0,0,0,0,0
    CLS
    DEFINE 0,GRAM_COUNT,avatar_bitmap
    WAIT
    FOR hero = 0 TO 14
        #room_xy(hero) = ABSENT
    NEXT hero
    idle_frames = 0 : mob_count = 0 : bg_count = 0 : roster_size = 0 : was_full = 0
connect:
    IF (PEEK(FN_MAGIC0) AND 255) = 70 AND (PEEK(FN_MAGIC1) AND 255) = 78 THEN
        IF (PEEK(FN_LINK) AND 255) = 1 THEN
            GOSUB load_profile
            IF profile_ready THEN GOTO restore_avatar
        END IF
    END IF
    GOSUB retry_delay
    GOTO connect

restore_avatar:
    request_kind = POLL_ROOM
    GOSUB exchange_room
    IF position_ok = 0 THEN
        GOSUB retry_delay
        GOTO restore_avatar
    END IF
    avatar_x = reply_x : avatar_y = reply_y
    request_kind = RECORD_LAUNCH
    GOSUB api_post
    IF fn_ok THEN GOSUB api_close

play:
    GOSUB room_frame
    target_x = avatar_x : target_y = avatar_y
    IF CONT1.left THEN
        IF target_x >= STRIDE THEN target_x = target_x - STRIDE ELSE target_x = 0
    ELSEIF CONT1.right THEN
        IF target_x <= MAX_X - STRIDE THEN target_x = target_x + STRIDE ELSE target_x = MAX_X
    END IF
    IF CONT1.up THEN
        IF target_y >= STRIDE THEN target_y = target_y - STRIDE ELSE target_y = 0
    ELSEIF CONT1.down THEN
        IF target_y <= MAX_Y - STRIDE THEN target_y = target_y + STRIDE ELSE target_y = MAX_Y
    END IF
    IF target_x = avatar_x AND target_y = avatar_y THEN
        idle_frames = idle_frames + 1
        IF idle_frames < 22 THEN GOTO play
        request_kind = POLL_ROOM
        GOSUB exchange_room
        IF position_ok THEN
            avatar_x = reply_x : avatar_y = reply_y
        END IF
        GOTO play
    END IF

save_step:
    request_kind = MOVE_IN_ROOM
    GOSUB exchange_room
    IF position_ok = 0 OR reply_x <> target_x OR reply_y <> target_y THEN
        ' A lost reply can follow a successful save. Retry the same absolute position.
        GOSUB retry_delay
        GOTO save_step
    END IF
    avatar_x = reply_x : avatar_y = reply_y
    GOTO play

draw_room: PROCEDURE
    ' Background heroes use the same bitmap split at the four-pixel movement grid.
    ' Reserve MOBs for tile conflicts and for positions off that grid (older saves).
    IF bg_count OR was_full THEN CLS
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
                mob_players(mob_count) = hero : mob_count = mob_count + 1
            END IF
        END IF
    NEXT hero
    mob_page = 0
    FOR mob = 0 TO 7
        IF mob < mob_count THEN
            actor = mob_players(mob)
            GOSUB draw_mob
        ELSE
            SPRITE mob,0
        END IF
    NEXT mob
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
    #card = $0800 + stic_colors(actor)
    ' Let the rear hero's head show when two hardware sprites coincide.
    FOR behind = mob + 1 TO 7
        IF behind >= mob_count THEN EXIT FOR
        IF #room_xy(mob_players(behind)) = #room_xy(actor) THEN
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
            actor = mob_players(mob + mob_page * 8)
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
    position_ok = 0 : idle_frames = 0
    GOSUB api_post
    IF fn_ok = 0 THEN GOTO room_failed
    IF reply_len = 4 THEN
        IF (PEEK(FN_RX) AND 255) = 70 AND (PEEK(FN_RX + 1) AND 255) = 85 THEN
            IF (PEEK(FN_RX + 2) AND 255) = 76 AND (PEEK(FN_RX + 3) AND 255) = 76 THEN
                IF was_full = 0 THEN
                    CLS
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
    IF reply_len = 0 OR reply_len > ROOM_BYTES OR reply_len % 7 <> 0 THEN GOTO room_done
    FOR hero = 0 TO 14
        #next_xy(hero) = ABSENT
    NEXT hero
    FOR record_offset = 0 TO reply_len - 1 STEP 7
        hero = (PEEK(FN_RX + record_offset) AND 255) - 65
        IF hero > 14 THEN GOTO room_done
        IF #next_xy(hero) <> ABSENT THEN GOTO room_done
        pair_offset = record_offset + 1
        GOSUB decode_pair
        IF pair_ok = 0 THEN GOTO room_done
        #next_xy(hero) = pair_x * 256 + pair_y
        IF record_offset = 0 THEN
            next_local = hero : reply_x = pair_x : reply_y = pair_y
        END IF
    NEXT record_offset
    ' Publish only a completely validated snapshot.
    changed = was_full
    FOR hero = 0 TO 14
        IF #room_xy(hero) <> #next_xy(hero) THEN changed = 1
        #room_xy(hero) = #next_xy(hero)
    NEXT hero
    local_slot = next_local : roster_size = reply_len / 7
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

load_profile: PROCEDURE
    profile_ready = 0
    key_id = SERVER_KEY
    GOSUB read_key
    IF fn_ok = 0 THEN RETURN
    origin_len = key_len
    IF origin_len = 0 THEN
        origin_len = 21
        FOR fn_i = 0 TO origin_len - 1
            origin(fn_i) = default_server(fn_i)
        NEXT fn_i
    ELSE
        FOR fn_i = 0 TO origin_len - 1
            origin(fn_i) = PEEK(FN_RX + 2 + fn_i) AND 255
        NEXT fn_i
    END IF
    GOSUB close_key
    IF fn_ok = 0 THEN RETURN
    key_id = PLAYER_KEY
    GOSUB read_key
    IF fn_ok = 0 THEN RETURN
    registering = 0
    IF key_len = 0 THEN
        registering = 1
    ELSE
        IF key_len <> TOKEN_LEN THEN RETURN
        FOR fn_i = 0 TO TOKEN_LEN - 1
            credential(fn_i) = PEEK(FN_RX + 2 + fn_i) AND 255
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
            credential(fn_i) = PEEK(FN_RX + fn_i) AND 255
        NEXT fn_i
        GOSUB api_close
    END IF

    FOR fn_i = 0 TO TOKEN_LEN - 1
        key_char = credential(fn_i)
        IF key_char < 48 OR key_char > 102 THEN RETURN
        IF key_char > 57 AND key_char < 97 THEN RETURN
    NEXT fn_i
    IF registering THEN
        key_id = PLAYER_KEY : key_mode = 1
        GOSUB open_key
        IF fn_ok = 0 THEN RETURN
        FOR fn_i = 0 TO TOKEN_LEN - 1
            POKE (FN_TX + fn_i),credential(fn_i)
        NEXT fn_i
        fn_cmd = $DE : fn_payload = TOKEN_LEN
        GOSUB fuji_call
        IF fn_ok = 0 THEN RETURN
        GOSUB close_key
        GOSUB read_key
        IF fn_ok = 0 OR key_len <> TOKEN_LEN THEN RETURN
        FOR fn_i = 0 TO TOKEN_LEN - 1
            IF (PEEK(FN_RX + 2 + fn_i) AND 255) <> credential(fn_i) THEN RETURN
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
    ' Creator $494D, app 1; separate slots for the token and server origin.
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

' Append /ddd for one coordinate. The protected POST body stays the raw token.
append_coord: PROCEDURE
    POKE (FN_TX + fn_payload),47
    POKE (FN_TX + fn_payload + 1),48 + url_coord / 100
    POKE (FN_TX + fn_payload + 2),48 + (url_coord / 10) % 10
    POKE (FN_TX + fn_payload + 3),48 + url_coord % 10
    fn_payload = fn_payload + 4
    RETURN
END

' On success leave the reply in FN_RX until the caller has consumed it.
api_post: PROCEDURE
    POKE FN_TX,78 : POKE (FN_TX + 1),58
    FOR fn_i = 0 TO origin_len - 1
        POKE (FN_TX + 2 + fn_i),origin(fn_i)
    NEXT fn_i
    fn_payload = origin_len + 2
    IF request_kind = REGISTER_PLAYER THEN
        FOR fn_i = 0 TO 7
            POKE (FN_TX + fn_payload + fn_i),players_path(fn_i)
        NEXT fn_i
        fn_payload = fn_payload + 8
    ELSEIF request_kind = RECORD_LAUNCH THEN
        FOR fn_i = 0 TO 12
            POKE (FN_TX + fn_payload + fn_i),launch_path(fn_i)
        NEXT fn_i
        fn_payload = fn_payload + 13
    ELSE
        FOR fn_i = 0 TO 7
            POKE (FN_TX + fn_payload + fn_i),room_path(fn_i)
        NEXT fn_i
        fn_payload = fn_payload + 8
        IF request_kind = MOVE_IN_ROOM THEN
            url_coord = target_x : GOSUB append_coord
            url_coord = target_y : GOSUB append_coord
        END IF
    END IF
    fn_dev = $71 : fn_cmd = $4F : fn_nparams = 2
    fn_p0 = 13 : fn_p1 = 0
    GOSUB fuji_call
    IF fn_ok = 0 THEN RETURN
    fn_cmd = $4D : fn_nparams = 2 : fn_payload = 0
    fn_p0 = 0 : fn_p1 = 4
    GOSUB fuji_call
    IF fn_ok = 0 THEN GOTO post_failed
    IF request_kind = REGISTER_PLAYER THEN
        ' The PC FujiNet HTTP client requires a nonempty POST body.
        POKE FN_TX,49 : fn_payload = 1
    ELSE
        FOR fn_i = 0 TO TOKEN_LEN - 1
            POKE (FN_TX + fn_i),credential(fn_i)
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
        IF reply_len > ROOM_BYTES THEN GOTO post_failed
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

default_server:
    DATA 104,116,116,112,58,47,47,49,50,55,46,48,46,48,46,49,58,56,48,48,48
players_path:
    DATA 47,112,108,97,121,101,114,115
launch_path:
    DATA 47,108,97,117,110,99,104,45,99,111,117,110,116

room_path:
    DATA 47,118,50,47,114,111,111,109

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
