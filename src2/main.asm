.org 0x100
            jmp start
; Emulator counters and the last completed projection.
renders:    .word 0
speed:      .byte 0
steer:      .byte 0
travel:     .word 0
shown_x:    .byte 0
shown_bend: .byte 0
shown_phase: .byte 0
waits:      .word 0
ticks:      .byte 0
shown_writes: .word 0
; Fixed entry and state addresses used by the eight generated row loops.
.if AUDIT
            jmp count_stores
.endif
.if AUDIT == 0
            push b
            ret
            nop
.endif
phase:      .byte 0
previous:
            .loop 64
                .byte 128
            .endloop
.if previous != 0x115
            .error "row loop ABI moved"
.endif
player:     .byte 255
traffic:    .word 0
traffic_pose: .byte 0
direction:  .byte 0
shown_hill: .byte 0
height_offset: .byte 0
ceiling:    .byte 130
hill_step:  .byte 0
next_height: .byte 0
next_ceiling: .byte 130
shown_player: .byte 255
town_bottom: .byte 130
hill_frames: .byte 0
map_one:    .byte 0
map_two:    .byte 0
paint_phase: .byte 0
.if paint_phase != 0x165
            .error "paint phase ABI moved"
.endif
destinations:
            .loop 40
                .byte 0
            .endloop
depth_cache:
            .byte 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19
            .byte 20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39
morph_entry:
            jmp morph
.if morph_entry != 0x1b6
            .error "hill ABI moved"
.endif
turn_age:   .byte 0
turn_side:  .byte 0
far_pose:   .byte 0
pass_tick:  .byte 0
shown_travel: .word 0
shown_section: .byte 127
shown_blast: .byte 0
blast:      .byte 0
sky_shift:  .byte 0
gate:       .byte 0
scene_step: .byte 255
old_left:   .word 0
old_right:  .word 0
next_sky:   .byte 0
next_gate:  .byte 0
left_art:   .word 0
left_pos:   .word 0
right_art:  .word 0
right_pos:  .word 0
last_profile: .word 255
            .byte 0  ; Keep the panel state at $01D6 for the emulator.
lap_no:     .byte 1
seconds:    .word 0
subsecond:  .byte 0
pace_one:   .word 0
pace_two:   .word 0
hud_tick:   .byte 252
hud_speed:  .byte 255
hud_lap:    .byte 0
hud_time:   .word 65535
hud_player: .byte 0
hud_first:  .byte 0
hud_second: .byte 0
            .align 256
            .loop 21
                .byte 0
            .endloop
lane_offsets:
            .loop 64
                .byte 96
            .endloop
.if lane_offsets != 0x215
            .error "lane table moved"
.endif

start:
            di
            lxi sp, 0x8000
            xra a
            out 0x10
            out 0x11
            call load_banks
            mvi a, 0xc3
            sta 0x38
            lxi h, irq
            shld 0x39
            lxi h, 0x8000
            xra a
clear:
            mov m, a
            inx h
            cmp h
            jnz clear
            call load_panel
            ; One sky bitmap in $8000. Constant $E000 selects blue/white.
            mvi a, 33
            out 0x10
            lxi d, 0xd800
            mvi h, 0x80
sky_column:
            mvi l, 130
sky_pixel:
            ldax d
            mov m, a
            inx d
            inr l
            mov a, l
            cpi 166
            jnz sky_pixel
            inr h
            mov a, h
            cpi 160
            jnz sky_column
            mvi a, 32
            out 0x10
            call 0xd800
            xra a
            out 0x10
            mvi h, 0xe0
blue_column:
            mvi l, 130
blue_pixel:
            mvi m, 255
            inr l
            mov a, l
            ora a
            jnz blue_pixel
            inr h
            jnz blue_column
            ei
sync:
            lda ticks
            ora a
            jz sync
            call load_profile
            lxi h, 0
            lxi b, 0
            jmp project
road_idle:
            lda speed
            ora a
            jnz check_motion
            lda hud_speed
            ora a
            cnz instruments
check_motion:
            ; Do not count a polling pass as a frame when motion has stopped.
            lhld travel
            dad h
            dad h
            lda phase
            cmp h
            jnz frame
            lda steer
            mov b, a
            lda offset
            cmp b
            jnz frame
            lda direction
            mov b, a
            lda player
            cmp b
            jz road_idle
frame:
            lda ticks
            sta pass_tick
            ; Bound cross-depth transitions to two alignment steps.
            lda steer
            mov b, a
            lda offset
            mov c, a
            mov a, b
            sub c
            jp positive
            mvi a, 255
            jmp apply
positive:
            ora a
            jz apply
            mvi a, 1
apply:
            add c
            sta offset
            ; Never skip an intermediate depth profile after a late pass.
            lhld shown_travel
            mov b, h
            mov c, l
            lhld travel
            mov a, l
            sub c
            mov d, a
            mov a, h
            sbb b
            jnz limit_step
            mov a, d
            ora a
            jp step_ready
limit_step:
            mov h, b
            mov l, c
            lxi d, 128
            dad d
step_ready:
            shld shown_travel
            mov a, h
            rrc
            ani 127
            sta hill_step
            dad h
            dad h
            mov a, h
            sta phase
            .loop 4
                add a
            .endloop
            sta paint_phase
            call load_profile
            call move_horizon
            call update_lanes
            lda heading
            mov c, a
            lda offset
            call camera_pan
            sta camera
            sub c
            mov l, a
            ral
            sbb a
            mov h, a
            dad h
            dad h
            xchg
            lda bend
            mov l, a
            ral
            sbb a
            mov h, a
            lxi b, 0
            mov a, c
            sub l
            mov c, a
            mov a, b
            sbb h
            mov b, a
            dad h
            dad h
            dad h
            dad h
            dad h
            dad d
project:
.if AUDIT
            xra a
            sta writes
            sta writes + 1
.endif
            xchg
            ; Start the unguarded distant road before the car band.
            push b
            push d
            call draw_cars
            lda heading
            adi 128
            mov h, a
            mvi l, 0
            pop d
            pop b
            mvi a, 32
            sta map_one
            out 0x10
            call 0xa900
            mvi a, 33
            sta map_one
            out 0x10
            call 0xa900
            mvi a, 34
            sta map_one
            out 0x10
            call 0xa900
            lda cars_pending
            ora a
            cnz check_slot
            mvi a, 35
            sta map_one
            out 0x10
            call 0xa900
            xra a
            sta map_one
            out 0x10
            lda cars_pending
            ora a
            cnz check_slot
            mvi a, 32
            sta map_two
            out 0x11
            call 0xa900
            lda cars_pending
            ora a
            cnz check_slot
            mvi a, 33
            sta map_two
            out 0x11
            call 0xa900
            lda cars_pending
            ora a
            cnz check_slot
            lda sky_dirty
            ora a
            jz town_done
            push b
            push d
            push h
            xra a
            sta map_two
            out 0x11
            call panorama
            pop h
            pop d
            pop b
town_done:
            mvi a, 34
            sta map_two
            out 0x11
            call 0xa900
            lda cars_pending
            ora a
            cnz paint_cars
            push b
            push d
            push h
            xra a
            sta map_two
            out 0x11
            call instruments
            pop h
            pop d
            pop b
            ; Leave the last foreground bank for the next upper border.
            ; Even a very light pass then samples fresh steering next time.
            push h
            lda pass_tick
            mov h, a
wait_foreground:
            lda ticks
            cmp h
            jz wait_foreground
foreground_ready:
            pop h
            mvi a, 35
            sta map_two
            out 0x11
            call 0xa900
            xra a
            sta map_two
            out 0x11
            lda blast
            sta shown_blast
            lda player
            sta shown_player
            lhld offset
            shld shown_x
            lda phase
            sta shown_phase
            lda hill_step
            sta shown_hill
.if AUDIT
            lhld writes
            shld shown_writes
.endif
            lhld renders
            inx h
            shld renders
            jmp road_idle

.if AUDIT
count_stores:
            call dispatch
            lhld writes
            dad b
            shld writes
            ret

dispatch:
            push b
            lxi b, 0
            ret
.endif

select_bank:
            ; Eight rows per $a000..$dfff code page, four pages per disk.
            mov a, e
            rrc
            rrc
            rrc
            cpi 4
            jnc second_disk
            ori 32
            out 0x10
            ret
second_disk:
            mov b, a
            xra a
            out 0x10
            mov a, b
            xri 36
            out 0x11
            ret

; Map only $8000..$9fff for the car routines. The road remains on display
; while ordinary writes reach the two now-unmapped overlay planes.
draw_cars:
            mvi a, 1
            sta cars_pending
            lda direction
            sta next_player
            mvi a, 64
            sta map_two
            out 0x11
            lda phase
            ani 4
            rrc
            rrc
            mov l, a
            lda hill_step
            add a
            ora l
            mov l, a
            lda camera
            adi 138
            mov h, a
            mov b, m
            xra a
            sta map_two
            out 0x11
            call traffic_positions
            lda traffic_y
            mov l, a
            shld next_traffic
            mov a, b
            call far_position
            lda far_y
            mov l, a
            shld next_far
            call collision
            jmp early_cars
await_horizon:
            ret
await_band:
            ; Projection is ready. Start VRAM writes behind the lowest
            ; car row, even on frames with no changes to the overlay.
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 56
            jc commit_cars
            ; A long preceding pass can put us in the next upper border.
            cpi 180
            jc band_busy
            cpi 201
            jnc commit_cars
            call scene_pending
            jz commit_cars
band_busy:
            lhld waits
            inx h
            shld waits
            jmp await_band
commit_cars:
            mvi a, 65
            sta map_two
            out 0x11
            call check_far
            jc repaint
            lhld next_traffic
            xchg
            lhld traffic
            lda shown_x
            mov c, a
            lda offset
            cmp c
            jnz repaint
            lda next_height
            mov c, a
            lda height_offset
            cmp c
            jnz repaint
            lda next_player
            mov c, a
            lda player
            cmp c
            jnz repaint
            lda next_ceiling
            mov c, a
            lda ceiling
            cmp c
            jnz moved_car
            lda next_pose
            mov c, a
            lda traffic_pose
            cmp c
            jnz moved_car
            mov a, h
            cmp d
            jnz moved_car
            mov a, l
            cmp e
            jnz moved_car
            lda redraw_far
            ora a
            jz cars_done
moved_car:
            call intersects
            jc repaint
            xchg
            call intersects
            jc repaint
            mvi a, 0
            sta redraw_player
            jmp protected
intersects:
            lda player_column
            sui 4
            mov b, a
            mov a, h
            sub b
            cpi 10
            jnc separate
            jmp vertical_intersection
separate:
            ora a
            ret
repaint:
            mvi a, 1
            sta redraw_player
protected:
            xra a
            sta keep_traffic
            lda next_height
            sta height_offset
            lda redraw_far
            ora a
            cnz erase_far
            lhld traffic
            mov a, h
            ora a
            jz new_car
            call stationary_traffic
            jc new_car
            lda traffic_pose
            ani 31
            adi 4
            call sprite
new_car:
            lda next_ceiling
            sta ceiling
            lda next_player
            sta draw_pose
            mov c, a
            lda player
            cmp c
            jz same_pose
erase_player:
            lda player_column
            cpi 187
            jc clear_start
            dcr a
clear_start:
            mov h, a
            mvi l, 72
            mvi b, 6
            mvi a, 22
            call clear_rect
draw_traffic:
            xra a
            sta map_two
            out 0x11
            lda redraw_far
            ora a
            cnz draw_far
            lhld next_traffic
            shld traffic
            lda next_pose
            sta traffic_pose
            mov d, a
            lda near_kind
            mov e, a
            lda keep_traffic
            ora a
            cz draw_visible
            mvi a, 65
            sta map_two
            out 0x11
            lda redraw_player
            ora a
            jz cars_done
            call draw_player
cars_done:
            xra a
            sta map_two
            out 0x11
            ret
draw_visible:
            mov a, d
            ani 31
            cpi 5
            jnc fleet_sprite
            mov b, a
            lda ceiling
            sub l
            rc
            rz
            mov c, a
            mov a, b
            cpi 4
            mov a, c
            jz medium
            cpi 6
            jnc full_traffic
            adi 10
            jmp fleet_sprite
medium:
            cpi 10
            jnc full_traffic
            adi 15
            jmp fleet_sprite
full_traffic:
            mov a, d
fleet_sprite:
            jmp map_vehicle
sprite:
            call erase_size
            jnc clear_rect
            mvi b, 128
sprite_table:
            add a
            mov c, a
            ldax b
            mov e, a
            inr c
            ldax b
            mov d, a
            push d
            mov d, l
            lda ceiling
            mov e, a
            mvi b, 0
            mvi c, 255
            ret

irq:
            push psw
            push b
            push h
init:
            call setup
            mvi a, 0x8a
            out 0
            mvi a, 254
            out 3
            in 2
            cma
            mov b, a
            mvi a, 255
            out 3
            call race_clock
            lda ticks
            inr a
            sta ticks
            lda speed
            mov c, a
            mov a, b
            ani 128
            jnz brake
            mov a, b
            ani 32
            jz coast
            mov a, c
            cpi 112
            jnc advance
            inr c
            jmp advance
coast:
            mov a, c
            ora a
            jz straight
            dcr c
            jmp advance
brake:
            mov a, c
            sui 4
            jnc braking
            xra a
braking:
            mov c, a
advance:
            mov a, c
            sta speed
            ora a
            jz straight
            lhld travel
            add l
            mov l, a
            jnc moved
            inr h
            cz new_lap
moved:
            shld travel
            mov a, b
            ani 80
            cpi 16
            jz left
            cpi 64
            jnz straight
            mvi a, 2
            call turning
            lda steer
            cpi 216
            jz done
            dcr a
            jmp store
left:
            mvi a, 1
            call turning
            lda steer
            cpi 40
            jz done
            inr a
store:
            sta steer
            jmp done
straight:
            xra a
            sta direction
            sta turn_side
done:
            pop h
            pop b
            pop psw
            ei
            ret

setup:
            mvi a, 0xb4
            out 8
            xra a
            out 9
            mvi a, 0x75
            out 9
            lxi h, initialized
            shld init + 1
            mvi a, 0x88
            out 0
            mvi b, 15
            lxi h, palette + 15
color:
            mov a, b
            out 2
            mov a, m
            out 12
            push psw
            pop psw
            push psw
            pop psw
            dcx h
            dcr b
            out 12
            jp color
initialized:
            ret

palette:    .byte 42,217,255,255,15,15,0,0,155,255,255,255,15,15,0,0
camera:     .byte 0
offset:     .byte 0
bend:       .byte 0
next_traffic: .word 0
next_far:   .word 0
far_car:    .word 0
redraw_far: .byte 0
heading:    .byte 0
traffic_y:  .byte 0
next_pose:  .byte 0
near_kind:  .byte 0
far_y:      .byte 0
next_far_pose: .byte 0
far_kind:   .byte 0
near_base:  .byte 0
far_base:   .byte 0
next_player: .byte 0
redraw_player: .byte 0
writes:     .word 0

panel_name: .text "PANEL   BIN"
panel_file: .word panel_name, 0x8000, 4096
            .byte 0
load_panel:
            lxi h, panel_file
            call fdd_load
            jc disk_error
            lxi h, 0x8000
            mvi d, 160
panel_column:
            mvi e, 0
panel_copy:
            mov a, m
            stax d
            mvi m, 0
            inx h
            inr e
            mov a, e
            cpi 64
            jnz panel_copy
            mvi a, 255
            stax d
            inr e
            stax d
            inr d
            mov a, d
            cpi 224
            jnz panel_column
            mvi h, 224
panel_blue:
            mvi l, 0
panel_base:
            mvi m, 255
            inr l
            mov a, l
            cpi 64
            jnz panel_base
            inr h
            jnz panel_blue
            ret

new_lap:
            push h
            lxi h, 0
            shld pace_one
            shld pace_two
            shld seconds
            pop h
            xra a
            sta subsecond
            lda lap_no
            inr a
            cpi 100
            jc lap_ready
            mvi a, 1
lap_ready:
            sta lap_no
            ret

; Pacers run independently of the local passing-traffic animation.
race_clock:
            lda speed
            ora a
            rz
            lhld pace_one
            mvi a, 90
            call advance_pace
            shld pace_one
            lhld pace_two
            mvi a, 104
            call advance_pace
            shld pace_two
            lda subsecond
            inr a
            cpi 50
            jc clock_tick
            lhld seconds
            inr l
            jnz clock_ready
            dcr l
clock_ready:
            shld seconds
            xra a
clock_tick:
            sta subsecond
            ret
advance_pace:
            add l
            mov l, a
            rnc
            inr h
            rnz
            lxi h, 65535
            ret

load_banks:
            lxi h, load_0
            mvi e, 0
load_next:
            push h
            push d
            call select_bank
            call fdd_load
            jc disk_error
            pop d
            pop h
            lxi b, load_1 - load_0
            dad b
            mov a, e
            adi 8
            mov e, a
            cpi 64
            jnz load_next
            xra a
            out 0x11
            mvi a, 65
            out 0x11
            lxi h, drivers_load
            call fdd_load
            jc disk_error
            jmp load_hills
disk_error:
            mvi a, 0x88
            out 0
            mvi a, 7
            out 12
            jmp disk_error

; During boot the loader destination is already mapped by select_bank.
RAM_DISK_M_8F = 0xe0
.macro CALL_RAM_DISK_FUNC_BANK(func)
            call func
.endmacro
mem_copy:
            mov a, m
            stax d
            inx h
            inx d
            dcx b
            mov a, b
            ora c
            jnz mem_copy
            ret
.include "os/v6_fdd.asm"
.include "scanlines.asm"

turning:
            mov b, a
            lda turn_side
            cmp b
            jz held_turn
            mov a, b
            sta turn_side
            mvi a, 8
            sta turn_age
held_turn:
            lda turn_age
            ora a
            jz sharp_turn
            dcr a
            sta turn_age
            mov a, b
            sta direction
            ret
sharp_turn:
            mov a, b
            adi 24
            sta direction
            ret

load_hills:
            lxi h, hill_load_0
            mvi b, 15
hill_file:
            xra a
            out 0x11
            out 0x10
            push b
            push h
            lxi d, 7
            dad d
            mov c, m
            inx h
            mov a, m
            ora a
            mov a, c
            jnz hill_disk_two
            out 0x10
            jmp hill_read
hill_disk_two:
            out 0x11
hill_read:
            pop h
            push h
            call fdd_load
            jc disk_error
            pop h
            pop b
            lxi d, hill_load_1 - hill_load_0
            dad d
            dcr b
            jnz hill_file
            xra a
            out 0x10
            out 0x11
            ret

draw_pose:  .byte 0
keep_traffic: .byte 0
player_top: .byte 95
; Each table nibble is a displacement in two-pixel units. The low
; two position bits select a shifted pose in the vehicle directory.
traffic_positions:
            mov a, b
            ani 15
            mov c, a
            lda near_base
            add c
            call traffic_column
            mov c, a
            lda next_pose
            ani 31
            ora c
            sta next_pose
            ret
far_position:
            .loop 4
                rrc
            .endloop
            ani 15
            mov c, a
            lda far_base
            add c
            call traffic_column
            mov c, a
            lda next_far_pose
            ani 31
            ora c
            sta next_far_pose
            ret
traffic_column:
            rrc
            rrc
            mov c, a
            ani 31
            ori 160
            mov h, a
            mov a, c
            rrc
            ani 96
            ret

; Directories share the unused tails of three road pages on disk one.
; The coupe has its own page on disk two.
map_vehicle:
            ani 31
            mov c, a
            mov a, d
            ani 96
            ora c
            mov c, a
            mov b, e
            mov a, e
            cpi 149
            jz map_blast
            cpi 224
            jz map_coupe
            cpi 143
            mvi a, 67
            jz vehicle_page
            mov a, e
            cpi 238
            mvi a, 128
            jz vehicle_page
            mvi a, 131
vehicle_page:
            sta map_one
            out 0x10
            mov a, c
            call sprite_table
            xra a
            sta map_one
            out 0x10
            ret
map_coupe:
            mvi a, 128
            jmp map_effect
map_blast:
            mvi a, 64
map_effect:
            sta map_two
            out 0x11
            mov a, c
            call sprite_table
            xra a
            sta map_two
            out 0x11
            ret

vertical_intersection:
            lda player_top
            cmp l
            cmc
            rnz
            ora a
            ret
check_far:
            mvi a, 1
            sta redraw_far
            lhld far_car
            call near_player
            rc
            xchg
            lhld next_far
            call near_player
            rc
            mov a, h
            xra d
            rnz
            mov a, l
            xra e
            rnz
            lda far_pose
            mov b, a
            lda next_far_pose
            xra b
            sta redraw_far
            ret
near_player:
            lda player_column
            sui 3
            mov b, a
            mov a, h
            sub b
            cpi 10
            jnc separate
            jmp vertical_intersection
erase_far:
            lhld far_car
            mov a, h
            ora a
            rz
            lda far_pose
            ani 31
            adi 4
            jmp sprite
draw_far:
            lhld next_far
            shld far_car
            lda next_far_pose
            sta far_pose
            mov d, a
            lda far_kind
            mov e, a
            jmp draw_visible
; Preserve an unchanged car outside both player footprints, including
; the extra column cleared during a lateral step.
stationary_traffic:
            xchg
            lhld next_traffic
            xchg
            mov a, h
            xra d
            rnz
            mov a, l
            xra e
            rnz
            lda traffic_pose
            mov b, a
            lda next_pose
            xra b
            rnz
            call vertical_intersection
            jnc keep_car
            lda player_column
            sui 5
            mov b, a
            mov a, h
            sub b
            cpi 12
            cmc
            rnc
keep_car:
            mvi a, 1
            sta keep_traffic
            stc
            ret

same_pose:
            lda shown_x
            mov b, a
            lda offset
            sub b
            jz draw_traffic
            cpi 1
            jz slide_left
            mov a, c
            cpi 2
            jz check_right
            cpi 26
            jnz erase_player
check_right:
            mov a, b
            cpi 40
            jz erase_player
            jmp slide_clear
slide_left:
            mov a, c
            cpi 1
            jz check_left
            cpi 25
            jnz erase_player
check_left:
            mov a, b
            cpi 216
            jz erase_player
slide_clear:
            ; The opaque path covers up to one extra column on each side.
            lhld next_far
            call near_player
            jc erase_player
            lhld next_traffic
            lda player_column
            sui 5
            mov b, a
            mov a, h
            sub b
            cpi 12
            jnc slide
            call vertical_intersection
            jc erase_player
slide:
            mov a, c
            cpi 3
            jnc sharp_slide
            adi 26
sharp_slide:
            adi 2
            sta draw_pose
            jmp draw_traffic

; The upper border is a second safe car slot.
cars_pending: .byte 0
check_slot:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 59
            rnc
            xra a
            sta map_one
            out 0x10
            jmp paint_cars
early_cars:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 180
            jc await_horizon
            cpi 201
            jnc paint_cars
            call scene_pending
            jnz await_horizon
            jmp paint_cars
scene_pending:
            lda phase
            ani 7
            cpi 3
            jnc compare_scene
            xra a
            ret
compare_scene:
            ; Consecutive gantry steps have no shoulder sprites to repaint.
            lda gate
            ora a
            jz compare_props
            mov b, a
            lda next_gate
            cmp b
            ret
compare_props:
            lda scene_step
            mov b, a
            lda hill_step
            cmp b
            ret
paint_cars:
            xra a
            sta cars_pending
            push b
            push d
            push h
            call await_band
            call decorate
            pop h
            pop d
            pop b
            ret

; The player leads the camera through the middle of the road.
camera_pan:
            ora a
            jm pan_negative
            adi 2
            jmp halve_pan
pan_negative:
            inr a
halve_pan:
            mov b, a
            add a
            mov a, b
            rar
            mov b, a
            add a
            mov a, b
            rar
            ret

player_column: .byte 173
draw_player:
            lda offset
            adi 40
            mov e, a
            mvi d, 0
            lxi h, player_positions
            dad d
            mov c, m
            mov a, c
            rrc
            rrc
            rrc
            ani 31
            ori 160
            sta player_column
            mov h, a
            mvi l, 72
            ; Aligned poses live with traffic. The other three phases
            ; execute in the second disk's spare $E000 windows.
            mvi b, 128
            mov a, c
            ani 6
            jz player_ready
            rrc
            ori 128
            sta map_two
            out 0x11
            mvi b, 224
player_ready:
            lda next_player
            sta player
            lda draw_pose
            jmp sprite_table

load_profile:
            lda phase
            ani 4
            mov b, a
            lda hill_step
            mov c, a
            lhld last_profile
            cmp l
            jnz profile_changed
            mov a, b
            cmp h
            rz
profile_changed:
            ; The generated 31 POP/SHLD pairs take under five PIT units.
            lxi h, 0
            dad sp
            shld profile_sp + 1
profile_window:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 6
            jc profile_window
            mov h, b
            mov l, c
            shld last_profile
            lda phase
            ani 4
            rrc
            rrc
            ori 66
            sta map_two
            out 0x11
            lda hill_step
            mov l, a
            mvi h, 0
            .loop 6
                dad h
            .endloop
            mov a, h
            ori 128
            mov h, a
            jmp read_profile
profile_done:
            xra a
            sta map_two
            out 0x11
            lda next_sky
            mov b, a
            lda sky_shift
            xra b
            sta sky_dirty
            ret

; A hit during the closest approach replaces the traffic car until
; the next pass. Reuse the four shift combinations for blast poses.
collision:
            lda hill_step
            ani 15
            sui 11
            cpi 4
            jnc no_hit
            mov b, a
            lda blast
            ora a
            jnz exploding
            mov a, b
            ora a
            rnz
            lda offset
            adi 40
            mov e, a
            mvi d, 0
            lxi h, player_positions
            dad d
            mov a, m
            adi 20
            mov c, a
            lda next_traffic + 1
            .loop 3
                add a
            .endloop
            adi 16 + 24
            sub c
            cpi 49
            rnc
exploding:
            ; Lift the plume above the player's roof. The pickup's narrow
            ; lane gap needs one more column clear of the distant car.
            lhld next_traffic
            mov a, l
            adi 16
            mov l, a
            lda next_ceiling
            sui 22
            cmp l
            jnc plume_visible
            mov l, a
plume_visible:
            lda hill_step
            ani 48
            cpi 16
            jnz plume_ready
            inr h
plume_ready:
            shld next_traffic
            mov a, b
            inr a
            sta blast
            mov a, b
            rrc
            rrc
            rrc
            ori 134
            sta next_pose
            mvi a, 149
            sta near_kind
            ret
no_hit:
            xra a
            sta blast
            ret

decorate:
            lda scene_step
            cpi 255
            jz scene_due
            lda phase
            ani 7
            cpi 3
            rc
scene_due:
            lda hill_step
            mov b, a
            lda scene_step
            cmp b
            rz
            mov a, b
            sta scene_step
            lhld old_left
            call clear_prop
            lhld old_right
            call clear_prop
            lda next_gate
            mov b, a
            lda gate
            cmp b
            cnz draw_gate
            mvi a, 128
            sta map_two
            out 0x11
            lhld left_pos
            shld old_left
            xchg
            lhld left_art
            call draw_prop
            lhld right_pos
            shld old_right
            xchg
            lhld right_art
            call draw_prop
            xra a
            sta map_two
            out 0x11
            ret

draw_gate:
            mov a, b
            sta gate
            cpi 2
            jz finish_gate
            mvi a, 64
            sta map_one
            out 0x10
            mov a, b
            ora a
            cz 0x9a00
            cnz 0x9200
            jmp gate_done
finish_gate:
            mvi a, 66
            sta map_one
            out 0x10
            call 0x9800
gate_done:
            xra a
            sta map_one
            out 0x10
            ret

clear_prop:
            mov a, h
            ora a
            rz
            mvi b, 3
            mvi a, 16
            jmp clear_rect

; Only a car emerging over the crest needs the clipped erase program.
erase_size:
            mov b, a
            sui 5
            mov c, a
            mov a, b
            cpi 9
            mvi a, 16
            jz erase_full
            mvi a, 22
            jnc erase_full
            mov a, b
            cpi 7
            mvi a, 6
            jz erase_small
            mvi a, 10
erase_small:
            mov e, a
            lda ceiling
            sub l
            cmp e
            mov a, b
            rc
            mov a, e
erase_full:
            mov b, c
            ora a
            ret

; HL points at the bottom row, A = even height, B = columns.
clear_rect:
            mov d, h
            add l
            mov e, a
            sub l
            rrc
            mov c, a
            lxi h, push_end
            mov a, l
            sub c
            mov l, a
            jnc push_page
            dcr h
push_page:
            shld push_start + 1
            lxi h, 0
            dad sp
            shld restore_sp + 1
            xchg
            lxi d, 0
            mov c, b
            ; Never mask the IRQ pulse. Allow one 256-cycle unit per
            ; column on both planes, including the stack restore.
            mov a, b
            add a
            sta clear_budget + 1
clear_window:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
clear_budget:
            cpi 12
            jc clear_window
            di
clear_column:
            sphl
push_start:
            jmp push_end
            .loop 11
                push d
            .endloop
push_end:
            inr h
            dcr b
            jnz clear_column
            mov a, h
            sub c
            cpi 192
            jnc restore_sp
            adi 32
            mov h, a
            mov b, c
            jmp clear_column
restore_sp:
            lxi sp, 0
            ei
            ret
draw_prop:
            mov a, d
            ora a
            rz
            lxi b, prop_table
            mov a, l
            cpi 24
            jc prop_local
            lxi b, 0xf600 - 24
prop_local:
            dad b
            mov c, m
            inx h
            mov b, m
            push b
            mov h, d
            mov d, e
            ret

; Two pre-shifted town strips provide four-pixel horizontal steps.
sky_dirty:  .byte 0
panorama:
            lda next_sky
            mov b, a
            lda next_ceiling
            mov c, a
            lda town_bottom
            cmp c
            jnz sky_due
            ; After the skyline scans out, use the slack before the IRQ.
            lda pass_tick
            mov c, a
            lda ticks
            cmp c
            rnz
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 90
            rnc
            cpi 60
            jnc sky_due
            lda gate
            ora a
            rnz
            lda sky_shift
            sub b
            adi 4
            cpi 9
            rc
            lda phase
            ani 7
            cpi 6
            rc
sky_due:
            lda next_ceiling
            sta town_bottom
            mov c, a
            xra a
            sta sky_dirty
            mov a, b
            sta sky_shift
            rrc
            rrc
            rrc
            ani 31
            ori 128
            mov d, a
            mov a, b
            ani 4
            lxi h, 0xd800
            jz sky_source
            lxi h, 0xda00
sky_source:
            mvi a, 34
            sta map_one
            out 0x10
            mvi b, 32
            ; A full strip takes under 56 PIT units. Never borrow SP
            ; across an IRQ, even if the preceding road pass ran late.
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 60
            jc sky_copy
            mov a, d
            xchg
            lxi h, 0
            dad sp
            shld sky_sp + 1
            xchg
            di
            sphl
            mov h, a
sky_burst:
            mov l, c
            .loop 8
                pop d
                mov m, e
                inr l
                mov m, d
                inr l
            .endloop
            mvi m, 0
            inr h
            mov a, h
            ani 159
            mov h, a
            dcr b
            jnz sky_burst
sky_sp:
            lxi sp, 0
            ei
            jmp sky_done
sky_copy:
            mov e, c
            .loop 16
                mov a, m
                stax d
                inr l
                inr e
            .endloop
            xra a
            stax d
            inr d
            mov a, d
            ani 159
            mov d, a
            mov a, l
            ora a
            jnz sky_page
            inr h
sky_page:
            dcr b
            jnz sky_copy
sky_done:
            xra a
            sta map_one
            out 0x10
            ret

; Convert just the crossing scanline between sky and grass. The remaining
; rows retain their physical keys, including the fixed foreground.
move_horizon:
            lda next_ceiling
            mov l, a
            lda town_bottom
            cmp l
            rz
            ; Change the crossing row and the roofline together. Start
            ; before the roof scans or after the lowest possible horizon.
horizon_window:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 86
            jc horizon_ready
            ; A lower horizon leaves more time before the roofs scan.
            sub l
            jc horizon_window
.if AUDIT
            ; Counted first-row stores need extra time before scanout.
            cpi 69
.endif
.if AUDIT == 0
            cpi 55
.endif
            jc horizon_window
horizon_ready:
            lda town_bottom
            cmp l
            mov b, a
            mvi a, 1
            sta sky_dirty
            lda hill_frames
            inr a
            sta hill_frames
            mvi h, 224
            mvi a, 255
            jnc set_sky
            mov l, b
            mvi a, 150
            sub l
            mov e, a
            mvi d, 1
            xra a
            stax d
            mvi h, 128
            call horizon_plane
            mvi h, 224
set_sky:
            call horizon_plane
            jmp panorama
horizon_plane:
            .loop 32
                mov m, a
                inr h
            .endloop
            ret

; Update at most once per four refreshes. Only the digits and dots
; change; the instrument faces and the course outline stay in VRAM.
instruments:
            lda ticks
            mov b, a
            lda hud_tick
            mov c, a
            mov a, b
            sub c
            cpi 4
            rc
            mov a, b
            sta hud_tick
            lda speed
            mov b, a
            lda hud_speed
            cmp b
            cnz speedometer
            lda lap_no
            mov b, a
            lda hud_lap
            cmp b
            jz show_time
            mov a, b
            sta hud_lap
            lxi d, 0xb02e
            call two_digits
show_time:
            lhld seconds
            mov a, l
            mov b, a
            lda hud_time
            cmp b
            jz show_map
            shld hud_time
            lxi d, 0xae0e
            mov a, b
            call three_digits
show_map:
            lda hud_first
            mvi b, 160
            call unmark
            lda hud_second
            mvi b, 160
            call unmark
            lda hud_player
            mvi b, 192
            call unmark
            lda pace_one + 1
            sta hud_first
            mvi b, 160
            call mark_car
            lda pace_two + 1
            sta hud_second
            mvi b, 160
            call mark_car
            lda shown_travel + 1
            sta hud_player
            mvi b, 192
            jmp mark_car
unmark:
            call map_dot
            mov a, m
            ora c
            mov m, a
            inr l
            mov a, m
            ora c
            mov m, a
            ret
mark_car:
            call map_dot
            mov a, c
            cma
            mov c, a
            mov a, m
            ana c
            mov m, a
            inr l
            mov a, m
            ana c
            mov m, a
            ret
map_dot:
            ani 254
            mov e, a
            mvi d, 0
            lxi h, course
            dad d
            rrc
            mov e, a
            dad d
            mov a, m
            add b
            inx h
            mov e, m
            inx h
            mov c, m
            mov h, a
            mov l, e
            ret
speedometer:
            mov a, b
            sta hud_speed
            add a
            lxi d, 0xc222
            call three_digits
            lda hud_speed
            mvi b, 0
            ora a
            jz gear_done
gear_loop:
            inr b
            cpi 24
            jc gear_done
            sui 24
            jmp gear_loop
gear_done:
            push psw
            mov a, b
            lxi d, 0xaa22
            call digit
            pop psw
            lxi h, 0xc3ff
            mvi b, 9
rpm_bar:
            mvi l, 11
            sui 3
            push psw
            mvi a, 129
            jnc rpm_lit
            mvi a, 255
rpm_lit:
            .loop 6
                mov m, a
                inr l
            .endloop
            pop psw
            jnc rpm_next
            xra a
rpm_next:
            inr h
            dcr b
            jnz rpm_bar
            ret
three_digits:
            mvi b, 100
            call place
two_digits:
            mvi b, 10
            call place
            jmp digit
place:
            mvi c, 0
place_loop:
            cmp b
            jc place_done
            sub b
            inr c
            jmp place_loop
place_done:
            push psw
            mov a, c
            call digit
            pop psw
            inr d
            ret
digit:
            mov l, a
            mvi h, 0
            dad h
            mov b, h
            mov c, l
            dad h
            dad h
            dad b
            lxi b, digits
            dad b
            push d
            .loop 10
                mov a, m
                stax d
                inr e
                inx h
            .endloop
            pop d
            ret

; Four more physical rows cross the junction each distance step.
update_lanes:
            lda phase
            ani 4
            rz
            lda shown_section
            mov b, a
            lda hill_step
            cmp b
            rz
            sta shown_section
            sui 16
            xri 64
            mov b, a
            ani 31
            cpi 16
            rnc
            add a
            add a
            adi 21
            mov l, a
            mvi h, 2
            mov a, b
            ani 96
            cpi 96
            jnz lane_count
            mvi a, 32
lane_count:
            mov b, a
            add a
            add b
            .loop 4
                mov m, a
                dcr h
                mvi m, 0
                inr h
                inr l
            .endloop
            ret

; A = new key, B = layout directory offset, C = source depth.
; Each sparse list maps over the opposite plane, leaving its target visible.
morph:
            mov d, a
            mvi a, 150
            sub l
            mov e, a
            lda map_one
            mov h, a
            lda map_two
            mov l, a
            push h
            xra a
            sta map_two
            out 0x11
            sub b
            rrc
            ani 48
            mov l, a
            mov a, d
            ani 7
            add a
            ora l
            mov l, a
            mov a, c
            rrc
            rrc
            ani 192
            ora l
            mov l, a
            mov a, c
            rrc
            rrc
            ani 3
            mov h, a
            mov a, c
            rrc
            rrc
            rrc
            rrc
            ani 3
            ori 64
            sta map_one
            out 0x10
            mov a, h
            ori 128
            mov h, a
            mov a, d
            rrc
            rrc
            rrc
            ani 31
            mov d, a
            mov c, e
            push h
            mvi e, 224
            call refresh_plane
            pop h
            lda map_one
            adi 64
            sta map_one
            out 0x10
            mov a, h
            adi 96
            mov h, a
            mvi e, 128
            call refresh_plane
            pop h
            mov a, h
            sta map_one
            out 0x10
            mov a, l
            sta map_two
            out 0x11
            ret
refresh_plane:
            mov b, m
            inr l
            mov h, m
            mov l, b
refresh_write:
            mov a, m
            ora a
            rz
            inx h
            add d
            mov b, a
            ani 224
            cmp e
            jnz refresh_skip
            ldax b
            cmp m
            jz refresh_skip
            mov a, m
            stax b
.if AUDIT
            push h
            lhld writes
            inx h
            shld writes
            pop h
.endif
refresh_skip:
            inx h
            jmp refresh_write
