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
            rz
            jc advance_front
            xra a
            sta front
            cmp c
            rz
advance_front:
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
            lda damage
            cpi 3
            jc world_tick
            lda impact
            ora a
            jnz stopped
            mov a, b
            ani 128
            jz stopped
            xra a
            sta damage
            sta velocity
            sta direction
            sta turn_side
            jmp world_tick
stopped:
            stc
            ret
world_tick:
            lhld odometer
            mov a, l
            adi 46
            mov l, a
            jnc world_ready
            inr h
world_ready:
            shld odometer
            ora a
            ret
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
fleet_pages: .byte 224,238,144,242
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
            cpi 192
            jz on_road
            mov a, b
            jmp verge
check_right_edge:
            lda lane_offsets + 55
            ora a
            jnz on_road
            sub b
verge:
            cpi 60
            jc on_road
            mvi a, 1
            jmp ground_ready
on_road:
            xra a
ground_ready:
            sta offroad
            lhld odometer
            xchg
            lhld shown_travel
            mov a, l
            sub e
            mov a, h
            sbb d
            adi 4
            sta pass_index
            mov c, a
            call vehicle
            sta near_kind
            mov a, c
            ani 31
            call project_actor
            shld next_traffic
            sta next_pose
            lda phase
            sui 32
            cpi 32
            jnc distant
            mov c, a
            lda hill_step
            ani 32
            rrc
            rrc
            rrc
            rrc
            rrc
            mov b, a
            inr a
            sta hazard
            dcr a
            mvi a, 128
            jz hazard_page
            mvi a, 134
hazard_page:
            sta far_kind
            mov a, c
            call project_actor
            jmp save_far
distant:
            xra a
            sta hazard
            sta hit_prop
            lda pass_index
            adi 32
            mov c, a
            call vehicle
            sta far_kind
            mov a, c
            ani 28
            rrc
            rrc
            adi 5
            mov c, a
            lda next_height
            mov d, a
            mov a, c
            sub d
            mvi c, 3
            call place_actor
save_far:
            shld next_far
            sta next_far_pose
            ret
vehicle:
            rlc
            rlc
            rlc
            ani 3
            mov e, a
            ani 1
            mov b, a
            mvi d, 0
            lxi h, fleet_pages
            dad d
            mov a, m
            ret
project_actor:
            mov e, a
            xra a
            lxi h, next_height
            sub m
            mov l, a
            mvi h, 0
            .loop 5
                dad h
            .endloop
            mvi d, 0
            dad d
            lxi d, approach
            dad d
            mov a, m
            mov e, a
            lda next_height
            add e
            mvi c, 4
            cpi 18
            jc size_ready
            inr c
            cpi 30
            jc size_ready
            inr c
size_ready:
            mov a, e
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
            mov a, b
            ora a
            mov b, m
            jnz positive_lane
            sub b
            mov b, a
positive_lane:
            pop psw
            add b
            mov b, a
            mov a, c
            sui 2
            add a
            add a
            mov d, a
            mov a, b
            sub d
            rrc
            push b
            call traffic_column
            pop b
            ora c
            mov b, a
            lda actor_row
            mov c, a
            mvi a, 129
            sub c
            mov l, a
            mov a, b
            ret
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
            lda damage
            cpi 3
            jnc remove_hit
            lda hazard
            ora a
            jz check_car
            lda hit_prop
            ora a
            jnz check_car
            lhld next_far
            lda next_far_pose
            call touches
            jnc check_car
            lda hazard
            sta hit_prop
            jmp hit
check_car:
            lda pass_index
            ani 224
            mov c, a
            lda consumed
            cmp c
            jz remove_hit
            lhld next_traffic
            lda next_pose
            call touches
            jnc remove_hit
            lda pass_index
            ani 224
            sta consumed
            mvi a, 3
hit:
            sta impact
            mov a, h
            sta hit_column
            lda ticks
            sta impact_tick
            lda damage
            inr a
            sta damage
            cpi 3
            mvi a, 0
            jz slow_hit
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
            jmp remove_hit
spinning:
            mov c, a
            call kick_dust
            mov a, c
            rrc
            rrc
            ani 7
            cpi 5
            jnc remove_hit
            inr a
            sta spin
            lda impact
            cpi 3
            jnz remove_hit
            mov a, c
            cpi 16
            jnc remove_hit
            rrc
            rrc
            ani 3
            inr a
            sta blast
            dcr a
            rrc
            rrc
            rrc
            ori 134
            sta next_pose
            mvi a, 151
            sta near_kind
            lda hit_column
            mov h, a
            lda next_ceiling
            sui 22
            cpi 94
            jc plume
            mvi a, 94
plume:
            mov l, a
            shld next_traffic
            jmp remove_prop
remove_hit:
            lda pass_index
            ani 224
            mov b, a
            lda consumed
            cmp b
            jnz reset_car
            xra a
            sta next_traffic + 1
            jmp remove_prop
reset_car:
            mvi a, 255
            sta consumed
remove_prop:
            lda impact
            cpi 1
            jz fly_cone
            lda hit_prop
            ora a
            rz
            xra a
            sta next_far + 1
            ret
fly_cone:
            lda impact_tick
            mov b, a
            lda ticks
            sub b
            cpi 20
            jc flying
            xra a
            sta next_far + 1
            ret
flying:
            mov b, a
            rrc
            rrc
            ani 7
            mov c, a
            lda hit_column
            sub c
            mov h, a
            lda next_ceiling
            sui 16
            mov l, a
            mov a, b
            add a
            adi 80
            cmp l
            jnc airborne
            mov l, a
airborne:
            shld next_far
            mvi a, 5
            sta next_far_pose
            mvi a, 128
            sta far_kind
            ret
touches:
            mov b, a
            mov a, l
            cpi 82
            jnc miss
            mov a, b
            ani 31
            cpi 6
            mvi c, 12
            jc contact_width
            mvi c, 16
contact_width:
            mov a, b
            ani 96
            .loop 4
                rrc
            .endloop
            mov b, a
            mov a, h
            add a
            add a
            add a
            add b
            add c
            adi 24
            mov b, a
            lda hero_x
            mov c, a
            mov a, b
            sub c
            cpi 49
            ret
miss:
            ora a
            ret
kick_dust:
            lda pass_tick
            ani 3
            inr a
            sta smoke
            ret

effects_changed:
            lda traffic
            adi 22
            mov b, a
            lda next_far
            cmp b
            jnc check_spin
            lda traffic_pose
            mov b, a
            lda next_pose
            cmp b
            jnz force_actors
            lhld next_traffic
            xchg
            lhld traffic
            mov a, h
            cmp d
            jnz force_actors
            mov a, l
            cmp e
            jnz force_actors
check_spin:
            lda spin
            mov b, a
            lda shown_spin
            ora b
            jnz force_actors
            lda hazard
            mov b, a
            lda shown_hazard
            ora b
            jnz force_actors
            lda impact
            ora a
            jnz force_actors
            lda shown_blast
            ora a
            jnz force_actors
            lda last_kind
            mov b, a
            lda near_kind
            cmp b
            rz
force_actors:
            mvi a, 1
            sta redraw_far
            stc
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
            lda near_kind
            sta last_kind
            lda pass_index
            sta shown_index
            lda hazard
            sta shown_hazard
            lda spin
            sta shown_spin
            lda shown_smoke
            ora a
            jz new_dust
            lda old_dust_x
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
            cpi 3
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
damage_pixels: .byte 12,48,252,48,255,240,255,255
