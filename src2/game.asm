; The divider switches when (PAINT[z] - phase) crosses from 0 to -1.
update_lanes:
            lda phase
            sui merge_phase
            cpi 63
            rnc
            mov c, a
            lda shown_travel + 1
            ani 192
            mov b, a
            ora c
            mov e, a
            mvi d, 0
            lxi h, lane_fronts
            dad d
            mov a, m
            mov c, a
            lda front
            cmp c
            jz stationary_front
            jc advance_front
            xra a
            sta front
            cmp c
            rz
            jmp advance_front
stationary_front:
            cpi 17
            rc
            cpi 64
            rnc
advance_front:
            cpi 16
            jc front_start
            cpi 19
            jnc slide_taper
            mvi a, 19
slide_taper:
            sui 3
front_start:
            mov e, a
            mov a, c
            sta front
            sub e
            mov c, a
            lxi h, lane_offsets
            dad d
            mov a, b
            ani 64
            jz even_layout
            mvi a, 64
            jmp new_layout
even_layout:
            mov a, b
            xri 128
new_layout:
            rrc
            mov b, a
            add a
            add b
            mov b, a
            lda front
            cpi 16
            mov a, b
            jc change_row
            jmp taper_bank
change_row:
            mov m, a
            dcr h
            mvi m, 0
            inr h
            inr l
            dcr c
            jnz change_row
            ret

; IRQ owns the world clock. The foreground snapshots elapsed time per pass.
drive_clock:
            lda race_state
            cpi 2
            jz racing
            jnc race_done
            ora a
            jnz count_tick
            mov a, b
            ani 32
            jz stopped
            mvi a, 1
            sta race_state
count_tick:
            lxi h, countdown
            dcr m
            jnz stopped
            mvi a, 2
            sta race_state
            jmp stopped
race_done:
            lda impact
            ora a
            jnz stopped
            mvi a, 127
            out 3
            in 2
            cma
            mov b, a
            mvi a, 255
            out 3
            mov a, b
            ani 128
            jz stopped
            sta restart
stopped:
            stc
            ret
light_delay: .word 1004
light_step: .byte 0
racing:
            ; 1004 ticks exceed 20 s at 50.08 Hz. Interpolate in 16 steps.
            lhld light_delay
            dcx h
            mov a, h
            ora l
            jnz light_wait
            lda light_step
            inr a
            ani 63
            sta light_step
            ani 15
            lxi h, 1004
            jz light_wait
            lxi h, 16
light_wait:
            shld light_delay
            lhld race_ticks
            inx h
            shld race_ticks
            lxi h, subsecond
            inr m
            mov a, m
            cpi 50
            jc rivals
            mvi m, 0
            lxi h, seconds
            mov a, m
            cpi 99
            jnc rivals
            inr m
rivals:
            lda first_lap
            cpi 4
            jnc second_rival
            lhld pace_one
            mvi a, 84
            call advance_car
            jnc first_ready
            push h
            lxi h, first_lap
            inr m
            pop h
second_rival:
            lda first_lap
            cpi 4
            jc first_ready
            lxi h, 65535
first_ready:
            shld pace_one
            lda second_lap
            cpi 4
            jnc local_cars
            lhld pace_two
            mvi a, 96
            call advance_car
            jnc second_ready
            push h
            lxi h, second_lap
            inr m
            pop h
            lda second_lap
            cpi 4
            jc second_ready
            lxi h, 65535
second_ready:
            shld pace_two
local_cars:
            lhld slow_car
            mvi a, 44
            call advance_car
            shld slow_car
            lhld fast_car
            mvi a, 62
            call advance_car
            shld fast_car
            ora a
            ret
advance_car:
            add l
            mov l, a
            rnc
            inr h
            rz
            ora a
            ret

new_lap:
            push h
            lda seconds
            lxi h, best
            cmp m
            jnc lap_recorded
            mov m, a
lap_recorded:
            lda lap_no
            cpi 3
            jz finish_race
            inr a
            sta lap_no
            xra a
            sta seconds
            sta subsecond
            pop h
            ret
finish_race:
            mvi a, 3
            sta race_state
            xra a
            sta speed
            sta direction
            pop h
            lxi h, 65535
            ret

; Integrate outward force rather than teleporting the camera on a bend.
drift:      .byte 0
centrifugal:
            lda speed
            cpi 64
            rc
            lda bend
            mov b, a
            ora a
            jp positive_force
            cma
            inr a
            jmp force
positive_force:
            mov a, b
force:
            mov c, a
            lda speed
            cpi 88
            mov a, c
            jc add_force
            add a
add_force:
            lxi h, drift
            add m
            mov m, a
            rnc
            mov a, b
            ora a
            lda steer
            jm outward_left
            cpi 216
            rz
            dcr a
            jmp steer_step
outward_left:
            cpi 40
            rz
            inr a
            jmp steer_step

speed_limit:
            lda offroad
            ora a
            mov a, c
            jz asphalt
            cpi 48
            jc asphalt
            jz at_limit
            dcr c
            cpi 49
            jz at_limit
            dcr c
at_limit:
            ora a
            ret
asphalt:
            cpi 112
            ret

; Signed velocity, eight substeps per steering notch. Reversing input
; must first cancel momentum; corners reduce maximum lateral speed.
steering:
            lda spin
            ora a
            jnz release_turn
            mov a, b
            ani 80
            cpi 16
            jz accelerate_left
            cpi 64
            jnz release_turn
            mvi a, 2
            call turning
            lda velocity
            cpi 248
            jz integrate
            dcr a
            jmp integrate
accelerate_left:
            mvi a, 1
            call turning
            lda velocity
            cpi 8
            jz integrate
            inr a
            jmp integrate
release_turn:
            xra a
            sta direction
            sta turn_side
            lda velocity
            ora a
            rz
            jm damp_right
            dcr a
            jmp integrate
damp_right:
            inr a
integrate:
            sta velocity
            mov b, a
            lda speed
            cpi 32
            jc slow_turn
            lda bend
            adi 4
            cpi 9
            jc full_turn
            lda ticks
            ani 3
            rz
            jmp full_turn
slow_turn:
            lda ticks
            ani 1
            rz
full_turn:
            lda fraction
            add b
            mov c, a
            ani 7
            sta fraction
            mov a, c
            ora a
            jm right_step
            cpi 8
            rc
            lda steer
            cpi 40
            rz
            inr a
            jmp steer_step
right_step:
            lda steer
            cpi 216
            rz
            dcr a
steer_step:
            sta steer
            ret

; A vertical town transfer may push the pass through the next IRQ. Use
; its upper border for the cars before drawing the expensive near rows.
early_pass: .byte 0
late_town:  .byte 0
town_slot:
            xra a
            sta slot_depth
            inr a
            sta early_pass
            push h
            push b
            push d
            jmp scheduled
slot24:
            lda early_pass
            ora a
            rnz
            mvi a, 24
            jmp try_slot
slot40:
            lda early_pass
            ora a
            rnz
            mvi a, 40
            jmp try_slot
slot48:
            lda early_pass
            ora a
            rnz
            mvi a, 48
try_slot:
            sta slot_depth
            mvi a, 0x80
            out 8
            in 9
            ral
            in 9
            ral
            cpi 62
            jc slot_ready
            cpi 211
            rc
slot_ready:
            xra a
            sta map_one
            out 0x10
            sta map_two
            out 0x11
            inr a
            sta early_pass
            push h
            push b
            push d
            lda slot_depth
            cpi 24
            jz from24
            cpi 40
            jz from40
            call predict48
            jmp scheduled
from40:
            call predict40
            jmp scheduled
from24:
            call predict24
scheduled:
            call draw_cars
            pop d
            pop b
            pop h
            ret
slot_depth: .byte 0

; Project directly from the freshly drawn tire-contact row. The low bit
; of previous[] is paint; the upper seven are the actual road center.
traffic_positions:
            lda offset
            adi 40
            mov e, a
            mvi d, 0
            lxi h, player_positions
            dad d
            mov a, m
            adi 20
            sta hero_x
            mov c, a
            lda early_pass
            ora a
            lda previous + 55
            jz verge_center
            lda predicted + 55
verge_center:
            ani 254
            sub c
            mov b, a
            mov a, b
            ora a
            jm check_right_edge
check_left_edge:
            lda lane_offsets + 55
            ani 224
            cpi 192
            jz on_road
            mov a, b
            jmp verge
check_right_edge:
            lda lane_offsets + 55
            ani 224
            jnz on_road
            sub b
verge:
            cpi 60
            jc on_road
            lda offroad
            ora a
            rnz
            lda shake_ticks
            cpi 4
            jnc grass_entry
            mvi a, 4
            sta shake_ticks
grass_entry:
            mvi a, 1
            jmp ground_ready
on_road:
            xra a
ground_ready:
            sta offroad
            ret
place_actor:
            sta actor_row
            mov e, a
            mvi d, 0
            lda early_pass
            ora a
            jz drawn_row
            lda slot_depth
            ora a
            jz stable_depths
            mov l, a
            mov a, e
            cmp l
            jc drawn_row
            cpi 40
            jnc predicted_row
            lxi h, destinations + 24
            adi 21
            mov d, a
predict_find:
            mov a, m
            ani 63
            cmp d
            jz predict_found
            inr l
            mov a, l
            cpi 142
            jc predict_find
            mvi d, 0
            jmp drawn_row
stable_depths:
            mov a, e
            cpi 40
            jnc predicted_row
            lxi h, depth_cache
            dad d
            mov e, m
            jmp predicted_row
predict_found:
            mov a, l
            sui 102
            mov e, a
            mvi d, 0
predicted_row:
            lxi h, predicted
            dad d
            mov a, m
            ani 254
            push psw
            jmp known_depth
drawn_row:
            lxi h, previous
            dad d
            mov a, m
            ani 254
            push psw
            mov a, e
            cpi 40
            jnc known_depth
            lxi h, depth_cache
            dad d
            mov e, m
known_depth:
            lxi h, lane_half
            dad d
            mov a, m
            sta half_pitch
            mov a, b
            ora a
            mov b, m
            jnz positive_lane
            sub b
            mov b, a
positive_lane:
            pop psw
            add b
            ret
half_pitch: .byte 0
actor_row:  .byte 0

collision:
            xra a
            sta blast
            sta smoke
            sta spin
            lda speed
            ora a
            jz check_contact
            cpi 48
            jnc test_surface
            mov b, a
            lda direction
            ora a
            jnz dusty
            mov a, b
            cpi 24
            jc dusty
test_surface:
            lda offroad
            ora a
            jz check_contact
dusty:
            call kick_dust
check_contact:
            lda impact
            ora a
            jnz animate
            lda race_state
            cpi 2
            rnz
            jmp contacts
hit:
            sta impact
            mvi a, 8
            sta shake_ticks
            mov a, h
            sta hit_column
            lda ticks
            sta impact_tick
            lda damage
            inr a
            sta damage
            cpi 5
            jnz penalty
            mvi a, 4
            sta race_state
            xra a
            jmp slow_hit
penalty:
            lda impact
            cpi 1
            lda speed
            jnz hard_hit
            sui 10
            jnc slow_hit
            xra a
            jmp slow_hit
hard_hit:
            rrc
            rrc
            ani 63
slow_hit:
            sta speed
animate:
            lda impact_tick
            mov b, a
            lda ticks
            sub b
            cpi 24
            jc spinning
            xra a
            sta impact
            ret
spinning:
            mov c, a
            call kick_dust
            mov a, c
            rrc
            rrc
            ani 7
            cpi 5
            rnc
            inr a
            sta spin
            lda impact
            cpi 3
            rnz
            mov a, c
            cpi 16
            rnc
            rrc
            ani 7
            inr a
            sta blast
            ret
kick_dust:
            lda pass_tick
            ani 3
            inr a
            sta smoke
            ret

draw_spin:
            lda next_player
            sta player
            lda hero_x
            sui 16
            mov b, a
            lda pass_tick
            ani 2
            mov a, b
            jz shake_ready
            adi 8
            cpi 224
            jc shake_ready
            sui 16
shake_ready:
            rrc
            rrc
            rrc
            ani 31
            ori 160
            sta player_column
            mov d, a
            lda spin
            lxi h, spin_frames
            call image_ptr
            mvi b, 5
            call spin_plane
            mov a, d
            adi 27
            mov d, a
            mvi b, 5
            call spin_plane
            jmp cars_done
spin_plane:
            mvi e, 72
            .loop 22
                mov a, m
                stax d
                inr e
                inx h
            .endloop
            inr d
            dcr b
            jnz spin_plane
            ret
image_ptr:
            dcr a
            add a
            mov c, a
            mvi b, 0
            dad b
            mov a, m
            inx h
            mov h, m
            mov l, a
            mvi a, 64
            sta map_two
            out 0x11
            ret
dust_trail:
            lda hazard
            sta shown_hazard
            lda spin
            sta shown_spin
            lda shown_smoke
            ora a
            jz new_dust
            lda old_dust_x
            sui 32
            mov h, a
            mvi l, 66
            mvi a, 6
            mvi b, 5
            call clear_rect
new_dust:
            lda smoke
            sta shown_smoke
            ora a
            jz damage_panel
            lxi h, dust_frames
            call image_ptr
            lda player_column
            adi 32
            sta old_dust_x
            mov d, a
            mvi b, 5
dust_column:
            mvi e, 66
            .loop 6
                mov a, m
                stax d
                inr e
                inx h
            .endloop
            inr d
            dcr b
            jnz dust_column
            xra a
            sta map_two
            out 0x11
            lda spin
            ora a
            jz damage_panel
            lda old_dust_x
            sui 32
            mov h, a
            mvi b, 2
skid:
            mvi l, 66
            .loop 6
                mov a, h
                adi 32
                mov h, a
                mov a, m
                ori 28
                mov m, a
                mov a, h
                sui 32
                mov h, a
                mvi m, 28
                inr l
            .endloop
            mov a, h
            adi 4
            mov h, a
            dcr b
            jnz skid
damage_panel:
            lda shown_damage
            mov b, a
            lda damage
            cmp b
            rz
            sta shown_damage
            mov c, a
            lxi h, damage_pixels
            add a
            mov e, a
            mvi d, 0
            dad d
            mov b, m
            inx h
            mov a, m
            lxi h, 0xa731
            .loop 5
                mov m, b
                inr h
                mov m, a
                dcr h
                inr l
            .endloop
            mov a, c
            cpi 5
            jz message
            ora a
            rnz
message:
            mov a, c
            ora a
            mvi c, 0
            jz show_banner
            mvi c, 255
show_banner:
            lxi h, game_over
            lxi d, 0xcbc3
            call banner
            lxi h, retry
            lxi d, 0xcbb4
banner:
            mvi b, 10
banner_col:
            push d
            .loop 10
                mov a, m
                cma
                ana c
                stax d
                inx h
                inr e
            .endloop
            pop d
            inr d
            dcr b
            jnz banner_col
            ret
damage_pixels: .byte 36,147,228,147,252,147,255,147,255,243,255,255
