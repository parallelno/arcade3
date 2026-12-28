typedef unsigned char u8;
typedef unsigned short u16;
#include "build/sprites.h"

extern volatile u8 v6_action_code, game_updates_required;
volatile u8 input_history[256];
extern void project_road(void), road(void), blit_pair(u16), draw_screen(u16);
extern void cache_player(u16), cache_traffic(u16), cache_dust(u16), cache_prop(u16);
extern void draw_player(void), draw_traffic(u16);
extern void draw_gate(u16);
extern void prepare_player(void), clear_distant(void);
extern void bump_sound(void), coin_sound(void), kick_sound(void), hurt_sound(void);
enum { RIGHT = 1, LEFT = 2, GAS = 4, BRAKE = 8, TURBO = 16, SHIFT = 32 };
enum { TIMEOUT = 1, WRECK, FINISH };
short gradient, curvature;
u8 centers[64], phase, traffic_first, traffic_end;
u8 columns, rows, sprite_index, render_id, ready, buffered, overlap;
u8 direct_traffic;
u8 speed, position, gear, boost, turbos, damage, seconds, result, passes;
u16 distance, score;
u8 starting;
u8 flag_frame, gate_frame, launch_ticks;
static u8 held, ticks, fraction, steering, drift, turn_ticks, impact_col;
u8 dust_ticks, spin, pose, traffic_pose, hit;
static const u8 effect_frame[] = {0, 3, 3, 3, 3, 3, 3, 2, 2, 2, 2, 2, 2,
                                    1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0};
static u8 displayed[32];
u16 last_traffic, prop, last_prop;
static const signed char turns[] = {0, 1, 2, 1, 0, -1, -2, -1, 0, 0,
                                    1, 2, 2, 1, 0, -1, -2, -2, -1, 0};
static const signed char lanes[] = {0, -1, 1, -2, 0, 1, -1, 2, 1, 0,
                                    -1, 2, 1, 0, -2, -1, 1, 0, -1, 1};

static void hud(u8 slot, u8 pose, u8 col, u8 y) {
    if (displayed[slot] == pose) return;
    displayed[slot] = pose;
    sprite_index = pose;
    draw_screen(((u16)(128 + col) << 8) | y);
}

static void number(u8 slot, u16 n, u8 col, u8 y, u8 count) {
    static u16 previous[6];
    if (ready && previous[slot] == n) return;
    previous[slot] = n;
    static const u16 places[] = {1, 10, 100, 1000, 10000};
    while (count) {
        u16 divisor = places[--count];
        u8 digit = 0;
        while (n >= divisor) {
            n -= divisor;
            ++digit;
        }
        hud(slot++, DIGIT + digit, col++, y);
    }
}

static void dashboard(void) {
    static u16 next_change;
    static u8 old_damage;
    number(0, (u16)speed << 1, 14, 40, 3);
    number(3, seconds, 14, 8, 2);
    number(5, score, 2, 8, 5);
    hud(10, DIGIT + turbos, 5, 40);
    hud(11, GEAR + gear, 10, 18);
    if (!ready) next_change = 80;
    if (ready && old_damage == damage && distance < next_change) return;
    if (distance >= next_change) next_change += 80;
    old_damage = damage;
    for (u8 i = 0; i < 8; ++i) {
        hud(12 + i, BAR + (distance < (u16)(i + 1) * 80), 22 + i, 40);
        hud(20 + i, BAR + (i < damage ? 2 : 0), 23 + i, 9);
    }
}

static u8 section(void) {
    return distance >= 640 ? 19 : distance >> 5;
}

static short curve(void) {
    u8 index = section();
    short bend = turns[index];
    if ((distance & 31) < 16 || index == 19)
        bend *= 2;
    else
        bend += turns[index + 1];
    return bend > 3 ? 3 : bend < -3 ? -3 : bend;
}

static short lateral(void) {
    short offset = 128 - position;
    if (offset > 80) return offset * 2 - 80;
    if (offset < -80) return offset * 2 + 80;
    return offset;
}

static void animate(void) {
    static const u8 skid[] = {0, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4,
                                 2, 2, 2, 2, 1, 1, 1, 1, 3, 3, 3, 3};
    if (spin) pose = skid[spin];
    else {
        pose = steering;
        if (turn_ticks >= 9) pose += 2;
        if (boost) pose += (render_id & 1) ? 5 : 10;
    }
    cache_player(CAR + pose);
    if (dust_ticks) cache_dust(DUST + effect_frame[dust_ticks]);
}

static void scroll_paint(void) {
    static u8 previous_travel;
    // Four paint steps per distance unit. Stay below half a 16-step stripe
    // period per render so missed ticks cannot make the road run backwards.
    u8 travel = ((u8)distance << 2) | (fraction >> 6);
    u8 step = travel - previous_travel;
    previous_travel = travel;
    if (ready) phase += step > 7 ? 7 : step;
}

static short actor_x(u8 z, signed char lane) {
    short x = centers[z];
    short side = 8 + z + (z >> 2);
    if (lane == -1) return x - side;
    if (lane == 1) return x + side;
    if (lane == -2) return x - 17 - z * 2;
    if (lane == 2) return x + 17 + z * 2;
    return x;
}

static u8 needs_buffer(void) {
    if (!ready || dust_ticks) return 1;
    if (traffic_first && traffic_first < 96) return 1;
    return last_traffic && (u8)last_traffic < 96;
}

static u16 object_address(short x, u8 depth) {
    u8 col = (x - (depth_size[depth] << 2)) >> 3;
    return ((u16)(192 + col) << 8) | (124 - depth_z[depth]);
}

// Use the same projected height and buffered rows as the approaching car.
static void roadside(u8 depth) {
    static const u8 props[] = {SCENERY, STREET, SCENERY + 4, STREET + 4,
                               SCENERY + 8, STREET + 8, SCENERY + 12, STREET + 12};
    u8 index = section();
    if (!(index & 1)) return;
    u8 z = depth_z[depth];
    u8 size = depth_size[depth];
    short offset = 22 + z * 2 + (size << 2) + (z >> 2);
    short x = centers[z];
    if ((index & 4) || index == 11) x -= offset;
    else x += offset;
    if (x < 16 || x >= 232) return;
    prop = object_address(x, depth);
    cache_prop(props[(index >> 1) & 7] + size);
}

static u8 flag_pose(void) {
    static const u8 wave[] = {1, 2, 3, 4, 4, 3, 5, 6, 7, 7, 6, 5, 3, 4, 3, 2};
    if (starting) return wave[(render_id >> 2) & 15];
    return 0;
}

static u8 gate_pose(void) {
    if (starting) return 9;
    if (launch_ticks) return 10;
    if (result == FINISH) return 12;
    if (section() == 19) return 11;
    return 8;
}

static void race_signals(void) {
    u8 gate = gate_pose();
    if (gate != gate_frame) {
        gate_frame = gate;
        draw_gate(gate);
    }
    u8 flag = flag_pose();
    if (flag != flag_frame) {
        flag_frame = flag;
        draw_gate(flag);
    }
}

static void view(void) {
    static u8 previous_position;
    scroll_paint();
    short bend = curve();
    if (!ready || previous_position != position || curvature != -bend * 2) {
        previous_position = position;
        gradient = lateral() + bend * 63;
        curvature = -bend * 2;
        project_road();
    }
    u8 depth = distance & 31;
    u8 zcar = depth_z[depth];
    signed char lane = lanes[section()];
    short x = actor_x(zcar, lane);
    u8 size = depth_size[depth];
    u8 kind = lane == 2 || lane == -2 ? 8 : (section() & 1) << 2;
    u16 traffic = 0;
    prop = 0;
    traffic_pose = TRAFFIC + kind + size;
    if (spin) {
        traffic = ((u16)impact_col << 8) | 90;
        traffic_first = 90;
        traffic_end = 112;
        traffic_pose = BURST + effect_frame[spin];
    } else if (!hit && x >= 16 && x < 232 && band_first[depth]) {
        traffic = object_address(x, depth);
        traffic_first = band_first[depth];
        traffic_end = band_end[depth];
        if (depth >= 6 && depth <= 23) roadside(depth);
    } else {
        traffic_first = traffic_end = 0;
    }
    overlap = needs_buffer();
    animate();
    if (traffic) cache_traffic(traffic_pose);
    // Restore the stationary grid before the first moving road pass.
    if (!starting && flag_frame) {
        draw_gate(0);
        flag_frame = 0;
    }
    road();
    if (direct_traffic) clear_distant();
    if (traffic && (!overlap || direct_traffic)) draw_traffic(traffic - 0x4000);
    // Restore the shared window before composing overlapping actors in depth order.
    prepare_player();
    if (traffic && overlap && !direct_traffic) draw_traffic(traffic - 0x4000);
    draw_player();
    if (buffered) {
        columns = 6;
        rows = 24;
        blit_pair(0x8e48);
    }
    columns = 32;
    if (traffic_first && !direct_traffic) {
        rows = traffic_end - traffic_first;
        blit_pair(0x8000 + traffic_first);
    }
    if (!ready) {
        rows = 64;
        blit_pair(0xc042);
    } else {
        if (!direct_traffic) {
            columns = 4;
            rows = 22;
            if (last_traffic && last_traffic != traffic) blit_pair(last_traffic);
            if (traffic) blit_pair(traffic);
        }
        if (prop || last_prop) {
            columns = 4;
            rows = 22;
            if (last_prop && last_prop != prop) blit_pair(last_prop);
            if (prop) blit_pair(prop);
        }
        if (buffered) {
            columns = 5;
            rows = 24;
            blit_pair(0xce48);
        }
    }
    last_traffic = traffic;
    last_prop = prop;
    race_signals();
    dashboard();
    ++render_id;
}

static void move(u8 right) {
    if (right && position < 248) ++position;
    if (!right && position > 8) --position;
}

static void encounter(void) {
    // At depth 27 the vehicle reaches scanline 49 of the perspective table.
    short dx = (lateral() * 49 + curve() * 735) >> 6;
    signed char lane = lanes[section()];
    if (lane == 1 || lane == -1) dx += lane * 69;
    if (lane == 2 || lane == -2) dx += lane * 115;
    if (dx > -32 && dx < 32) {
        speed >>= 1;
        boost = 0;
        hit = 1;
        impact_col = 192 + ((112 + dx) >> 3);
        spin = dust_ticks = 24;
        hurt_sound();
        if (!--damage) result = WRECK;
    } else {
        ++passes;
        score += 500;
        coin_sound();
    }
}

static void update(u8 clock) {
    u8 keys = input_history[clock];
    u8 pressed = keys & ~held;
    held = keys;
    if (pressed & SHIFT) {
        gear ^= 1;
        bump_sound();
    }
    u8 direction = keys & LEFT ? 1 : keys & RIGHT ? 2 : 0;
    if (!speed) direction = 0;
    if (direction != steering) turn_ticks = 0;
    steering = direction;
    if (steering) {
        if (turn_ticks < 9) ++turn_ticks;
        move(steering == 2);
        move(steering == 2);
    }
    if (launch_ticks) --launch_ticks;
    if (starting && (keys & GAS)) {
        starting = 0;
        launch_ticks = 32;
    }
    if (starting) return;
    if (++ticks == 50) {
        ticks = 0;
        if (!--seconds) {
            result = TIMEOUT;
            return;
        }
    }
    if (spin) --spin;
    if (dust_ticks) --dust_ticks;
    if (!speed && (pressed & GAS)) dust_ticks = 24;
    if (boost) --boost;
    if ((pressed & TURBO) && turbos && !boost && !spin) {
        --turbos;
        boost = 100;
        dust_ticks = 24;
        kick_sound();
    }
    u8 grass = position < 16 || position > 240;
    u8 limit = grass ? 32 : boost ? 170 : gear ? 141 : 80;
    if (keys & BRAKE) {
        speed = speed > 2 ? speed - 3 : 0;
    } else if (speed > limit || !(keys & GAS)) {
        if (speed && (grass || !(ticks & 1))) --speed;
    } else if (speed < limit && (boost || !(ticks & (gear && speed < 70 ? 7 : 1)))) {
        ++speed;
    }
    drift += speed;
    if (drift < speed) {
        signed char turn = turns[section()];
        if (turn) move(turn < 0);
        if (turn == 2 || turn == -2) move(turn < 0);
    }
    fraction += speed;
    if (fraction < speed) {
        ++distance;
        if (!(distance & 31)) hit = 0;
        score += 20;
        if ((distance & 31) == 27) encounter();
        if (distance >= 640) result = FINISH;
    }
}

void play(void) {
    for (;;) {
        ready = speed = gear = boost = result = passes = 0;
        spin = dust_ticks = hit = turn_ticks = launch_ticks = 0;
        steering = fraction = ticks = phase = distance = score = 0;
        position = 128;
        drift = 90;
        seconds = 45;
        turbos = 3;
        damage = 8;
        starting = 1;
        flag_frame = gate_frame = 255;
        held = v6_action_code;
        for (u8 i = 0; i < 32; ++i) displayed[i] = 255;
        view();
        ready = 1;
        u8 clock = game_updates_required;
        while (!result) {
            u8 now = game_updates_required;
            if (now == clock) continue;
            while (clock != now && !result) update(clock++);
            view();
        }
        // Let a fatal impact finish animating before painting the result panel.
        while (spin) {
            u8 now = game_updates_required;
            if (now == clock) continue;
            while (clock != now && spin) {
                ++clock;
                --spin;
                --dust_ticks;
            }
            view();
        }
        if (result != FINISH) {
            sprite_index = NOTICE + result - 1;
            draw_screen(0x8770);
        }
        sprite_index = RESTART;
        draw_screen(0x8762);
        while (v6_action_code & SHIFT) {}
        while (!(v6_action_code & SHIFT)) {}
    }
}
