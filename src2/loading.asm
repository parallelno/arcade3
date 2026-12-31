.include "colors.asm"
splash_name: .text "SPLASH  BIN"
splash_file: .word splash_name, 0x8000, 32768
            .byte 0
loaded:     .byte 0
progress_x: .byte 0
progress_fraction: .byte 0
fade_step:  .byte 0

loading_screen:
            lxi h, music_loading_irq
            shld 0x39
            lxi h, splash_file
            call fdd_load
            jc disk_error
            di
            lxi h, splash_fade
            mvi c, 7
splash_step:
            push b
            lxi d, palette
            lxi b, 16
            call mem_copy
            push h
            call border_palette
            pop h
            pop b
            dcr c
            jnz splash_step
            lxi h, music_loading_irq
            shld 0x39
            lxi h, music_MENU0_file
            mvi a, 32
            call music_load_page
            call music_menu
            lxi h, music_MENU1_file
            mvi a, 33
            mvi c, 0x80
            call load_progress
            lxi h, music_RACING0_file
            mvi a, 34
            mvi c, 0x80
            call load_progress
            lxi h, music_RACING1_file
            mvi a, 35
            mvi c, 0x80
            jmp load_progress
; Scale 66 completed files to 55 pixels with an integer accumulator. Write
; only after the file has loaded successfully and VRAM is visible again.
load_progress:
            call music_load
            jc disk_error
            lxi h, loaded
            inr m
            lda progress_fraction
            adi 55
            cpi 66
            jnc progress_pixel
            sta progress_fraction
            ret
progress_pixel:
            sui 66
            sta progress_fraction
            lxi h, progress_x
            mov b, m
            inr m
            inr b
            mov a, b
            rrc
            rrc
            rrc
            ani 7
            adi 152
            mov h, a
            mov a, b
            ani 7
            mov b, a
            inr b
            mvi a, 1
fill_mask:
            rrc
            dcr b
            jnz fill_mask
            mov c, a
            ; The supplied green is palette index 11 (planes 8, 2, 1).
            call progress_plane
            mov a, h
            adi 64
            mov h, a
            call progress_plane
            mov a, h
            adi 32
            mov h, a
progress_plane:
            mvi l, 13
            .loop 4
                mov a, m
                ora c
                mov m, a
                inr l
            .endloop
            ret

.include "edges.asm"
edge_name:  .text "EDGEA   BIN"
edge_file:  .word edge_name, 0xa000
edge_size:  .word 0
            .byte 0
load_edges:
            lxi h, edge_sizes
            mvi b, 0
edge_load:
            mov e, m
            inx h
            mov d, m
            inx h
            push h
            xchg
            shld edge_size
            push b
            mov a, b
            adi 65
            sta edge_name+4
            mov a, b
            call art_mapping
            xri 96
            mov c, b
            lxi h, edge_file
            call load_progress
            pop b
            pop h
            inr b
            mov a, b
            cpi 16
            jnz edge_load
            ret

retry_fade:
            call pause_music
            call fade_out
            jmp 0x40
pause_music:
            di
            ; The low-memory retry trampoline leaves these bytes intact.
            lda music_page + 1
            sta 0x80
            lhld music_cursor + 1
            shld 0x81
            xra a
            sta music_page + 1
            mvi b, 10
mute_channel:
            mov a, b
            out 0x15
            xra a
            out 0x14
            dcr b
            mov a, b
            cpi 8
            jnc mute_channel
            ret
; Vector palette writes select the border index only outside active scanout.
border_palette:
            lxi h, border_irq
            shld 0x39
            xra a
            ei
wait_border:
            ora a
            jz wait_border
            mvi a, 0x88
            out 0
            mvi a, 255
            out 3
            jmp set_palette
border_irq:
            mvi a, 1
            ret
fade_out:
            di
            mvi c, 7
fade_frame:
            lxi d, palette
            mvi b, 16
fade_color:
            ldax d
            mov l, a
            mvi h, 0
            push d
            lxi d, dim_color
            dad d
            pop d
            mov a, m
            stax d
            inx d
            dcr b
            jnz fade_color
            call border_palette
            dcr c
            jnz fade_frame
            ret

reveal_grid:
            lda fade_step
            cpi 112
            rnc
            mov e, a
            lhld renders
            mov a, h
            ora l
            rz
            mvi d, 0
            lxi h, grid_fade
            dad d
            mov a, e
            adi 16
            sta fade_step
            lxi d, palette
            mvi b, 16
            call copy_bytes
            mvi a, 1
            sta palette_pending
            ret

soundtrack:
            lda ticks
            mov b, a
            lda music_time
            mov c, a
            mov a, b
            sta music_time
            sub c
            rz
            mov b, a
catch_up:
            dcr b
            jz choose_track
            call music_tick
            jmp catch_up
music_time: .byte 0
choose_track:
            lda race_state
            cpi 2
            jnz menu_track
            lda music_page + 1
            cpi 34
            jc start_track
            jmp play_track
start_track:
            call music_racing
play_track:
            call music_tick
            lda impact
            ora a
            jnz impact_noise
            lda offroad
            ora a
            jnz tire_noise
            lda speed
            cpi 76
            jc engine
            lda direction
            cpi 25
            jc engine
tire_noise:
            mvi b, 3
            mvi c, 9
            jmp play_noise
impact_noise:
            mvi b, 28
            mvi c, 14
play_noise:
            mvi a, 6
            out 0x15
            mov a, b
            out 0x14
            mvi a, 7
            out 0x15
            mvi a, 28
            out 0x14
            mvi a, 10
            out 0x15
            mov a, c
            out 0x14
            ret
engine:
            ; Channel C carries percussion on these tracks. Gate it with
            ; the engine tone without replacing its volume or noise data.
            lda speed
            ora a
            rz
rpm:
            cpi 24
            jc motor_note
            sui 24
            jmp rpm
motor_note:
            add a
            add a
            add a
            cma
            mov c, a
            mvi a, 4
            out 0x15
            mov a, c
            out 0x14
            mvi a, 5
            out 0x15
            mvi a, 2
            out 0x14
            mvi a, 7
            out 0x15
            mvi a, 24
            out 0x14
            ret
menu_track:
            lda music_page + 1
            ora a
            jnz check_menu
            lda fade_step
            cpi 112
            rc
            lda 0x80
            sta music_page + 1
            lhld 0x81
            shld music_cursor + 1
            jmp music_tick
check_menu:
            cpi 34
            cnc music_menu
            jmp music_tick
