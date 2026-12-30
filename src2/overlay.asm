inverse_step: .byte 255
palette_pending: .byte 0
distance_phase: .byte 0
actor_ptr: .word 0
old_count: .byte 0
stay_right: .byte 0
inverse:
            .loop 64
                .byte 0
            .endloop
inverse_depths:
            lda phase
            ani 4
            lda hill_step
            jnz late_profile
            dcr a
            ani 127
late_profile:
            lxi h, inverse_step
            cmp m
            rz
            mov m, a
            mov l, a
            mvi h, 0
            .loop 6
                dad h
            .endloop
            mov a, h
            ori 128
            mov h, a
            mvi a, 65
            out 0x81
            lxi d, inverse
            mvi b, 56
            call copy_bytes
            xra a
            out 0x81
            ret
copy_bytes:
            mov a, m
            stax d
            inx h
            inx d
            dcr b
            jnz copy_bytes
            ret

upcoming:
            .loop 24
                .byte 0
            .endloop
displayed:
            .loop 24
                .byte 0
            .endloop
second_hit: .byte 0
actor_heights: .byte 6,8,10,12,16,18,22
actor_widths: .byte 2,3,3,4,4,5,5
head_column: .byte 0
light_mode: .byte 0
refresh_hero: .byte 0

composite:
            xra a
            sta refresh_hero
            lda next_player
            sta draw_pose
            mov b, a
            lda player
            cmp b
            jnz hero_changed
            lda shown_x
            mov b, a
            lda offset
            cmp b
            jnz hero_changed
            lda shown_spin
            mov b, a
            lda spin
            ora b
            jnz hero_changed
            lda damage
            mov b, a
            lda shown_damage
            cmp b
            jnz hero_changed
            lda lighting
            mov b, a
            lda light_mode
            cmp b
            jnz hero_changed
            lxi h, upcoming
            lxi d, displayed
            mvi b, 24
compare_actor:
            ldax d
            cmp m
            jnz check_overlap
            inx h
            inx d
            dcr b
            jnz compare_actor
            ret
check_overlap:
            lda light_mode
            cpi 2
            mvi b, 94
            jc test_boxes
            mvi b, 104
test_boxes:
            lxi h, displayed
            call near_hero
            jc refresh_both
            lxi h, upcoming
            call near_hero
            jnc objects_changed
refresh_both:
            mvi a, 1
            sta refresh_hero
            jmp objects_changed
near_hero:
            mvi c, 4
            lxi d, 5
test_box:
            mov a, m
            inx h
            cmp b
            jnc next_box
            mov a, m
            ora a
            jnz intersects
next_box:
            dad d
            dcr c
            jnz test_box
            ora a
            ret
intersects:
            stc
            ret
hero_changed:
            mvi a, 1
            sta refresh_hero
            call try_slide
            jc objects_changed
            lda player_column
            cpi 187
            jc hero_clear
            dcr a
hero_clear:
            mov h, a
            mvi l, 72
            mvi b, 6
            mvi a, 22
            call clear_rect
objects_changed:
            lda refresh_hero
            ora a
            jz erase_objects
            lda head_column
            ora a
            cnz clear_beam
erase_objects:
            lxi h, displayed
            call erase_actor
            lxi h, displayed+6
            call erase_actor
            lxi h, displayed+12
            call erase_actor
            lxi h, displayed+18
            call erase_actor
            lxi h, upcoming
            lxi d, displayed
            mvi b, 24
            call copy_bytes
            lda refresh_hero
            ora a
            jz paint_objects
            lda lighting
            sta light_mode
            cpi 2
            cnc headlights
paint_objects:
            lda displayed
            mov b, a
            lda displayed+6
            cmp b
            jc first_behind
            lxi h, displayed+6
            call paint_actor
            lxi h, displayed
            call paint_actor
            jmp paint_work
first_behind:
            lxi h, displayed
            call paint_actor
            lxi h, displayed+6
            call paint_actor
paint_work:
            lxi h, displayed+12
            call paint_actor
            lxi h, displayed+18
            call paint_actor
            lda refresh_hero
            ora a
            rz
paint_hero:
            lda spin
            ora a
            jnz draw_spin
            mvi a, 65
            sta map_two
            out 0x11
            call draw_player
            call cars_done
            lda damage
            ora a
            rz
            ; Cracked rear glass and a broken lamp remain until retry.
            lda player_column
            adi 34
            mov h, a
            mvi l, 88
            mov a, m
            ani 231
            mov m, a
            inr l
            mov a, m
            ani 243
            mov m, a
            lda damage
            cpi 2
            rc
            mov a, h
            sui 32
            mov h, a
            mvi l, 79
            mov a, m
            ori 60
            mov m, a
            ret
clear_beam:
            mov h, a
            mvi l, 94
            mvi b, 5
            mvi a, 10
            call clear_rect
            xra a
            sta head_column
            ret
headlights:
            lda hero_x
            sui 16
            rrc
            rrc
            rrc
            ani 31
            ori 160
            sta head_column
            adi 32
            mov h, a
            mvi b, 2
beam:
            mvi l, 94
            mvi m, 24
            inr l
            mvi m, 60
            inr l
            mvi m, 20
            inr l
            mvi m, 40
            inr l
            mvi m, 84
            inr l
            mvi m, 42
            inr l
            .loop 2
                mvi m, 85
                inr l
                mvi m, 170
                inr l
            .endloop
            mov a, h
            adi 4
            mov h, a
            dcr b
            jnz beam
            ret

actor_read:
            mov e, m
            inx h
            mov d, m
            inx h
            mov c, m
            inx h
            mov b, m
            mov a, d
            ora a
            ret
erase_actor:
            call actor_read
            rz
            mov a, b
            cpi 8
            jc body_size
            xchg
            mvi b, 5
            cpi 10
            mvi a, 22
            jc clear_rect
            mvi a, 16
            mvi b, 3
            jmp clear_rect
body_size:
            mov a, c
            rrc
            rrc
            ani 7
            mov c, a
            mvi b, 0
            lxi h, actor_widths
            dad b
            mov a, m
            lxi h, actor_heights
            dad b
            mov b, a
            mov a, m
            xchg
            jmp clear_rect
paint_actor:
            call actor_read
            rz
            mov a, b
            cpi 8
            jz draw_blast
            jnc draw_effect
            inx h
            inx h
            mov a, m
            ora a
            jz body_page
            push d
            push b
            call body_page
            pop b
            pop h
            inr l
            inr l
            mov a, m
            ori 60
            mov m, a
            ret
body_page:
            mov a, c
            ani 16
            rrc
            rrc
            rrc
            rrc
            inr a
            add b
            add b
            mov b, a
            mov a, c
            ani 15
            mov c, a
            mov a, b
            jmp dispatch_art
draw_blast:
            mov a, c
            adi 12
            mov c, a
draw_effect:
            mvi a, 22
dispatch_art:
            push d
            push b
            call map_art
            pop b
            pop h
            mov a, c
            mvi b, 128
            call sprite_table
            jmp unmap_art

foreground_art:
            lda race_state
            cpi 2
            jnc clear_marshal
            lda ticks
            rrc
            rrc
            rrc
            ani 7
            mov b, a
            lda flag_pose
            cmp b
            rz
            mov a, b
            sta flag_pose
            call erase_marshal
            lda flag_pose
            mov c, a
            lxi d, 0xa582
            mvi a, 17
            jmp dispatch_art
clear_marshal:
            lda flag_pose
            cpi 255
            jz road_furniture
            mvi a, 255
            sta flag_pose
            call erase_marshal
road_furniture:
            lda hill_step
            mov b, a
            lda furniture_step
            cmp b
            rz
            mov a, b
            sta furniture_step
            lhld old_furniture
            mov a, h
            ora a
            cnz erase_furniture
            lxi h, 0
            shld old_furniture
            lda hill_step
            cpi 6
            rc
            cpi 121
            rnc
            sui 65
            cpi 14
            rc
            adi 65
            mov e, a
            mvi d, 0
            lxi h, furniture_table
            dad d
            dad d
            dad d
            mov e, m
            inx h
            mov d, m
            inx h
            mov a, m
            mov b, a
            ani 7
            mov c, a
            mov a, b
            rrc
            rrc
            rrc
            ani 3
            adi 18
            sta scene_kind
            xchg
            shld old_furniture
            xchg
            jmp dispatch_art
erase_marshal:
            lxi h, 0xa582
            mvi b, 4
            mvi a, 20
            call clear_rect
            lxi h, 0xa596
            mvi b, 4
            mvi a, 20
            jmp clear_rect
erase_furniture:
            push h
            mvi b, 3
            mvi a, 16
            call clear_rect
            pop h
            mov a, l
            adi 16
            mov l, a
            mvi b, 3
            mvi a, 16
            jmp clear_rect
old_furniture: .word 0
furniture_step: .byte 255
