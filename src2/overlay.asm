inverse_step: .byte 255
palette_pending: .byte 0
distance_phase: .byte 0
actor_ptr: .word 0
old_count: .byte 0
stay_right: .byte 0
struck_model: .byte 0
inverse:    .word 0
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
            add a
            mov e, a
            mvi d, 0
            lxi h, inverse_index
            dad d
            mov e, m
            inx h
            mov d, m
            xchg
            shld inverse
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
            call actors_visible
            rz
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
            mvi b, 94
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
            ; Include the extra column swept by an opaque steering pose.
            lda player_column
            sui 6
            mov e, a
            mov a, m
            sub e
            mvi e, 5
            cpi 13
            jc intersects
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
            call actors_visible
            jz paint_hero
            lxi h, displayed
            call erase_actor
            lxi h, displayed+6
            call erase_actor
            lxi h, displayed+12
            call erase_actor
            lxi h, displayed+18
            call erase_actor
.macro COMMIT_ACTOR(pos)
            lhld upcoming + pos
            shld displayed + pos
            lhld upcoming + pos + 2
            shld displayed + pos + 2
            lhld upcoming + pos + 4
            shld displayed + pos + 4
.endmacro
            COMMIT_ACTOR(0)
            COMMIT_ACTOR(6)
            COMMIT_ACTOR(12)
            COMMIT_ACTOR(18)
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
            jnz clear_rect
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
            mvi a, 128
            sta map_two
            out 0x11
            xchg
            mov a, c
            mvi b, 224
            call sprite_table
            jmp cars_done
draw_effect:
            mvi a, 21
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
            lxi d, 0xa24f
            mvi a, 17
            jmp dispatch_art
clear_marshal:
            lda flag_pose
            cpi 255
            rz
            mvi a, 255
            sta flag_pose
            jmp erase_marshal
road_furniture:
            lda hill_step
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
            mov l, m
            xchg
            shld old_furniture
            xchg
draw_prop:
            mov a, d
            ora a
            rz
            mov c, l
            mvi a, 18
            mov b, a
            mov a, l
            cpi 32
            mov a, b
            jc dispatch_art
            inr b
            mov a, l
            cpi 64
            jc tree_page
            inr b
tree_page:
            ani 31
            cpi 16
            jc tree_pose
            sui 10
tree_pose:
            mov c, a
            mov a, b
            jmp dispatch_art
erase_marshal:
            lxi h, 0xa24f
            mvi b, 4
            mvi a, 20
            call clear_rect
            lxi h, 0xa263
            mvi b, 4
            mvi a, 20
            jmp clear_rect
erase_furniture:
            mov a, l
            cpi 107
            mvi a, 16
            mvi b, 3
            jnc clear_rect
            push h
            call clear_rect
            pop h
            mov a, l
            adi 16
            mov l, a
            mvi b, 3
            mvi a, 16
            jmp clear_rect
old_furniture: .word 0
