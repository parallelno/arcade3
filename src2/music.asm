; Frame-major adaptation of v6gel's v6_gc_ay_update. The two supplied
; tracks use registers 10..0 only (no envelopes, R13 always $ff).
; Call with interrupts disabled and disks unmapped, or during a main-loop
; interval where the IRQ does not change banks or call the player.
.include "music_data.asm"

music_load_page:
            mvi c, 0x80
            call music_load
            jc disk_error
            ret

; Boot wrapper. HL = fdd_load descriptor,
; C = RAM-disk port, A = mapping. Returns unmapped, carry on failure.
music_load:
            push psw
            mov a, c
            sta music_unmap + 1
            sta music_map + 1
            pop psw
            sta music_remap + 1
            call music_remap
            call fdd_load
            push psw
            xra a
            sta music_remap + 1
            call music_unmap
            pop psw
            ret

; During splash and MENU0 reads the player remains disabled (page zero).
; On physical FDCs with strict DRQ deadlines keep interrupts masked and
; call music_loading_tick after mem_copy instead (slower playback).
music_loading_irq:
            call music_loading_tick
            ei
            ret
music_loading_tick:
            push psw
            push h
            xra a
            call music_unmap
            call music_tick
            call music_remap
            pop h
            pop psw
            ret
music_remap:
            mvi a, 0
music_map:  out 0x80
            ret
music_unmap:
            out 0x80
            ret

music_menu:
            mvi a, 32
            jmp music_start
music_racing:
            mvi a, 34
music_start:
            sta music_page + 1
            lxi h, 0xa000
            shld music_cursor + 1
            ret

; One 50 Hz tick. Clobbers A, flags and HL. Switch pages at the sentinel,
; so the last frame loops straight into the first without a silent tick.
music_tick:
music_page: mvi a, 0
            ora a
            rz
            out 0x80
music_cursor:
            lxi h, 0xa000
            mov a, m
            cpi 255
            jnz music_play
            lda music_page + 1
            xri 1
            sta music_page + 1
            out 0x80
            lxi h, 0xa000
music_play:
.macro MUSIC_REG(reg)
            mvi a, reg
            out 0x15
            mov a, m
            out 0x14
            inx h
.endmacro
            MUSIC_REG(10)
            MUSIC_REG(9)
            MUSIC_REG(8)
            MUSIC_REG(7)
            MUSIC_REG(6)
            MUSIC_REG(5)
            MUSIC_REG(4)
            MUSIC_REG(3)
            MUSIC_REG(2)
            MUSIC_REG(1)
            MUSIC_REG(0)
            shld music_cursor + 1
            xra a
            out 0x80
            ret
