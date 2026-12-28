.global main, project_road, road, blit_pair, draw_screen
.global sprite_bank, cache_player, cache_traffic, cache_dust, draw_player, draw_traffic
.global player_cache, flame_cache, traffic_cache, dust_cache, prop_cache, cache_prop
.global road_pixels, first_done, second_pixels, row_done, finish_blit, clear_planes
.global bump_sound, coin_sound, kick_sound, hurt_sound
.global prepare_player, beam_time, direct_count, player_window, clear_player
.global clear_distant, traffic_count
.global draw_gate
.include "common/v6_consts.asm"
.include "common/v6_macros.asm"
.include "os/v6_fdd_macros.asm"
.include "sound/v6_gc_consts.asm"

FIELD_LEN .filesize "build/FIELD.BIN"
ROAD_LEN .filesize "build/ROAD.BIN"
MID_LEN .filesize "build/MID.BIN"
NEAR_LEN .filesize "build/NEAR.BIN"
MUSIC_LEN .filesize "build/MUSIC.BIN"
CARS_LEN .filesize "build/CARS.BIN"
SCENE_LEN .filesize "build/SCENE.BIN"
STREET_LEN .filesize "build/STREET.BIN"
GATES_LEN .filesize "build/GATES.BIN"
WORK = RAM_DISK_M_BACKBUFF | RAM_DISK_M_8F
.if MUSIC_LEN + 0x8ee0 > 0xa000 || ROAD_LEN != 0x8000 || MID_LEN != 0x4000 || NEAR_LEN != 0x4000
    .error "asset exceeds RAM-disk window"
.endif

main:
            lxi sp, 0x7e00
            ; Keep the palette black while the loader stages sprites in VRAM.
            mvi a, PALETTE_UPD_REQ_YES
            sta v6_palette_update_request
            call v6_sfx_player_init
            ; Before installing the field, VRAM is scratch for the FDD loader.
            lxi h, cars_file
            call fdd_load
            jc disk_error
            lxi h, 0x8000 + CARS_LEN
            mvi a, RAM_DISK_S0
            call install_bank
            lxi h, scene_file
            call fdd_load
            jc disk_error
            lxi h, 0x8000 + SCENE_LEN
            mvi a, RAM_DISK_S1
            call install_bank
            lxi h, street_file
            call fdd_load
            jc disk_error
            lxi h, 0x8000 + STREET_LEN
            mvi a, RAM_DISK_S2
            call install_bank
            lxi h, gates_file
            call fdd_load
            jc disk_error
            lxi h, 0x8000 + GATES_LEN
            mvi a, RAM_DISK_S3
            call install_bank
            call loading_bar
            mvi a, PALETTE_UPD_REQ_YES
            sta v6_palette_update_request
            lxi h, files
            mvi d, 0x87
            mvi e, 5
load_resource:
            push d
            push h
            call fdd_load
            jc disk_error
            pop h
            lxi b, field_file - files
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
            lxi h, sync_timer
            di
            shld controls_check_func_ptr
            ei
            mvi a, RAM_DISK_S_BACKBUFF
            call copy_room
            lxi h, game_palette
            xra a
            call copy_palette_request_update
            jmp play

; Read ordinary VRAM while PUSH writes the same addresses on RAM disk 0.
; Only used at boot, before starting music.
install_bank:
            di
            out RAM_DISK0_PORT
            xchg
            lxi h, 0
            dad sp
            shld install_sp + 1
            xchg
            sphl
install_word:
            dcx h
            mov b, m
            dcx h
            mov c, m
            push b
            mov a, h
            xri 128
            ora l
            jnz install_word
            out RAM_DISK0_PORT
install_sp:
            lxi sp, 0
            ei
            ret

; First controls IRQ only. PIT 2 counts 312 lines of 96 ticks, mode 2.
sync_timer:
            mvi a, 0xb4
            out PORT_TIMER
            xra a
            out TIMER_PORT_CH2
            mvi a, 0x75
            out TIMER_PORT_CH2
            lxi h, sample_controls
            shld controls_check_func_ptr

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
            mvi b, 15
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

.macro CLEAR_PAIR(width, height)
            mov e, l
            mvi c, 2
@plane:
            mvi b, width
@column:
            xra a
            .loop height
                mov m, a
                inr l
            .endloop
            mov l, e
            inr h
            dcr b
            jnz @column
            mov a, h
            adi 32 - width
            mov h, a
            dcr c
            jnz @plane
.endmacro

.macro ROAD_PAIRS(count)
            .loop count
                pop b
                mov m, c
                inr h
                mov m, b
                inr h
            .endloop
.endmacro

; Latch PIT 2 and shift bit 7 of the low byte into the high byte.
.macro READ_BEAM()
            mvi a, 0x80
            out PORT_TIMER
            in TIMER_PORT_CH2
            ral
            in TIMER_PORT_CH2
            ral
.endmacro

; Leave the old car visible until we can restore and composite it together.
.macro ROAD_PLANE()
            ; The first POP immediately follows EI so IRQ repair has valid BC.
            mov m, c
            inr h
            mov m, b
            inr h
            ROAD_PAIRS(6)
            mov a, l
            sui 72
            cpi 24
            jnc @plain
            pop b
            pop b
            pop b
            mov a, h
            adi 6
            mov h, a
            jmp @right
@plain:
            ROAD_PAIRS(3)
@right:
            ROAD_PAIRS(6)
.endmacro

; Only the two low planes need erasing; the road replaces the high planes.
clear_player:
            lxi h, 0xce48
            CLEAR_PAIR(5, 24)
            ret
clear_distant:
            lhld last_traffic
            mov a, h
            ora a
            rz
            mvi l, 114
            CLEAR_PAIR(2, 16)
            ret
clear_planes:
            mvi a, WORK
            RAM_DISK_ON_BANK()
            lda buffered
            ora a
            cnz clear_player
            lhld last_traffic
            call clear_object
            lhld last_prop
            call clear_object
            RAM_DISK_OFF()
            ret
clear_object:
            mov a, h
            ora a
            rz
            ; Keep the maximum traffic footprint below the skyline.
            mov a, l
            cpi 109
            jc clear_traffic
            mvi l, 108
clear_traffic:
            CLEAR_PAIR(4, 22)
            ret

; Integrate the centerline in 10.6 fixed point from horizon to bumper.
project_road:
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
            ret

road:
            call clear_planes
            lda ready
            ora a
            jnz cache_ready
            ; A result notice overwrites the road between races.
            lxi h, row_cache
            mvi b, 128
reset_cache:
            mov m, a
            inx h
            dcr b
            jnz reset_cache
cache_ready:
            xra a
            sta direct_traffic
            lda phase
            sta road_phase + 1
            lxi h, 0
            dad sp
            shld restore_stack + 1
            lxi d, centers + 63
            mvi l, 66
            mvi a, RAM_DISK_S3
road_bank:
            sta source_bank + 1
            mvi a, 0xfc
road_row:
            ; Park SP before changing banks or reusing BC for the row cache.
            ; Otherwise IRQ repair writes BC over the last template word.
            lxi sp, STACK_TEMP_ADDR
            sta row_base + 1
            mvi b, 0
            ; Buffer the traffic band, write other road pixels directly.
            lda traffic_end
            cmp l
            jc source_bank
            jz source_bank
            lda traffic_first
            cmp l
            jc inside_band
            jnz source_bank
            mvi b, 128
            jmp start_band
inside_band:
            mvi b, 128
            lda direct_traffic
            ora a
            jnz source_bank
buffer_row:
            lda source_bank + 1
            ori WORK
            jmp select_row
; A distant vehicle occupies at most two columns. From the first covered
; row to the horizon budget 10 units per road row plus 41 for IRQ and actors.
; SP is parked, so latch inline rather than calling a timer subroutine.
start_band:
            cpi 114
            jc buffer_row
            lda prop + 1
            ora a
            jnz buffer_row
            lda ready
            ora a
            jz buffer_row
            lda last_traffic + 1
            ora a
            jz check_band_time
            lda last_traffic
            cpi 114
            jc buffer_row
check_band_time:
            mvi a, 130
            sub l
            add a
            mov c, a
            add a
            add a
            add c
            ; Next horizon at ~110, with 234 units per frame.
            sui 83
            jnc band_limit
            xra a
band_limit:
            mov c, a
            READ_BEAM()
            cpi 90
            jnc buffer_row
            cmp c
            jc buffer_row
            mvi a, 1
            sta direct_traffic
            lda traffic_count
            inr a
            sta traffic_count
source_bank:
            mvi a, 0
select_row:
            RAM_DISK_ON_BANK()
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
            xra b
            mov h, a
            ldax d
            dcx d
            rrc
            rrc
            rrc
            jnc no_four
            inr h
no_four:
            ; Bit 2 selected the page. Move original bit 1 to the half-page.
            ani 0x5f
            cpi 64
            jc byte_offset
            adi 64
byte_offset:
            cma
            adi 33
            mov l, a
            ; Keep each source for the deferred window. Clear bit 15 on
            ; traffic rows so the next frame must repaint the old footprint.
            lda road_y + 1
            sui 66
            add a
            adi <row_cache
            mov c, a
            mvi a, >row_cache
            aci 0
            mov b, a
            mov a, h
            ora a
            jp invalidate_row
            ldax b
            cmp h
            jnz cache_row
            inx b
            ldax b
            cmp l
            jnz cache_offset
            lda road_y + 1
            mov l, a
            jmp row_done
invalidate_row:
            stax b
            ori 128
            mov h, a
            inx b
            jmp cache_offset
cache_row:
            mov a, h
            stax b
            inx b
cache_offset:
            mov a, l
            stax b
draw_row:
            mov a, l
            adi 64
            sta second_x + 1
            mov a, h
            sta second_x + 2
            di
            sphl
            ei
            pop b
road_y:
            lxi h, 0x8000
road_pixels:
            ROAD_PLANE()
first_done:
            mov a, l
second_x:
            lxi h, 0
            di
            sphl
            ei
            pop b
            mov l, a
            mvi h, 0xa0
second_pixels:
            ROAD_PLANE()
row_done:
            inr l
            mov a, l
            cpi 82
            mvi a, RAM_DISK_S2
            jz road_bank
            mov a, l
            cpi 98
            mvi a, RAM_DISK_S0
            jz road_bank
            mov a, l
            cpi 130
            jz finish_blit
            lda row_base + 1
            sui 4
            jmp road_row

; Player rows 160..183 scan at approximately 84..66 remaining units.
; Leave a guard at both ends and budget 144 units for restore, draw and IRQ.
prepare_player:
            lda overlap
            ora a
            jnz buffered_player
            READ_BEAM()
            sta beam_time
            cpi 60
            jc direct_player
            cpi 232
            jc buffered_player
            cpi 235
            jnc buffered_player
direct_player:
            xra a
            sta buffered
            lxi h, direct_count
            inr m
            call player_window
            jmp clear_player
buffered_player:
            mvi a, 1
            sta buffered
            mvi a, WORK
            jmp player_window

; A selects VRAM or WORK. Restore both high planes from the same road
; templates as the outer columns, without staging a second copy in RAM.
player_window:
            sta window_mode + 1
            ori RAM_DISK_S3
            RAM_DISK_ON_BANK()
            lxi h, 0
            dad sp
            shld restore_stack + 1
            lxi d, row_cache + 12
            mvi a, 72
window_row:
            sta window_y + 1
            ldax d
            ori 128
            mov h, a
            inx d
            ldax d
            inx d
            adi 14
            mov l, a
            adi 64
            sta window_second + 1
            mov a, h
            sta window_second + 2
            di
            sphl
            ei
            pop b
window_y:
            lxi h, 0x8e00
            mov m, c
            inr h
            mov m, b
            inr h
            ROAD_PAIRS(2)
            mov a, l
window_second:
            lxi h, 0
            di
            sphl
            ei
            pop b
            mov l, a
            mvi h, 0xae
            mov m, c
            inr h
            mov m, b
            inr h
            ROAD_PAIRS(2)
            inr l
            mov a, l
            cpi 96
            jz finish_blit
            cpi 82
            jnz window_row
            lxi sp, STACK_TEMP_ADDR
window_mode:
            mvi a, 0
            ori RAM_DISK_S2
            RAM_DISK_ON_BANK()
            mvi a, 82
            jmp window_row

blit_pair:
            ; Keep low-plane actor copies below the live skyline panels.
            mov a, h
            cpi 0xc0
            jc blit_ready
            mov a, l
            cpi 109
            jc blit_ready
            mvi l, 108
blit_ready:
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
            mvi d, 2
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

; Four planes of precomposited, 64-row columns. Only update changed panels.
draw_gate:
            mov a, l
            cpi 8
            lxi d, 0x8960
            mvi b, 6
            jc gate_rect
            lxi d, 0x8982
            mvi b, 14
gate_rect:
            mov a, b
            sta gate_width + 1
            mvi a, 32
            sub b
            sta gate_stride + 1
            dad h
            lxi b, gate_table
            dad b
            mov c, m
            inx h
            mov b, m
            lxi h, 0
            dad sp
            shld cache_sp + 1
            mov h, b
            mov l, c
            di
            mvi a, RAM_DISK_S3
            sta sprite_bank
            out RAM_DISK0_PORT
            sphl
            xchg
            mvi d, 4
gate_width:
            mvi e, 0
            ei
gate_column:
            .loop 32
                pop b
                mov m, c
                inr l
                mov m, b
                inr l
            .endloop
            mov a, l
            sui 64
            mov l, a
            inr h
            dcr e
            jnz gate_column
            mov a, h
gate_stride:
            adi 0
            mov h, a
            dcr d
            jnz gate_width
            jmp cache_done

; The second flame phase has its own slot to avoid reloading while boosting.
cache_player:
            mov a, l
            cpi FLAME_ALT
            lxi h, player_cache
            jc set_player
            lxi h, flame_cache
set_player:
            shld player_jump + 1
            jmp cache_pose
cache_traffic:
            mov a, l
            lxi h, traffic_cache
            jmp cache_pose
cache_prop:
            mov a, l
            lxi h, prop_cache
            jmp cache_pose
cache_dust:
            mov a, l
            lxi h, dust_cache
cache_pose:
            ; The tag immediately before each slot is index + 1 (zero = empty).
            dcx h
            inr a
            cmp m
            rz
            mov m, a
            dcr a
            inx h
            shld cache_dest + 1
            mov l, a
            mvi h, 0
            dad h
            dad h
            lxi d, actor_table
            dad d
            mov e, m
            inx h
            mov d, m
            inx h
            mov b, m
            inx h
            mov a, m
            mov c, b
            lxi h, 0
            dad sp
            shld cache_sp + 1
            xchg
            di
            sta sprite_bank
            out RAM_DISK0_PORT
            sphl
cache_dest:
            lxi h, 0
            mov a, c
            ei
cache_block:
            .loop 16
                pop b
                mov m, c
                inx h
                mov m, b
                inx h
            .endloop
            dcr a
            jnz cache_block
cache_done:
            di
cache_sp:
            lxi sp, 0
            xra a
            sta sprite_bank
            out RAM_DISK0_PORT
            ei
            ret

draw_traffic:
            lda direct_traffic
            ora a
            jnz traffic_target
            mvi a, WORK
            RAM_DISK_ON_BANK()
traffic_target:
            mov d, l
            lxi b, 255
            call traffic_cache
            lhld prop
            mov a, h
            ora a
            jz traffic_done
            sui 64
            mov h, a
            mov d, l
            call prop_cache
traffic_done:
            RAM_DISK_OFF()
            ret

draw_player:
            lda buffered
            ora a
            jz player_target
            mvi a, WORK
            RAM_DISK_ON_BANK()
player_target:
            lxi h, 0x8e48
            mov d, l
            lxi b, 255
player_jump:
            call player_cache
            lda dust_ticks
            ora a
            jz player_done
            lxi h, 0x8e48
            mov d, l
            call dust_cache
player_done:
            RAM_DISK_OFF()
            ret

; Compiled columns use D for the row origin and B/C for solid bytes.
draw_screen:
            xchg
            lda sprite_index
            add a
            mov l, a
            mvi h, 0
            lxi b, sprite_table
            dad b
            mov a, m
            inx h
            mov h, m
            mov l, a
            shld panel_jump + 1
            xchg
            mov d, l
            lxi b, 255
panel_jump:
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
disk_stopped:
            jmp disk_stopped

music_name:  .text "MUSIC   BIN"
field_name:  .text "FIELD   BIN"
road_name:   .text "ROAD    BIN"
mid_name:    .text "MID     BIN"
near_name:   .text "NEAR    BIN"
cars_name:   .text "CARS    BIN"
scene_name:  .text "SCENE   BIN"
street_name: .text "STREET  BIN"
gates_name:  .text "GATES   BIN"
cars_file:   FDD_LOAD_PARAMS(cars_name, 0, 0x8000, CARS_LEN)
scene_file:  FDD_LOAD_PARAMS(scene_name, 0, 0x8000, SCENE_LEN)
street_file: FDD_LOAD_PARAMS(street_name, 0, 0x8000, STREET_LEN)
gates_file:  FDD_LOAD_PARAMS(gates_name, 0, 0x8000, GATES_LEN)
files:
            FDD_LOAD_PARAMS(music_name, RAM_DISK_S2, _gc_song_data, MUSIC_LEN)
field_file:
            FDD_LOAD_PARAMS(field_name, RAM_DISK_S1, 0x8000, FIELD_LEN)
            FDD_LOAD_PARAMS(road_name, RAM_DISK_S0, 0x8000, ROAD_LEN)
            FDD_LOAD_PARAMS(mid_name, RAM_DISK_S2, 0xc000, MID_LEN)
            FDD_LOAD_PARAMS(near_name, RAM_DISK_S3, 0xc000, NEAR_LEN)

.pack
sprite_bank: .storage 1
            .storage 1
player_cache: .storage 2048
            .storage 1
flame_cache: .storage 2048
            .storage 1
traffic_cache: .storage 2048
            .storage 1
prop_cache: .storage 2048
            .storage 1
dust_cache: .storage 768
beam_time: .storage 1
direct_count: .storage 1
traffic_count: .storage 1
row_cache:  .storage 128
.endpack
