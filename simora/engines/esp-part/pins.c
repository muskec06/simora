// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Pin sensors for esp-emulator (phase-6/03b): what a sensor answers within microseconds of a firmware's edge. The
// program runs this module inside itself (its part interface, proto/PART_ABI.md in the esp-emulator repository), so no
// host time is involved. simora/engines/espemu.py gives each sensor one instance and sends it the same arming data
// QEMU gets, as one word with commas; the behaviour is that of Simora's esp32_gpio.c (qemu-patches/0002).
//   W,<min_low>,<wait>,<resp_low>,<resp_high>,<bit_low>,<high0>,<high1>,<end_low>,<nbits>,<hex>   single-wire frame (DHT)
//   E,<min_high>,<delay>,<width>                                                                    echo pulse (HC-SR04)
//   O,<rom hex16>,<temp 1/16 C>,<th>,<tl>,<cfg>,<strict>                                            DS18B20 (1-Wire)
// Pins: "D" the data or trigger pin, "E" the echo pin. All times in ns. Build: sh build.sh
typedef unsigned char u8;
typedef unsigned u32;
typedef unsigned long long u64;
typedef long long i64;
#define EXPORT(name) __attribute__((export_name(#name)))
#define LEN(a) ((int)(sizeof(a) / sizeof((a)[0])))

static u8 buf[2600];
static int pin_d = -1, pin_e = -1, mode;          // mode: 0, 'W', 'E' or 'O'
static int level = 1, idle_sent;                  // the chip's side of pin_d; the echo pin's resting level was sent
static i64 since, last_now;                       // when pin_d last changed; the clock at the last call

static int play_pin;                              // the answer the next poll hands over
static i64 play_at;
static u32 play[2 * 64 + 4];
static int play_n, play_first;

static u32 waves, violations;                     // counters for the runner (part_state)
static i64 wave_at;

static i64 min_ns, wait_ns, resp_low, resp_high, bit_low, high0, high1, end_low, width;
static int nbits;
static u8 bits[8];

enum { IDLE, ROM, MATCH, FUNC, TX, WRITE, BUSY, ONES };
static struct {
    int state, strict, txlen, txbit, rxlen, nrx, func_next;
    i64 conv_end;
    int temp_next;
    u8 rom[8], scratch[9], tx[9], rx[8], cur;
} ow;

static u8 *varint(u8 *p, u64 v)
{
    while (v > 127) {
        *p++ = (u8)(v | 128);
        v >>= 7;
    }
    *p++ = (u8)v;
    return p;
}

static u8 *num(u8 *p, int field, u64 v)
{
    return varint(varint(p, (u32)field << 3), v);
}

static u8 *sub(u8 *p, int field, const u8 *body, int n)
{
    p = varint(varint(p, (u32)field << 3 | 2), (u32)n);
    for (int i = 0; i < n; i++) {
        *p++ = body[i];
    }
    return p;
}

EXPORT(part_abi_version) int part_abi_version(void) { return 1; }
EXPORT(part_buffer) int part_buffer(void) { return (int)(unsigned long)buf; }
EXPORT(part_buffer_len) int part_buffer_len(void) { return LEN(buf); }

static u64 read_varint(const u8 **p)
{
    u64 v = 0;
    int shift = 0;
    do {
        v |= (u64)(**p & 127) << shift;
        shift += 7;
    } while (*(*p)++ & 128);
    return v;
}

EXPORT(part_configure) void part_configure(int len)   // PartConfig.pins: map entries {1: name, 2: gpio}
{
    const u8 *p = buf, *end = buf + len;
    while (p < end) {
        u32 key = (u32)read_varint(&p);
        if ((key & 7) != 2) {
            read_varint(&p);
            continue;
        }
        int n = (int)read_varint(&p);
        const u8 *stop = p + n;
        if (key >> 3 == 1) {
            char name = 0;
            int gpio = 0;
            while (p < stop) {
                u32 k = (u32)read_varint(&p);
                if (k == (1 << 3 | 2)) {
                    int m = (int)read_varint(&p);
                    name = (char)p[0];
                    p += m;
                } else {
                    gpio = (int)read_varint(&p);
                }
            }
            *(name == 'E' ? &pin_e : &pin_d) = gpio;
        }
        p = stop;
    }
}

EXPORT(part_register) int part_register(void)
{
    static u8 claim[32], outer[40];
    u8 *q = num(claim, 1, 1ull << (pin_e >= 0 ? pin_e : pin_d));   // drives
    q = num(q, 2, 1ull << pin_d);                                  // every transition
    int n = (int)(sub(outer, 1, claim, (int)(q - claim)) - outer);
    u8 *p = num(buf, 1, 1);
    p = sub(p, 2, (const u8 *)"simora-pins", 11);
    return (int)(sub(p, 3, outer, n) - buf);
}

static void answer(int pin, int first, i64 at)
{
    play_pin = pin, play_first = first, play_at = at, play_n = 0;
}

static void hold(i64 ns)
{
    play[play_n++] = (u32)ns;
}

static void wave_edge(i64 now)                    // released after a long enough low: the sensor sends its frame
{
    if (!level || now - since < min_ns) {
        return;
    }
    answer(pin_d, 0, now + wait_ns);
    hold(resp_low), hold(resp_high);
    for (int b = 0; b < nbits; b++) {
        hold(bit_low), hold(bits[b / 8] >> (7 - b % 8) & 1 ? high1 : high0);
    }
    hold(end_low);
    waves++, wave_at = now;
}

static void echo_edge(i64 now)                    // the trigger's high ended
{
    if (!level && now - since >= min_ns) {
        answer(pin_e, 1, now + wait_ns);
        hold(width);
    }
}

// DS18B20 (Maxim datasheet): see the comment at ow_edge in qemu-patches/0002; search ROM is not modelled
static u8 crc8(const u8 *d, int n)
{
    u8 crc = 0;
    for (int i = 0; i < n; i++) {
        u8 b = d[i];
        for (int k = 0; k < 8; k++, b >>= 1) {
            crc = (u8)(crc >> 1 ^ ((crc ^ b) & 1 ? 0x8C : 0));
        }
    }
    return crc;
}

static void ow_settle(i64 now)
{
    if (ow.conv_end && now >= ow.conv_end) {
        int res = ow.scratch[4] >> 5 & 3;         // 9..12 bits: the low 3..0 bits are undefined (0 here)
        u32 t = (u32)ow.temp_next & ~((1u << (3 - res)) - 1);
        ow.scratch[0] = (u8)t, ow.scratch[1] = (u8)(t >> 8);
        ow.conv_end = 0;
    }
}

static void ow_send(const u8 *d, int n, int func_next)
{
    for (int i = 0; i < n; i++) {
        ow.tx[i] = d[i];
    }
    ow.txlen = n * 8, ow.txbit = 0, ow.func_next = func_next, ow.state = TX;
}

static void ow_byte(u8 b, i64 now)
{
    switch (ow.state) {
    case ROM:
        if (b == 0x33) {
            ow_send(ow.rom, 8, 1);
        } else {
            ow.state = b == 0xCC ? FUNC : b == 0x55 ? MATCH : IDLE;
        }
        ow.rxlen = 0;
        break;
    case MATCH:
        ow.rx[ow.rxlen++] = b;
        if (ow.rxlen == 8) {
            ow.state = FUNC;
            for (int i = 0; i < 8; i++) {
                if (ow.rx[i] != ow.rom[i]) {
                    ow.state = IDLE;
                }
            }
        }
        break;
    case FUNC:
        ow.rxlen = 0;
        if (b == 0x44) {                          // convert T: 93.75 ms for 9 bits, doubling to 750 ms for 12
            ow.conv_end = now + (ow.strict ? 93750000ll << (ow.scratch[4] >> 5 & 3) : 0);
            ow_settle(now);
            ow.state = ow.conv_end ? BUSY : ONES;
        } else if (b == 0xBE) {
            ow_settle(now);
            ow.scratch[8] = crc8(ow.scratch, 8);
            ow_send(ow.scratch, 9, 0);
        } else {
            ow.state = b == 0x4E ? WRITE : b == 0xB4 || b == 0xB8 || b == 0x48 ? ONES : IDLE;
        }
        break;
    case WRITE:
        ow.scratch[2 + ow.rxlen++] = b;
        if (ow.rxlen == 3) {
            ow.scratch[4] = (u8)((ow.scratch[4] & 0x60) | 0x1F);   // only R1 R0 are writable
            ow.state = IDLE;
        }
        break;
    }
}

static void ow_edge(i64 now)
{
    if (!level) {                                 // a slot or a reset starts
        int bit = 1;
        if (ow.state == TX) {
            bit = ow.tx[ow.txbit / 8] >> (ow.txbit % 8) & 1;       // LSB first
            if (++ow.txbit == ow.txlen) {
                ow.state = ow.func_next ? FUNC : IDLE;
            }
        } else if (ow.state == BUSY) {
            ow_settle(now);
            bit = !ow.conv_end;
        }
        if (!bit) {
            answer(pin_d, 0, now);
            hold(30000);
        }
        return;
    }
    i64 low = now - since;
    if (low >= 480000) {                          // reset: presence 30 us after the release, for 120 us
        ow_settle(now);
        ow.state = ROM, ow.nrx = 0, ow.cur = 0;
        answer(pin_d, 0, now + 30000);
        hold(120000);
    } else if (ow.state == ROM || ow.state == MATCH || ow.state == FUNC || ow.state == WRITE) {
        if (ow.strict && low >= 15000 && low < 60000) {
            violations++;                         // neither a 1 (< 15 us) nor a 0 (>= 60 us)
        }
        ow.cur |= (u8)((low < 15000) << ow.nrx);
        if (++ow.nrx == 8) {
            u8 b = ow.cur;
            ow.nrx = 0, ow.cur = 0;
            ow_byte(b, now);
        }
    }
}

EXPORT(part_on_pins) void part_on_pins(i64 levels, i64 now)
{
    int l = (int)(levels >> pin_d & 1);
    if (now < last_now) {                         // the chip restarted its clock; the sensor carries on
        if (ow.conv_end) {
            ow.conv_end = ow.conv_end > last_now ? ow.conv_end - last_now : 1;
        }
        since = now, level = l;
    }
    last_now = now;
    if (l == level) {
        return;
    }
    level = l;
    if (mode == 'W') {
        wave_edge(now);
    } else if (mode == 'E') {
        echo_edge(now);
    } else if (mode == 'O') {
        ow_edge(now);
    }
    since = now;
}

EXPORT(part_poll) int part_poll(i64 now)
{
    static u8 body[2 * 64 * 5 + 64], w[2 * 64 * 5 + 20];
    if (now >= last_now) {
        last_now = now;
    }
    if (pin_e >= 0 && !idle_sent) {               // an echo output rests low
        idle_sent = 1;
        int n = (int)(num(num(body, 1, (u32)pin_e), 2, 0) - body);
        return (int)(sub(num(buf, 1, (u64)now), 6, body, n) - buf);
    }
    if (!play_n) {
        return 0;
    }
    u8 *q = w;
    for (int i = 0; i < play_n; i++) {
        q = varint(q, play[i]);
    }
    play_n = 0;
    u8 *b = sub(num(num(body, 1, (u32)play_pin), 2, (u32)play_first), 3, w, (int)(q - w));
    return (int)(sub(num(buf, 1, (u64)play_at), 14, body, (int)(b - body)) - buf);
}

static const u8 *at, *stop;

static i64 number(void)                           // the next decimal of the line
{
    int neg = 0;
    i64 v = 0;
    at += at < stop && *at == ',';
    if (at < stop && *at == '-') {
        neg = 1, at++;
    }
    while (at < stop && *at >= '0' && *at <= '9') {
        v = v * 10 + (*at++ - '0');
    }
    return neg ? -v : v;
}

static void hexes(u8 *out, int n)                 // the next hex word, left-aligned
{
    at += at < stop && *at == ',';
    for (int i = 0; i < n; i++) {
        out[i] = 0;
    }
    for (int i = 0; i < 2 * n && at < stop && *at != ','; i++, at++) {
        int v = *at <= '9' ? *at - '0' : (*at | 32) - 'a' + 10;
        out[i / 2] |= (u8)(v << (i % 2 ? 0 : 4));
    }
}

EXPORT(part_on_input) void part_on_input(int len)
{
    int first = !mode;
    if (len < 2 || buf[1] != ',') {
        return;
    }
    at = buf + 1, stop = buf + len;
    mode = buf[0];
    if (mode == 'W') {
        min_ns = number(), wait_ns = number(), resp_low = number(), resp_high = number(), bit_low = number();
        high0 = number(), high1 = number(), end_low = number(), nbits = (int)number();
        nbits = nbits > 64 ? 64 : nbits;
        hexes(bits, 8);
    } else if (mode == 'E') {
        min_ns = number(), wait_ns = number(), width = number();
    } else if (mode == 'O') {
        hexes(ow.rom, 8);
        ow.temp_next = (int)number();
        int th = (int)number(), tl = (int)number(), cfg = (int)number();
        ow.strict = (int)number();
        if (first) {                              // power-up: 85 C, TH, TL, configuration
            const u8 up[8] = {0x50, 0x05, (u8)th, (u8)tl, (u8)((cfg & 0x60) | 0x1F), 0xFF, 0x0C, 0x10};
            for (int i = 0; i < 8; i++) {
                ow.scratch[i] = up[i];
            }
        }
    }
}

static u8 *value(u8 *p, char name, u64 v)         // PartState.values: one map entry of strings
{
    u8 text[20], entry[32], key = (u8)name;
    int n = LEN(text);
    do {
        text[--n] = (u8)('0' + v % 10);
        v /= 10;
    } while (v);
    u8 *e = sub(sub(entry, 1, &key, 1), 2, text + n, LEN(text) - n);
    return sub(p, 1, entry, (int)(e - entry));
}

EXPORT(part_state) int part_state(void)
{
    return (int)(value(value(value(buf, 'w', waves), 't', (u64)wave_at), 'v', violations) - buf);
}
