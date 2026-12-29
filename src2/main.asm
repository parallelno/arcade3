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
            ; Leave $a000..$dfff for executable transition banks.
            lxi h, 0xc000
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
            shld curvature + 1
            dad h
            dad h
            dad h
            dad h
            dad h
            dad d
project:
            xra a
            sta writes
            sta writes + 1
            shld slope
            lxi h, 0x8000
            shld center
            xra a
row:
            sta depth
            mov e, a
            mvi d, 0
            ani 7
            cz select_bank
            lxi h, paint
            dad d
            lda phase
            sub m
            ; Use paint - phase, including the borrow into bit 3.
            cma
            inr a
            ani 8
            ; Cache the quantized center and paint bit, never the pixels.
            rrc
            rrc
            rrc
            mov c, a
            lda center + 1
            ani 254
            ora c
            lxi h, previous
            dad d
            cmp m                   ; previous projection key, not VRAM
            jz next_row
            mov b, a
            mov c, m
            mov m, a
            ; Each page contains eight poses x 16 old displacement/paint keys.
            ani 254
            mov l, a
            mov a, c
            sub l
            adi 6
            add a
            mov c, a
            mov a, b
            rrc
            rrc
            rrc
            ani 224
            ora c
            mov b, a
            lxi h, beam
            dad d
            mov c, m
            call safe
            mov a, e
            ani 7
            ori 160
            mov h, a
            mov l, b
            mov c, m
            inx h
            mov b, m
            mov a, e
            cma
            adi 130
            mov l, a
            lda center + 1
            rrc
            rrc
            rrc
            ani 31
            mov d, a
            call dispatch
            lhld writes
            dad b
            shld writes
next_row:
            lhld slope
            xchg
            lhld center
            dad d
            shld center
            xchg
curvature:
            lxi d, 0
            mov a, l
            sub e
            mov l, a
            mov a, h
            sbb d
            mov h, a
            shld slope
            lda depth
            inr a
            cpi 64
            jnz row
            xra a
            out 0x11
            lhld offset
            shld shown_x
            lda phase
            sta shown_phase
            lhld writes
            shld shown_writes
            lhld renders
            inx h
            shld renders
            jmp road_idle

dispatch:
            push b
            lxi b, 0
            ret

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

; PIT 2 counts down in 128-tick units. Exclude 20 units before the
; target line (including dispatch and IRQ time) and 12 after it.
safe:
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            sub c
            adi 12
            cpi 33
            rnc
            lhld waits
            inx h
            shld waits
            jmp safe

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
            jz done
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
            jz done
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
            jnz done
            lda steer
            cpi 216
            jz done
            dcr a
            jmp store
left:
            lda steer
            cpi 40
            jz done
            inr a
store:
            sta steer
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

palette:    .byte 42,14,0,0,42,14,0,0,155,255,0,0,155,255,0,0
bends:      .byte 0,1,2,3,4,3,2,1,0,-1,-2,-3,-4,-3,-2,-1
offset:     .byte 0
bend:       .byte 0
phase:      .byte 0
depth:      .byte 0
slope:      .word 0
center:     .word 0
writes:     .word 0
previous:
            .loop 64
                .byte 128
            .endloop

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
.include "build/scanlines.asm"
