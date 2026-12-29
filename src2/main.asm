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
scroll:     .byte 0
ceiling:    .byte 130
hill_step:  .byte 0
next_scroll: .byte 0
next_ceiling: .byte 130
shown_player: .byte 255
seam_scroll: .byte 5
close_seam: .byte 0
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
traffic_y:  .byte 0
pass_tick:  .byte 0
shown_travel: .word 0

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
            ; The lower band ends exactly at the hardware scroll seam.
            lxi h, 0xa000
blank:
            mov a, l
            cpi 66
            jnc visible
            mvi m, 255
visible:
            inx h
            mov a, h
            cpi 0xe0
            jnz blank
            ; One sky bitmap in $8000. Constant $E000 selects blue/white.
            mvi a, 32
            out 0x10
            lxi d, 0xd000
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
            call 0xd480
            xra a
            out 0x10
            mvi h, 0xe0
blue_column:
            mvi l, 130
blue_pixel:
            mvi m, 255
            inr l
            mov a, l
            cpi 5
            jnz blue_pixel
            inr h
            jnz blue_column
            ei
sync:
            lda ticks
            ora a
            jz sync
            lxi h, 0
            lxi b, 0
            jmp project
road_idle:
            lda close_seam
            ora a
            cnz seal_bottom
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
            mov l, a
            ral
            sbb a
            mov h, a
            dad h
            dad h
            xchg
            ; Never skip an intermediate depth profile after a late pass.
            lhld shown_travel
            mov b, h
            mov c, l
            lhld travel
            mov a, l
            sub c
            mov a, h
            sbb b
            jz step_ready
            mov h, b
            mov l, c
            inr h
step_ready:
            shld shown_travel
            mov a, h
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
            mov a, h
            rrc
            rrc
            rrc
            ani 15
            lxi h, bends
            add l
            mov l, a
            jnc bend_ready
            inr h
bend_ready:
            mov a, m
            mov b, a
            lda bend
            mov c, a
            mov a, b
            sub c
            jz same_bend
            jm lower
            inr c
            jmp same_bend
lower:
            dcr c
same_bend:
            mov a, c
            sta bend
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
            lda ticks
            sta pass_tick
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
            lxi h, 0x8000
            pop d
            pop b
            mvi a, 32
            sta map_one
            out 0x10
            call 0xa800
            mvi a, 33
            sta map_one
            out 0x10
            call 0xa800
            mvi a, 34
            sta map_one
            out 0x10
            call 0xa800
            push b
            push d
            push h
            xra a
            sta map_one
            out 0x10
            call await_band
            pop h
            pop d
            pop b
            mvi a, 35
            sta map_one
            out 0x10
            call 0xa800
            xra a
            sta map_one
            out 0x10
            ; Long passes can span an IRQ. Service the bottom edge while
            ; both road banks are unmapped, before the last row scans.
            lda close_seam
            ora a
            cnz seal_midpass
            mvi a, 32
            sta map_two
            out 0x11
            call 0xa800
            mvi a, 33
            sta map_two
            out 0x11
            call 0xa800
            mvi a, 34
            sta map_two
            out 0x11
            call 0xa800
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
            call 0xa800
            xra a
            sta map_two
            out 0x11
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
            call load_profile
            lda direction
            sta next_player
            lda phase
            adi 68
            mov b, a
            ani 124
            rrc
            mov e, a
            ; The driver bank has one 64-byte curvature row per bend.
            ; Add 4 * offset * depth using six binary digits of depth.
            lda bend
            adi 4
            mov l, a
            mvi h, 0
            .loop 6
                dad h
            .endloop
            mov a, l
            ora e
            mov l, a
            mov a, h
            adi 129
            mov h, a
            mov c, m
            inr l
            mov d, m
            mov a, e
            rrc
            adi 64
            mov l, a
            mvi h, 0x80
            mov a, m
            sta traffic_depth
            push b
            mov b, d
            add a
            add a
            push psw
            lda offset
            mov e, a
            ral
            sbb a
            mov d, a
            pop psw
            lxi h, 0
            push b
            mvi b, 6
multiply_depth:
            dad h
            add a
            jnc skip_offset
            dad d
skip_offset:
            dcr b
            jnz multiply_depth
            pop b
            dad h
            dad h
            dad b
            pop b
            mov a, h
            ani 254
            mov c, a
            lda traffic_depth
            mov e, a
            rrc
            rrc
            ani 63
            add e
            adi 8
            mov d, a
            mov a, b
            ora a
            mov a, c
            jm right_lane
            sub d
            jmp traffic_x
right_lane:
            add d
traffic_x:
            mov c, a
            mov a, e
            mvi b, 3
            cpi 10
            jc sized
            inr b
            cpi 24
            jc sized
            inr b
            cpi 40
            jc sized
            inr b
sized:
            mov a, b
            sta next_pose
            sui 3
            add a
            add a
            mov d, a
            mov a, c
            sub d
            rrc
            rrc
            rrc
            ani 31
            ori 160
            mov h, a
            lda traffic_y
            mov l, a
            shld next_traffic
            xra a
            sta map_two
            out 0x11
await_horizon:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 110
            jnc await_horizon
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
            cpi 52
            jc commit_cars
            ; A long preceding pass can put us in the next upper border.
            ; Use that window only if we need no new port-3 latch.
            cpi 185
            jc band_busy
            lda next_scroll
            mov c, a
            lda scroll
            cmp c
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
            lhld next_traffic
            xchg
            lhld traffic
            lda next_scroll
            mov c, a
            lda scroll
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
            mov a, h
            sui 171
            cpi 8
            jnc separate
            mov a, l
            cpi 100
            ret
separate:
            ora a
            ret
repaint:
            mvi a, 1
            sta redraw_player
protected:
            lda scroll
            mov b, a
            mvi a, 72
            sub b
            sta clear_col + 1
            lda next_scroll
            sta scroll
            cma
            out 3
            lhld traffic
            mov a, h
            ora a
            jz new_car
            lda traffic_pose
            adi 4
            call sprite
new_car:
            lda next_ceiling
            sta ceiling
            lda scroll
            mov b, a
            mvi a, 72
            sub b
            mov b, a
            lda clear_col + 1
            cmp b
            jnz erase_player
            lda next_player
            mov c, a
            lda player
            cmp c
            jz draw_traffic
erase_player:
            lxi h, 0xae48
            mvi c, 2
clear_plane:
            mvi b, 5
clear_col:
            mvi l, 72
            xra a
            .loop 22
                mov m, a
                inr l
            .endloop
            inr h
            dcr b
            jnz clear_col
            mvi h, 0xce
            dcr c
            jnz clear_plane
draw_traffic:
            lhld next_traffic
            shld traffic
            lda next_pose
            sta traffic_pose
            call draw_visible
            lda redraw_player
            ora a
            jz cars_done
            lda scroll
            mov b, a
            mvi a, 72
            sub b
            mov l, a
            mvi h, 0xae
            lda next_player
            sta player
            call sprite
cars_done:
            xra a
            sta map_two
            out 0x11
            ret
draw_visible:
            cpi 5
            jnc sprite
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
            jmp sprite
medium:
            cpi 10
            jnc full_traffic
            adi 15
            jmp sprite
full_traffic:
            lda traffic_pose
sprite:
            add a
            mov c, a
            mvi b, 128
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
            ret

; The first eight pixels still use the previous scroll at the latch.
; Expose new sky during blanking, but restore black only after line zero.
seal_midpass:
            push h
            push d
            push b
            call seal_bottom
            pop b
            pop d
            pop h
            ret
seal_bottom:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 190
            jnc seal_bottom
            xra a
            sta close_seam
            lda scroll
            adi 5
            mov c, a
            lda seam_scroll
            cmp c
            rnc
            mov d, a
            mvi b, 255
            mov a, c
            jmp seam_start
scroll_seam:
            lda scroll
            adi 5
            mov c, a
            lda seam_scroll
            cmp c
            rz
            jnc expose_sky
            mvi a, 1
            sta close_seam
            ret
expose_sky:
            mov d, c
            mov c, a
            ; IRQ can interrupt executable road banks over both overlay planes.
            xra a
            out 0x10
            out 0x11
            mvi b, 0
            mov a, d
            call seam_start
            lda map_one
            out 0x10
            lda map_two
            out 0x11
            ret
seam_start:
            sta seam_scroll
            mvi a, 5
            sub d
            mov l, a
seam_row:
            dcr l
            mvi h, 0xa0
            .loop 64
                mov m, b
                inr h
            .endloop
            inr d
            mov a, d
            cmp c
            jnz seam_row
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
            lda scroll
            cma
            out 3
            push b
            push d
            call scroll_seam
            pop d
            pop b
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
bends:      .byte 0,1,2,3,4,3,2,1,0,-1,-2,-3,-4,-3,-2,-1
offset:     .byte 0
bend:       .byte 0
next_traffic: .word 0
traffic_depth: .byte 0
next_pose:  .byte 0
next_player: .byte 0
redraw_player: .byte 0
writes:     .word 0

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
            mvi b, 12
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

load_profile:
            lda phase
            ani 2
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
            lxi d, destinations
            .loop 40
                mov a, m
                stax d
                inx h
                inr e
            .endloop
            mov a, m
            sta next_scroll
            inx h
            mov a, m
            sta next_ceiling
            inx h
            mov a, m
            sta traffic_y
            mvi a, 65
            sta map_two
            out 0x11
            ret

; A = new key, B = depth with bit 7 selecting the shallower transition.
; Keep the current $A000 code bank mapped. Stack the store addresses
; from the extra window, then unmap it before touching either road plane.
morph:
            push d
            mov c, a
            mov a, l
            sui 121
            mov l, a
            mvi a, 150
            sub l
            sta morph_y + 1
            mov a, c
            rrc
            rrc
            rrc
            ani 31
            sta morph_column + 1
            mov a, c
            ani 254
            mov d, a
            mov a, m
            mov m, c
            sub d
            adi 4
            add a
            mov e, a
            mvi d, 0
            mov a, b
            ani 7
            rlc
            rlc
            rlc
            mov l, a
            mov a, c
            ani 7
            ora l
            add a
            mov l, a
            mov a, b
            ora a
            mvi h, 128
            mvi c, 64
            jp choose_disk
            mvi h, 224
            mvi c, 128
choose_disk:
            lda map_one
            ora a
            jz morph_second
            ora c
            sta map_one
            out 0x10
            jmp morph_list
morph_second:
            lda map_two
            ora c
            sta map_two
            out 0x11
morph_list:
            mov c, m
            inr l
            mov b, m
            mov h, b
            mov l, c
            dad d
            mov c, m
            inx h
            mov b, m
            mov h, b
            mov l, c
            lxi b, morph_done
            push b
morph_push:
            mov c, m
            inx h
            mov a, m
            inx h
            mov b, a
            ora a
            jm morph_last
            push b
            jmp morph_push
morph_last:
            ani 127
            mov b, a
            push b
            lda map_one
            ani 63
            sta map_one
            out 0x10
            lda map_two
            ani 63
            sta map_two
            out 0x11
morph_column:
            mvi d, 0
morph_y:
            mvi l, 0
            lxi b, 0
            ret
morph_done:
.if AUDIT
            lhld writes
            dad b
            shld writes
.endif
            pop d
            pop b
            ret
