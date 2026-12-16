#include "concordia_core.h"

static const uint64_t M61 = (1ULL << 61) - 1ULL;
static const int64_t  MERSENNE_LADDER[7] = {7, 31, 127, 8191, 131071, 524287, 2147483647};
static const uint8_t HSIAO_COLS[64] = {
    0x07U, 0x0BU, 0x0DU, 0x0EU, 0x13U, 0x15U, 0x16U, 0x19U,
    0x1AU, 0x1CU, 0x23U, 0x25U, 0x26U, 0x29U, 0x2AU, 0x2CU,
    0x31U, 0x32U, 0x34U, 0x38U, 0x43U, 0x45U, 0x46U, 0x49U,
    0x4AU, 0x4CU, 0x51U, 0x52U, 0x54U, 0x58U, 0x61U, 0x62U,
    0x64U, 0x68U, 0x70U, 0x83U, 0x85U, 0x86U, 0x89U, 0x8AU,
    0x8CU, 0x91U, 0x92U, 0x94U, 0x98U, 0xA1U, 0xA2U, 0xA4U,
    0xA8U, 0xB0U, 0xC1U, 0xC2U, 0xC4U, 0xC8U, 0xD0U, 0xE0U,
    0x1FU, 0x2FU, 0x37U, 0x3BU, 0x3DU, 0x3EU, 0x4FU, 0x57U,
};

uint64_t c_m61_mul(uint64_t a, uint64_t b) {
    unsigned __int128 prod = (unsigned __int128)(a % M61) * (unsigned __int128)(b % M61);
    uint64_t s = (uint64_t)(prod & M61) + (uint64_t)((prod >> 61) & M61) + (uint64_t)(prod >> 122);
    s = (s & M61) + (s >> 61);
    if (s >= M61) s -= M61;
    return s;
}

uint64_t c_m61_poly_hash(const uint64_t *words, size_t len, uint64_t seed) {
    uint64_t base = (seed % (M61 - 2ULL)) + 2ULL;
    uint64_t acc  = 1ULL;
    for (size_t i = 0; i < len; i++) {
        uint64_t wm = (words[i] & M61) + (words[i] >> 61);
        if (wm >= M61) wm -= M61;
        acc = c_m61_mul(acc, base) + wm;
        if (acc >= M61) acc -= M61;
    }
    return acc;
}

uint8_t c_belnap_and(uint8_t a, uint8_t b)       { return (uint8_t)(((a & 2U) & (b & 2U)) | ((a & 1U) | (b & 1U))); }
uint8_t c_belnap_or(uint8_t a, uint8_t b)        { return (uint8_t)(((a & 2U) | (b & 2U)) | ((a & 1U) & (b & 1U))); }
uint8_t c_belnap_not(uint8_t a)                  { return (uint8_t)(((a & 1U) << 1) | ((a & 2U) >> 1)); }
uint8_t c_belnap_merge(uint8_t a, uint8_t b)     { return (uint8_t)((a | b) & 3U); }
uint8_t c_belnap_consensus(uint8_t a, uint8_t b) { return (uint8_t)((a & b) & 3U); }

uint8_t c_secded_parity(uint64_t data64) {
    uint8_t p = 0;
    uint64_t tmp = data64;
    while (tmp) {
        p ^= HSIAO_COLS[__builtin_ctzll(tmp)];
        tmp &= (tmp - 1ULL);
    }
    return p;
}

uint8_t c_secded_decode(uint64_t cw_lo, uint8_t cw_hi, uint64_t *out_data64) {
    uint8_t syn = cw_hi ^ c_secded_parity(cw_lo);
    if (syn == 0) { *out_data64 = cw_lo; return 2; }
    if ((__builtin_popcount((unsigned)syn) & 1) == 1) {
        for (int i = 0; i < 64; i++) {
            if (HSIAO_COLS[i] == syn) { *out_data64 = cw_lo ^ (1ULL << i); return 1; }
        }
        if (__builtin_popcount((unsigned)syn) == 1) { *out_data64 = cw_lo; return 1; }
    }
    *out_data64 = 0;
    return 0;
}

uint8_t c_cubesphere_face(int64_t x, int64_t y, int64_t z) {
    uint64_t ax = (x < 0) ? (0ULL - (uint64_t)x) : (uint64_t)x;
    uint64_t ay = (y < 0) ? (0ULL - (uint64_t)y) : (uint64_t)y;
    uint64_t az = (z < 0) ? (0ULL - (uint64_t)z) : (uint64_t)z;
    if (ax >= ay && ax >= az) return (x >= 0) ? 0 : 1;
    if (ay >= ax && ay >= az) return (y >= 0) ? 2 : 3;
    return (z >= 0) ? 4 : 5;
}

void c_lattice_expand(const int64_t in_xyz[3], uint8_t tier, const int64_t res_xyz[3], int64_t out_xyz[3]) {
    int64_t m = MERSENNE_LADDER[tier % 7];
    for (int i = 0; i < 3; i++) {
        int64_t r = ((res_xyz[i] % m) + m) % m;
        out_xyz[i] = (int64_t)((uint64_t)in_xyz[i] * (uint64_t)m + (uint64_t)r); /* defined wraparound: no signed-overflow UB */
    }
}

void c_lattice_contract(const int64_t in_xyz[3], uint8_t tier, int64_t out_xyz[3], int64_t out_res[3]) {
    int64_t m = MERSENNE_LADDER[tier % 7];
    for (int i = 0; i < 3; i++) {
        int64_t q = in_xyz[i] / m;
        int64_t r = in_xyz[i] % m;
        if (r < 0) { r += m; q -= 1; } /* floor division; never forms in - r (overflows at INT64_MIN) */
        out_res[i] = r;
        out_xyz[i] = q;
    }
}
