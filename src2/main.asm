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
            ; Both overlay bits set select black outside the track.
            lxi h, 0xa000
blank:
            mov a, l
            sui 66
            cpi 64
            jc visible
            mvi m, 255
visible:
            inx h
            mov a, h
            cpi 0xe0
            jnz blank
            call initial_road
            ei
sync:
            lda ticks
            ora a
            jz sync
            lxi h, 0
            lxi b, 0
            jmp project
road_idle:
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
            ; Limit the lateral change to four pixels between completed draws.
            lda steer
            mov b, a
            lda offset
            mov c, a
            mov a, b
            sub c
            jp positive
            cpi 252
            jnc apply
            mvi a, 252
            jmp apply
positive:
            cpi 5
            jc apply
            mvi a, 4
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
            lhld travel
            mov a, h
            ani 127
            sta hill_step
            dad h
            dad h
            mov a, h
            sta phase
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
.if AUDIT
            xra a
            sta writes
            sta writes + 1
.endif
            xchg
            ; Use the post-beam window for both overlays. The road
            ; banks can then run continuously while the beam crosses them.
            push b
            push d
            call draw_cars
            lxi h, 0x8000
            pop d
            pop b
            mvi a, 32
            out 0x10
            call 0xa800
            mvi a, 33
            out 0x10
            call 0xa800
            mvi a, 34
            out 0x10
            call 0xa800
            mvi a, 35
            out 0x10
            call 0xa800
            xra a
            out 0x10
            mvi a, 32
            out 0x11
            call 0xa800
            mvi a, 33
            out 0x11
            call 0xa800
            mvi a, 34
            out 0x11
            call 0xa800
            mvi a, 35
            out 0x11
            call 0xa800
            xra a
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
            mvi a, 64
            out 0x10
            lda hill_step
            add a
            mov e, a
            mvi d, 0
            lxi h, hill
            dad d
            mov a, m
            sta next_scroll
            inx h
            mov a, m
            sta next_ceiling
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
            mvi a, 124
            sub e
            mov l, a
            shld next_traffic
await_band:
            ; Projection is ready. Start VRAM writes behind the lowest
            ; car row, even on frames with no changes to the overlay.
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 48
            jc commit_cars
            lhld waits
            inx h
            shld waits
            jmp await_band
commit_cars:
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
            call crest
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
            out 0x10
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

; Black out only newly occluded rows. The baked road continues behind
; this overlay, so revealing a row needs no new transition or bitmap.
crest:
            lda next_ceiling
            mov c, a
            lda ceiling
            cmp c
            rz
            mov l, a
            mvi b, 255
            jnc hide_rows
            mov l, c
            mov c, a
            mvi b, 0
hide_rows:
            dcr l
            mvi h, 0xa0
            .loop 64
                mov m, b
                inr h
            .endloop
            mov a, l
            cmp c
            jnz hide_rows
            lda next_ceiling
            sta ceiling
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
            sta direction
            lda steer
            cpi 216
            jz done
            dcr a
            jmp store
left:
            mvi a, 1
            sta direction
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

palette:    .byte 42,14,255,255,15,15,0,0,155,255,255,255,15,15,0,0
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
            mvi a, 64
            out 0x10
            lxi h, drivers_load
            call fdd_load
            jc disk_error
            xra a
            out 0x10
            ret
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
