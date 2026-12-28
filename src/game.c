typedef unsigned char u8;
typedef unsigned short u16;
#include "build/sprites.h"

extern volatile u8 v6_action_code, game_updates_required;
volatile u8 input_history[256];
extern void project_road(void), road(void), blit_pair(u16), draw_actor(u16), draw_hud(u16);
extern void bump_sound(void), coin_sound(void), kick_sound(void), hurt_sound(void);
enum { RIGHT = 1, LEFT = 2, GAS = 4, BRAKE = 8, TURBO = 16, SHIFT = 32 };
enum { TIMEOUT = 1, WRECK, FINISH };
short gradient, curvature;
u8 centers[64], phase, traffic_first, traffic_end;
u8 columns, rows, sprite_index, render_id, ready;
u8 speed, position, gear, boost, turbos, damage, seconds, result, passes;
u16 distance, score;
u8 starting;
static u8 held, ticks, fraction, flash, steering, drift;
static u8 displayed[32];
u16 last_traffic;
static const signed char turns[] = {0, 1, 2, 1, 0, -1, -2, -1, 0, 0,
                                    1, 2, 2, 1, 0, -1, -2, -2, -1, 0};
static const signed char lanes[] = {0, -1, 1, -2, 0, 1, -1, 2, 1, 0,
                                    -1, 2, 1, 0, -2, -1, 1, 0, -1, 1};
const u8 paint[] = {
    0, 9, 17, 24, 30, 35, 40, 44, 48, 51, 54, 57, 60, 63, 65, 67,
    69, 71, 73, 75, 77, 79, 80, 82, 83, 85, 86, 87, 88, 89, 90, 91,
    92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107,
    108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 121, 122, 123
};

static void draw(u8 pose, u16 addr) {
    sprite_index = pose;
    draw_actor(addr);
}

static void hud(u8 slot, u8 pose, u8 col, u8 y) {
    if (displayed[slot] == pose) return;
    displayed[slot] = pose;
    sprite_index = pose;
    draw_hud(((u16)(128 + col) << 8) | y);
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

static void view(void) {
    static u8 previous_position;
    short bend = curve();
    if (!ready || previous_position != position || curvature != -bend * 2) {
        previous_position = position;
        gradient = lateral() + bend * 63;
        curvature = -bend * 2;
        project_road();
    }
    u8 depth = distance & 31;
    u8 zcar = depth_z[depth];
    short x = centers[zcar];
    signed char lane = lanes[section()];
    if (lane == 2 || lane == -2) {
        short shoulder = 17 + zcar * 2;
        x += lane == -2 ? -shoulder : shoulder;
    } else if (lane) {
        short side = 8 + zcar + (zcar >> 2);
        x += lane == -1 ? -side : side;
    }
    u8 size = depth_size[depth];
    u8 kind = lane == 2 || lane == -2 ? 8 : (section() & 1) << 2;
    u16 traffic = 0;
    if (x >= 16 && x < 232 && band_first[depth]) {
        u8 col = (x - (size << 2)) >> 3;
        u8 y = 124 - zcar;
        traffic = ((u16)(192 + col) << 8) | y;
        traffic_first = band_first[depth];
        traffic_end = band_end[depth];
    } else {
        traffic_first = traffic_end = 0;
    }
    road();
    if (traffic) draw(TRAFFIC + kind + size, traffic - 0x4000);
    draw(CAR + steering + (boost || flash ? 3 : 0), 0x8e48);
    // The player window is rounded to whole POP B pairs (six byte columns).
    columns = 6;
    rows = 24;
    blit_pair(0x8e48);
    columns = 32;
    if (traffic_first) {
        rows = traffic_end - traffic_first;
        blit_pair(0x8000 + traffic_first);
    }
    if (!ready) {
        rows = 64;
        blit_pair(0xc042);
    } else {
        columns = 4;
        rows = 22;
        if (last_traffic && last_traffic != traffic) blit_pair(last_traffic);
        if (traffic) blit_pair(traffic);
        columns = 5;
        rows = 24;
        blit_pair(0xce48);
    }
    last_traffic = traffic;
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
        flash = 15;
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
    steering = keys & LEFT ? 1 : keys & RIGHT ? 2 : 0;
    if (steering) {
        move(steering == 2);
        move(steering == 2);
    }
    if (keys & GAS) starting = 0;
    if (starting) return;
    if (++ticks == 50) {
        ticks = 0;
        if (!--seconds) {
            result = TIMEOUT;
            return;
        }
    }
    if (flash) --flash;
    if (boost) --boost;
    if ((pressed & TURBO) && turbos && !boost) {
        --turbos;
        boost = 100;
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
        score += 20;
        if ((distance & 31) == 27) encounter();
        if (distance >= 640) result = FINISH;
    }
    phase = distance;
}

void play(void) {
    for (;;) {
        ready = speed = gear = boost = result = flash = passes = 0;
        steering = fraction = ticks = phase = distance = score = 0;
        position = 128;
        drift = 90;
        seconds = 31;
        turbos = 3;
        damage = 8;
        starting = 1;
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
        for (u8 i = 0; i < 3; ++i) {
            sprite_index = NOTICE + (result - 1) * 3 + i;
            draw_hud(0x8844 + ((u16)i * 1280));
        }
        while (v6_action_code & SHIFT) {}
        while (!(v6_action_code & SHIFT)) {}
    }
}
