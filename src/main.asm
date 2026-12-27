.global main, road, blit, blit_pair, draw_actor
.global bump_sound, coin_sound, kick_sound, hurt_sound
.include "common/v6_consts.asm"
.include "common/v6_macros.asm"
.include "os/v6_fdd_macros.asm"
.include "sound/v6_gc_consts.asm"

FIELD_LEN .filesize "build/FIELD.BIN"
ROAD_LEN .filesize "build/ROAD.BIN"
MID_LEN .filesize "build/MID.BIN"
NEAR_LEN .filesize "build/NEAR.BIN"
ACTORS_LEN .filesize "build/ACTORS.BIN"
MUSIC_LEN .filesize "build/MUSIC.BIN"
WORK = RAM_DISK_M_BACKBUFF | RAM_DISK_M_8F
.if ACTORS_LEN + NEAR_LEN > 0x8000 || MUSIC_LEN + 0x8ee0 > 0xa000 || ROAD_LEN != 0x8000 || MID_LEN != 0x4000 || NEAR_LEN != 0x4000
    .error "asset exceeds RAM-disk window"
.endif

main:
            lxi sp, 0x7e00
            call loading_bar
            mvi a, PALETTE_UPD_REQ_YES
            sta v6_palette_update_request
            hlt
            call v6_sfx_player_init
            lxi h, files
            mvi d, 0x87
            mvi e, 6
load_resource:
            push d
            push h
            call fdd_load
            jc disk_error
            pop h
            lxi b, actors_file - files
            dad b
            pop d
            push h
            mov h, d
            mvi b, 3
            mvi a, 255
            mov c, a
            call bar_columns
            mov d, h
            pop h
            dcr e
            jnz load_resource
            CALL_RAM_DISK_FUNC(v6_gc_init_song, RAM_DISK_MUSIC, true)
            CALL_RAM_DISK_FUNC(v6_gc_start, RAM_DISK_MUSIC)
            lxi h, sample_controls
            shld controls_check_func_ptr
            mvi a, RAM_DISK_S_BACKBUFF
            call copy_room
            lxi h, 0x8000 + ACTORS_LEN - 16
            mvi a, RAM_DISK_S3
            call copy_palette_request_update
            jmp play

; v6gel calls controls_check immediately before incrementing the IRQ clock.
sample_controls:
            call controls_keys_check
            lda game_updates_required
            mov e, a
            mvi d, 0
            lxi h, input_history
            dad d
            lda v6_action_code
            mov m, a
            ret

; Use only the high bitplane, independent of the firmware's other planes.
loading_bar:
            lxi h, 0x8000
            xra a
clear_loading_plane:
            .loop 16
                mov m, a
                inr l
            .endloop
            jnz clear_loading_plane
            inr h
            mov a, h
            cpi 0xa0
            mvi a, 0
            jnz clear_loading_plane
            lxi h, v6_palette + 8
            mvi b, 8
bar_palette:
            mvi m, 255
            inx h
            dcr b
            jnz bar_palette
            mvi h, 0x86
            mvi b, 1
            mvi a, 1
            mov c, a
            call bar_columns
            mvi b, 18
            mvi c, 255
            xra a
            call bar_columns
            mvi b, 1
            mvi a, 128
            mov c, a
bar_columns:
            mvi l, 123
            mov m, c
            .loop 8
                inr l
                mov m, a
            .endloop
            inr l
            mov m, c
            inr h
            dcr b
            jnz bar_columns
            ret

bump_sound:
            lxi h, bump_cue
            jmp v6_sfx_play
coin_sound:
            lxi h, coin_cue
            jmp v6_sfx_play
kick_sound:
            lxi h, kick_cue
            jmp v6_sfx_play
hurt_sound:
            lxi h, hurt_cue
            jmp v6_sfx_play
bump_cue:   .word 6200, 6100, 4800, 4700, 3900, 3800, 0
coin_cue:   .word 1520, 1510, 1520, 1510, 1010, 1000, 1010, 1000, 1010, 1000, 0
kick_cue:   .word 2800, 2600, 2100, 1900, 1700, 1500, 1100, 1000, 0
hurt_cue:   .word 2500, 2700, 3300, 3500, 4200, 4400, 5200, 5400, 6500, 6700, 0

copy_room:
            lxi h, SCR_BUFF0_ADDR
            lxi d, SCR_BUFF0_ADDR
            lxi b, 0x8000
            jmp mem_copy_from_ram_disk

; Integrate the centerline in 10.6 fixed point from horizon to bumper.
; Each scanline selects a window of a 1024-byte perspective template.
; Two high planes encode grass/asphalt/curb/paint. Clear the sprite planes.
road:
            lda phase
            sta road_phase + 1
            lhld curvature
            shld curve_step + 1
            lhld gradient
            xchg
            lxi h, 8192
            lxi b, centers
center_row:
            ; At the shoulder, pin off-screen centers to the template edge.
            mov a, h
            ora a
            jm left_limit
            cpi 64
            jnc right_limit
            ; Rotate the low two integer bits from L into H.
            mov a, l
            rlc
            rlc
            ani 3
            sta low_bits + 1
            mov a, h
            add a
            add a
low_bits:
            ori 0
            jmp save_center
left_limit:
            xra a
            jmp save_center
right_limit:
            mvi a, 255
save_center:
            stax b
            inx b
            dad d
            xchg
            push b
curve_step:
            lxi b, 0
            dad b
            pop b
            xchg
            mov a, c
            cpi <(centers + 64)
            jnz center_row
            lxi h, 0
            dad sp
            shld restore_stack + 1
            lxi d, centers + 63
            mvi l, 66
            mvi a, RAM_DISK_S3 | WORK
road_bank:
            di
            RAM_DISK_ON_BANK()
            ei
            mvi a, 0xfc
road_row:
            sta row_base + 1
            mov a, l
            sta road_y + 1
            cma
            sui 126
            adi <paint
            mov l, a
            mvi a, >paint
            aci 0
            mov h, a
            mov a, m
road_phase:
            sui 0
            ani 8
            rrc
            rrc
row_base:
            ori 0
            mov h, a
            ldax d
            dcx d
            rrc
            rrc
            rrc
            jnc no_four
            inr h
no_four:
            ; Negate the byte shift, retaining bit 7 for the two-pixel phase.
            ani 0x9f
            cma
            adi 33
            mov l, a
            adi 64
            sta second_x + 1
            mov a, h
            sta second_x + 2
            di
            sphl
road_y:
            lxi h, 0x8000
            ei
            .loop 16
                pop b
                mov m, c
                inr h
                mov m, b
                inr h
            .endloop
            mov a, l
            di
second_x:
            lxi h, 0
            sphl
            mov l, a
            mvi h, 0xa0
            ei
            .loop 16
                pop b
                mov m, c
                inr h
                mov m, b
                inr h
            .endloop
            xra a
            .loop 64
                mov m, a
                inr h
            .endloop
            inr l
            mov a, l
            cpi 82
            mvi a, RAM_DISK_S2 | WORK
            jz road_bank
            mov a, l
            cpi 98
            mvi a, RAM_DISK_S0 | WORK
            jz road_bank
            mov a, l
            cpi 130
            jz finish_blit
            lda row_base + 1
            sui 4
            jmp road_row

blit:
            mvi a, 4
            jmp plane_count
blit_pair:
            mvi a, 2
plane_count:
            sta blit_planes + 1
            mvi a, RAM_DISK_S_BACKBUFF
copy_rect:
            xchg
            sta copy_bank + 1
            ; Enter the unrolled tail at five bytes per remaining row pair.
            lda rows
            sta row_reset + 1
            rrc
            mov b, a
            add a
            add a
            add b
            cma
            inr a
            mov c, a
            mvi b, 255
            lxi h, copy_end + 5
            dad b
            shld copy_tail + 1
            lda columns
            sta copy_plane + 1
            mov b, a
            mvi a, 32
            sub b
            sta plane_step + 1
            lxi h, 0
            dad sp
            shld restore_stack + 1
copy_bank:
            mvi a, 0
            di
            RAM_DISK_ON_BANK()
            xchg
blit_planes:
            mvi d, 4
copy_plane:
            mvi e, 3
copy_column:
            ; v6gel's IRQ repairs the word below SP from BC after POP B.
            di
            sphl
            ei
            pop b
            mov m, c
            inr l
            mov m, b
            inr l
copy_tail:
            jmp 0
            .loop 31
                pop b
                mov m, c
                inr l
                mov m, b
                inr l
            .endloop
copy_end:
            mov a, l
row_reset:
            sui 0
            mov l, a
            inr h
            dcr e
            jnz copy_column
            mov a, h
plane_step:
            adi 0
            mov h, a
            dcr d
            jnz copy_plane
            jmp finish_blit

draw_actor:
            push h
            lda sprite_index
            mov l, a
            mvi a, RAM_DISK_S3 | WORK
            sta sprite_bank + 1
            mvi h, 0
            dad h
            dad h
            lxi d, sprite_table
            dad d
            mov a, m
            sta sprite_sp + 1
            inx h
            mov a, m
            sta sprite_sp + 2
            inx h
            mov e, m
            inx h
            mov d, m
            pop b
            lxi h, 0
            dad sp
            shld restore_stack + 1
            mov h, b
            mov l, c
sprite_bank:
            mvi a, 0
            di
            RAM_DISK_ON_BANK()
sprite_sp:
            lxi sp, 0
; DE walks column addresses. Leave BC intact for v6gel IRQ stack repair.
dispatch:
            ldax d
            sta column_jump + 1
            inx d
            ldax d
            sta column_jump + 2
            inx d
column_jump:
            jmp 0
.include "build/sprites.asm"
finish_blit:
            di
restore_stack:
            lxi sp, 0
            RAM_DISK_OFF()
            ei
            ret

disk_error:
            di
            mvi a, PORT0_OUT_OUT
            out 0
            xra a
            out 2
            mvi a, 7
            out 0x0c
            hlt

music_name:  .text "MUSIC   BIN"
actors_name: .text "ACTORS  BIN"
field_name:  .text "FIELD   BIN"
road_name:   .text "ROAD    BIN"
mid_name:    .text "MID     BIN"
near_name:   .text "NEAR    BIN"
files:
            FDD_LOAD_PARAMS(music_name, RAM_DISK_S2, _gc_song_data, MUSIC_LEN)
actors_file:
            FDD_LOAD_PARAMS(actors_name, RAM_DISK_S3, 0x8000, ACTORS_LEN)
            FDD_LOAD_PARAMS(field_name, RAM_DISK_S1, 0x8000, FIELD_LEN)
            FDD_LOAD_PARAMS(road_name, RAM_DISK_S0, 0x8000, ROAD_LEN)
            FDD_LOAD_PARAMS(mid_name, RAM_DISK_S2, 0xc000, MID_LEN)
            FDD_LOAD_PARAMS(near_name, RAM_DISK_S3, 0xc000, NEAR_LEN)
