// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Pin sensors for esp-emulator (phase-6/03b): what a sensor answers within microseconds of a firmware's edge. The
// program runs this module inside itself (its part interface, proto/PART_ABI.md in the esp-emulator repository), so no
// host time is involved. simora/engines/espemu.py gives each sensor one instance and sends it the same arming data
// QEMU gets, as one word with commas; the behaviour is that of Simora's esp32_gpio.c (qemu-patches/0002).
//   W,<min_low>,<wait>,<resp_low>,<resp_high>,<bit_low>,<high0>,<high1>,<end_low>,<nbits>,<hex>   single-wire frame (DHT)
//   E,<min_high>,<delay>,<width>                                                                    echo pulse (HC-SR04)
//   O,<rom hex16>,<temp 1/16 C>,<th>,<tl>,<cfg>,<strict>                                            DS18B20 (1-Wire)
//   K,<rows>,<cols>,<held keys, bit row * cols + col>                                               key matrix
//   A,<select pins>,<mV of channel 0>,...                                                           analog multiplexer
//   T                                                                                               TM1637 (its ACK)
// Pins: "D" the data or trigger pin, "E" the echo pin or a multiplexer's SIG; "0".."15" the rows then the
// columns, the selects, or CLK then DIO. All times in ns. Build: sh build.sh
typedef unsigned char u8;
typedef unsigned u32;
typedef unsigned long long u64;
typedef long long i64;
#define EXPORT(name) __attribute__((export_name(#name)))
#define LEN(a) ((int)(sizeof(a) / sizeof((a)[0])))

static u8 buf[2600];
static int pin_d = -1, pin_e = -1, mode;          // mode: 0, 'W', 'E' or 'O'
static int level = 1, idle_sent;                  // the chip's side of pin_d; the echo pin's resting level was sent
static int pins[16], npins;                       // the numbered pins of K, A and T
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

static u64 chip = ~0ull, want = ~0ull, said = ~0ull;   // levels the chip drives; levels this part holds and last sent
static int rows, cols, selects, mv[16], mv_said = -1;
static u64 held;
static int frame, clocks;

enum { IDLE, ROM, MATCH, FUNC, TX, WRITE, BUSY, ONES };
static struct {
    int state, strict, txlen, txbit, rxlen, nrx, func_next;
    i64 conv_end, conv_from, early, need;      // early: ms after its start that the first read before the end came, + 1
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
            int name = 0;
            int gpio = 0;
            while (p < stop) {
                u32 k = (u32)read_varint(&p);
                if (k == (1 << 3 | 2)) {
                    int m = (int)read_varint(&p);
                    name = p[0];
                    if (name >= '0' && name <= '9') {
                        for (name = 0; m > 0; m--) {
                            name = name * 10 + (*p++ - '0');
                        }
                    }
                    p += m;
                } else {
                    gpio = (int)read_varint(&p);
                }
            }
            if (name < 16) {
                pins[name] = gpio;
                npins = name >= npins ? name + 1 : npins;
            } else {
                *(name == 'E' ? &pin_e : &pin_d) = gpio;
            }
        }
        p = stop;
    }
}

EXPORT(part_register) int part_register(void)
{
    static u8 claim[32], outer[48], analog[8];
    if (npins) {                                  // the pins it may drive, and every transition of all of them
        u64 all = 0;
        for (int i = 0; i < npins; i++) {
            all |= 1ull << pins[i];
        }
        u8 *q = num(num(claim, 1, pin_e >= 0 ? 0 : all), 2, all);
        int n = (int)(sub(outer, 1, claim, (int)(q - claim)) - outer);
        u8 *p = sub(num(buf, 1, 1), 2, (const u8 *)"simora-pins", 11);
        p = sub(p, 3, outer, n);
        if (pin_e >= 0) {                         // an analog multiplexer: SIG is an ADC pad
            n = (int)(sub(outer, 5, analog, (int)(num(analog, 1, (u32)pin_e) - analog)) - outer);
            p = sub(p, 3, outer, n);
        }
        return (int)(p - buf);
    }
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
            ow.conv_from = now;
            ow.conv_end = now + (ow.strict ? 93750000ll << (ow.scratch[4] >> 5 & 3) : 0);
            ow_settle(now);
            ow.state = ow.conv_end ? BUSY : ONES;
        } else if (b == 0xBE) {
            ow_settle(now);
            i64 need = 93750000ll << (ow.scratch[4] >> 5 & 3);
            if (ow.conv_from && now < ow.conv_from + need && !ow.early) {
                ow.early = (now - ow.conv_from) / 1000000 + 1, ow.need = (need + 999999) / 1000000;
            }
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

static void set(int pin, int high)
{
    want = high ? want | 1ull << pin : want & ~(1ull << pin);
}

// A pressed key joins its row and column: a pin the chip drives low pulls the other end low. An undriven pin reads
// high here, so both scan directions work. No ghosting through several keys and no bounce, as on the other engines.
static void keys(void)
{
    for (int i = 0; i < npins; i++) {
        set(pins[i], 1);
    }
    for (int k = 0; k < rows * cols; k++) {
        int r = pins[k / cols], c = pins[rows + k % cols];
        if (held >> k & 1) {
            if (!(chip >> r & 1)) {
                set(c, 0);
            }
            if (!(chip >> c & 1)) {
                set(r, 0);
            }
        }
    }
}

// TM1637: DIO falling while CLK is high starts a frame, rising stops it; DIO is held low from the 8th to the 9th
// falling clock of every byte (the CLK fall after the start is not a clock of the first byte)
static void tm_edge(u64 before)
{
    int clk = pins[0], dio = pins[1];
    int c0 = (int)(before >> clk & 1), c1 = (int)(chip >> clk & 1);
    int d1 = (int)(chip >> dio & 1);
    if (d1 != (int)(before >> dio & 1) && c0 && c1) {
        frame = !d1, clocks = -1;
        if (!frame) {
            set(dio, 1);
        }
    } else if (frame && c0 && !c1) {
        clocks = (clocks + 1) % 9;
        if (clocks == 8 || clocks == 0) {
            set(dio, clocks == 0);
        }
    }
}

static int channel(void)
{
    int ch = 0;
    for (int i = 0; i < selects; i++) {
        ch |= (int)(chip >> pins[i] & 1) << i;
    }
    return ch;
}

EXPORT(part_on_pins) void part_on_pins(i64 levels, i64 now)
{
    if (npins) {
        u64 before = chip;
        chip = (u64)levels;
        if (mode == 'K') {
            keys();
        } else if (mode == 'T') {
            tm_edge(before);
        }
        return;
    }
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
    if (npins) {
        if (mode == 'A' && mv[channel()] != mv_said) {
            mv_said = mv[channel()];
            int n = (int)(num(num(body, 1, (u32)pin_e), 2, (u32)mv_said) - body);
            return (int)(sub(num(buf, 1, (u64)now), 13, body, n) - buf);
        }
        for (int i = 0; i < npins; i++) {
            u64 bit = 1ull << pins[i];
            if ((want ^ said) & bit) {
                said ^= bit;
                int n = (int)(num(num(body, 1, (u32)pins[i]), 2, !!(want & bit)) - body);
                return (int)(sub(num(buf, 1, (u64)now), 6, body, n) - buf);
            }
        }
        return 0;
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
    if (len < 1 || (len > 1 && buf[1] != ',')) {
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
    } else if (mode == 'K') {
        rows = (int)number(), cols = (int)number(), held = (u64)number();
        if (rows + cols != npins) {
            mode = 0;                             // not this board's matrix
            return;
        }
        keys();
    } else if (mode == 'A') {
        selects = (int)number();
        for (int i = 0; i < 1 << selects && i < 16; i++) {
            mv[i] = (int)number();
        }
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
    return (int)(value(value(value(value(value(buf, 'w', waves), 't', (u64)wave_at), 'v', violations), 'e', (u64)ow.early), 'n', (u64)ow.need) - buf);
}
