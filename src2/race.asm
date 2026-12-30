; EXTA, disk 2 page 0. No bank switches while this code is running.
simulate:
            call traffic_positions
            call standings
            xra a
            sta lane_move
            sta indicator
            sta hazard
            sta upcoming + 1
            sta upcoming + 7
            sta upcoming + 13
            sta upcoming + 19
            lda first_lap
            lhld pace_one
            call rival_gap
            jc rival_one
            lhld slow_car
            call local_gap
            jnc no_first
            mov b, a
            lda displayed+1
            ora a
            jz new_slow
            lda displayed+3
            cpi 4
            jc slow_model
new_slow:
            lda slow_car + 1
            rlc
            rlc
            rlc
            ani 3
slow_model:
            mov c, a
            mov a, b
            mvi b, 0
            jmp enter_one
rival_one:
            mvi b, 0
            mvi c, 4
enter_one:
            lxi d, upcoming
            call position_car
            jmp second_slot
no_first:
            xra a
            sta consumed
second_slot:
            lda second_lap
            lhld pace_two
            call rival_gap
            jc rival_two
            lhld fast_car
            call local_gap
            jnc no_second
            mov b, a
            lda displayed+7
            ora a
            jz new_fast
            lda displayed+9
            cpi 4
            jc fast_model
new_fast:
            lda fast_car + 1
            rlc
            rlc
            rlc
            inr a
            ani 3
fast_model:
            mov c, a
            mov a, b
            mvi b, 1
            jmp enter_two
rival_two:
            mvi b, 1
            mvi c, 5
enter_two:
            lxi d, upcoming+6
            call position_car
            jmp work_zone
no_second:
            xra a
            sta second_hit
work_zone:
            lda phase
            mov b, a
            mvi a, 120
            sub b
            cpi 56
            jnc clear_work
            mov e, a
            lda hill_step
            rlc
            rlc
            rlc
            ani 1
            mov b, a
            inr a
            sta hazard
            adi 5
            mov c, a
            mov a, e
            lxi d, upcoming+12
            call position_car
            jmp test_hits
clear_work:
            xra a
            sta hit_prop
test_hits:
            call collision
            lda consumed
            ora a
            jz check_second
            xra a
            sta upcoming+1
check_second:
            lda second_hit
            ora a
            jz check_hazard
            xra a
            sta upcoming+7
check_hazard:
            lda hit_prop
            ora a
            jz effect
            xra a
            sta upcoming+13
effect:
            lda spin
            ora a
            rz
            lda impact_tick
            mov b, a
            lda ticks
            sub b
            mov c, a
            lda hit_column
            mov h, a
            lda blast
            ora a
            jz debris
            dcr a
            sta upcoming+20
            mvi a, 8
            sta upcoming+21
            lda next_ceiling
            sui 22
            cpi 94
            jc effect_y
            mvi a, 94
            jmp effect_y
debris:
            lda impact
            cpi 1
            jz tossed
            mov a, c
            rrc
            ani 7
            sta upcoming+20
            mvi a, 9
            sta upcoming+21
            mvi a, 86
            jmp effect_y
tossed:
            mov a, c
            rrc
            ani 3
            adi 8
            sta upcoming+20
            mvi a, 10
            sta upcoming+21
            mov a, c
            rrc
            rrc
            ani 7
            mov b, a
            mov a, h
            sub b
            mov h, a
            mov a, c
            add a
            adi 80
            mov b, a
            lda next_ceiling
            sui 16
            cmp b
            jc effect_y
            mov a, b
effect_y:
            mov l, a
            shld upcoming+18
            ret

; Carry means in range. Convert both world positions into paint phases
; before subtracting, so an obstacle advances on exactly the paint edge.
rival_gap:
            mov b, a
            lda lap_no
            mov c, a
            mov a, b
            cpi 4
            jnc absent
            sub c
            cpi 2
            jnc absent
            mov c, a
            xchg
            lhld shown_travel
            mov a, e
            sub l
            mov a, d
            sbb h
            cpi 15
            jnc absent
            mov a, d
            sub h
            mvi a, 0
            aci 0
            cmp c
            jnz absent
            xchg
            call local_gap
            rnc
            mov e, a
            mvi d, 0
            lxi h, inverse
            dad d
            mov a, m
            ora a
            rz
            mov a, e
            stc
            ret
absent:
            ora a
            ret
local_gap:
            dad h
            dad h
            lda phase
            mov b, a
            mov a, h
            sub b
            ani 127
            cpi 56
            ret

; Six bytes per drawable: screen word, pose, model, center and indicator.
position_car:
            sta distance_phase
            xchg
            shld actor_ptr
            mov e, a
            mvi d, 0
            lxi h, inverse
            dad d
            mov a, m
            ora a
            rz
            push b
            call place_actor
            pop b
            mov e, a
            mvi d, 0
            mov a, c
            cpi 4
            jnc choose_size
            ; The faster stream signals before moving left to pass.
            mov a, b
            ora a
            jz choose_size
            ; Don't start passing into an occupied lane. Once the driver
            ; commits, finish the manoeuvre instead of snapping back.
            lda displayed+7
            ora a
            jz lane_check
            lda displayed+9
            cpi 4
            jc lane_decided
lane_check:
            lda upcoming+1
            sta stay_right
lane_decided:
            lda stay_right
            ora a
            jnz choose_size
            lda distance_phase
            cpi 40
            jnc choose_size
            cpi 20
            jc merging
            lda ticks
            ani 8
            jz choose_size
            mvi d, 1
            sta indicator
            jmp choose_size
merging:
            ; Linear interpolation in sixteenths of one lane pitch.
            cpi 4
            jnc cross_lane
            mvi a, 4
cross_lane:
            mov b, a
            mvi a, 20
            sub b
            sta lane_move
            mov b, a
            lda half_pitch
            lxi h, 0
merge_loop:
            add l
            mov l, a
            jnc merge_next
            inr h
merge_next:
            lda half_pitch
            dcr b
            jnz merge_loop
            .loop 3
                mov a, h
                ora a
                rar
                mov h, a
                mov a, l
                rar
                mov l, a
            .endloop
            mov a, e
            sub l
            ani 254
            mov e, a
choose_size:
            lda actor_row
            mov b, a
            lda next_height
            add b
            mvi b, 0
            cpi 10
            jc size_found
            inr b
            cpi 15
            jc size_found
            inr b
            cpi 21
            jc size_found
            inr b
            cpi 26
            jc size_found
            inr b
            cpi 30
            jc size_found
            inr b
            cpi 33
            jc size_found
            inr b
size_found:
            lhld actor_ptr
            push d
            lda actor_row
            mov d, a
            mvi a, 129
            sub d
            mov m, a
            inx h
            mov a, b
            add a
            adi 4
            mov d, a
            mov a, e
            sub d
            rrc
            mov e, a
            rrc
            rrc
            ani 31
            ori 160
            mov m, a
            inx h
            mov a, e
            ani 3
            mov e, a
            mov a, b
            add a
            add a
            ora e
            mov m, a
            inx h
            mov m, c
            pop d
            inx h
            mov m, e
            inx h
            mov m, d
            ret

contacts:
            lda hit_prop
            ora a
            jnz first_contact
            lxi h, upcoming+12
            call touches
            jnc first_contact
            lda hazard
            sta hit_prop
            jmp hit
first_contact:
            lda consumed
            ora a
            jnz other_contact
            lxi h, upcoming
            call touches
            jnc other_contact
            mvi a, 3
            sta consumed
            jmp hit
other_contact:
            lda second_hit
            ora a
            rnz
            lxi h, upcoming+6
            call touches
            rnc
            mvi a, 3
            sta second_hit
            jmp hit
touches:
            mov a, m
            cpi 82
            jnc absent
            inx h
            mov b, m
            mov a, b
            ora a
            rz
            inx h
            inx h
            inx h
            lda hero_x
            sui 24
            mov c, a
            mov a, m
            sub c
            mov h, b
            cpi 49
            ret

standings:
            mvi b, 1
            lhld pace_one
            lda first_lap
            call ahead
            lhld pace_two
            lda second_lap
            call ahead
            mov a, b
            sta rank
            ret
ahead:
            mov c, a
            lda lap_no
            cmp c
            jc leading
            rnz
            xchg
            lhld travel
            mov a, l
            sub e
            mov a, h
            sbb d
            rnc
leading:
            inr b
            ret

present:
            call audio
            call sunlight
            lda race_state
            cpi 2
            jc starting
            cpi 3
            rnz
            lda result
            ora a
            rnz
            lda rank
            sta result
            lxi h, podium
            dcr a
            jz podium_ready
            lxi d, 100
            dad d
            dcr a
            jz podium_ready
            dad d
podium_ready:
            mvi c, 255
            lxi d, 0xcbc3
            call banner
            lxi h, retry
            lxi d, 0xcbb4
            jmp banner
starting:
            lda countdown
            cpi 150
            rz
            mvi b, 3
            cpi 100
            jnc count_digit
            dcr b
            cpi 50
            jnc count_digit
            dcr b
count_digit:
            lda old_count
            cmp b
            rz
            mov a, b
            sta old_count
            lxi d, 0xcfc3
            lxi h, digits
            lxi b, 10
count_index:
            dad b
            dcr a
            jnz count_index
            mvi b, 10
count_copy:
            mov a, m
            cma
            stax d
            inx h
            inr e
            dcr b
            jnz count_copy
            ret

; Channel A is the motor. B plays an original sequenced melody; C
; shares bass, countdown beeps and the noise generator for tire/impact FX.
audio:
            lda pass_tick
            ani 1
            rnz
            lda speed
            mov b, a
motor_pitch:
            cpi 24
            jc motor_ready
            sui 24
            jmp motor_pitch
motor_ready:
            add a
            add a
            add a
            cma
            mov c, a
            mvi a, 0
            out 0x15
            mov a, c
            out 0x14
            mvi a, 1
            out 0x15
            mvi a, 2
            out 0x14
            mvi a, 8
            out 0x15
            mov a, b
            ora a
            jz silent_motor
            mvi a, 9
silent_motor:
            out 0x14
            lda pass_tick
            ani 248
            rrc
            rrc
            mov e, a
            mvi d, 0
            lxi h, melody
            dad d
            mvi a, 2
            out 0x15
            mov a, m
            out 0x14
            inx h
            mvi a, 3
            out 0x15
            mov a, m
            out 0x14
            mvi a, 9
            out 0x15
            lda pass_tick
            ani 6
            cpi 6
            mvi a, 8
            jnz melody_vol
            mvi a, 5
melody_vol:
            out 0x14
            lda impact
            ora a
            jnz crash_sound
            lda offroad
            ora a
            jnz gravel
            lda speed
            cpi 76
            jc bass
            lda direction
            cpi 25
            jc bass
            mvi b, 2
            mvi c, 10
            jmp noise
gravel:
            lda speed
            ora a
            jz bass
            mvi b, 12
            mvi c, 8
            jmp noise
crash_sound:
            mvi b, 28
            mvi c, 14
noise:
            mvi a, 6
            out 0x15
            mov a, b
            out 0x14
            mvi a, 28
            jmp mixer
bass:
            lda countdown
            ora a
            jz bass_note
            cpi 150
            jz bass_note
            cpi 142
            jnc beep
            cpi 101
            jnc bass_note
            cpi 92
            jnc beep
            cpi 51
            jnc bass_note
            cpi 42
            jc bass_note
beep:
            mvi b, 0
            mvi c, 110
            jmp tone_c
bass_note:
            lda pass_tick
            rlc
            rlc
            ani 3
            mov e, a
            lxi h, bass_line
            dad d
            mov c, m
            mvi b, 3
tone_c:
            mvi a, 4
            out 0x15
            mov a, c
            out 0x14
            mvi a, 5
            out 0x15
            mov a, b
            out 0x14
            mvi c, 8
            mvi a, 56
mixer:
            mov b, a
            mvi a, 7
            out 0x15
            mov a, b
            out 0x14
            mvi a, 10
            out 0x15
            mov a, c
            out 0x14
            ret
melody:
            .word 358,284,239,179,213,239,284,239
            .word 319,268,213,179,159,179,213,268
            .word 379,319,253,190,169,190,253,319
            .word 426,358,284,239,213,239,284,213
bass_line: .byte 188,84,244,134

sunlight:
            lda race_state
            cpi 2
            rc
            lda old_count
            ora a
            jz time_of_day
            xra a
            sta old_count
            lxi h, 0xcfc3
            .loop 10
                mov m, a
                inr l
            .endloop
time_of_day:
            lda hill_step
            sui 66
            cpi 12
            mvi a, 3
            jc set_light
            lda lap_no
            dcr a
            jz set_light
            cpi 2
            jz set_light
            lda hill_step
            cpi 84
            mvi a, 1
            jc set_light
            inr a
set_light:
            mov b, a
            lda lighting
            cmp b
            rz
            push b
            cpi 3
            cz clear_tunnel
            pop b
            mov a, b
            sta lighting
            cpi 3
            cz draw_tunnel
            lda lighting
            add a
            add a
            add a
            add a
            mov e, a
            mvi d, 0
            lxi h, skies
            dad d
            lxi d, palette
            mvi b, 16
            call copy_bytes
            mvi a, 1
            sta palette_pending
            ret
skies:
            .byte 42,217,255,255,15,15,0,0,155,255,255,255,15,15,0,0
            .byte 26,95,191,191,15,15,0,0,91,191,255,255,15,15,0,0
            .byte 9,64,255,255,15,15,0,0,73,154,255,255,15,15,0,0
            .byte 73,0,255,255,15,15,0,0,82,63,255,255,15,15,0,0
.include "tunnel.asm"
