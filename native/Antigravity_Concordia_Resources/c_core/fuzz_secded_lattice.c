/* Differential/property fuzzer for the SECDED decoder and lattice functions.
 * Dev tool only (NOT part of the zero-float kernel build; it uses libc/sanitizers).
 *   deterministic: clang -O1 -g -I. -fsanitize=address,undefined -fno-sanitize-recover=all \
 *                  c_core/concordia_core.c c_core/fuzz_secded_lattice.c -o fuzz_det && ./fuzz_det [iters]
 *   libFuzzer:     clang ... -DLIBFUZZER -fsanitize=fuzzer,address,undefined ... -o fuzz_lf && ./fuzz_lf -max_total_time=20
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include "c_core/concordia_core.h"

static const int64_t LADDER[7] = {7, 31, 127, 8191, 131071, 524287, 2147483647};
#define REQUIRE(c) do { if (!(c)) { fprintf(stderr, "FUZZ FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); abort(); } } while (0)

static void check_secded(uint64_t d) {
    uint8_t p = c_secded_parity(d), tau;
    uint64_t out = 0;
    tau = c_secded_decode(d, p, &out);
    REQUIRE(tau == 2 && out == d);
    for (int i = 0; i < 72; i++) {                      /* every single-bit error heals */
        uint64_t lo = d; uint8_t hi = p;
        if (i < 64) lo ^= 1ULL << i; else hi ^= (uint8_t)(1U << (i - 64));
        tau = c_secded_decode(lo, hi, &out);
        REQUIRE(tau == 1 && out == d);
    }
    for (int i = 0; i < 72; i++) for (int j = i + 1; j < 72; j++) {   /* every double-bit error fails closed */
        uint64_t lo = d; uint8_t hi = p;
        if (i < 64) lo ^= 1ULL << i; else hi ^= (uint8_t)(1U << (i - 64));
        if (j < 64) lo ^= 1ULL << j; else hi ^= (uint8_t)(1U << (j - 64));
        tau = c_secded_decode(lo, hi, &out);
        REQUIRE(tau == 0);
    }
}

static void check_secded_arbitrary(uint64_t lo, uint8_t hi) {   /* any codeword: must not crash; tau in 0..2 */
    uint64_t out; uint8_t tau = c_secded_decode(lo, hi, &out);
    REQUIRE(tau <= 2);
    if (tau == 0) REQUIRE(out == 0);
}

static void check_lattice(const int64_t in[3], uint8_t tier, const int64_t res[3]) {
    int64_t m = LADDER[tier % 7], ex[3], co[3], cr[3];
    c_lattice_expand(in, tier, res, ex);
    c_lattice_contract(ex, tier, co, cr);
    for (int i = 0; i < 3; i++) {
        int64_t r = ((res[i] % m) + m) % m;
        REQUIRE(co[i] == in[i] && cr[i] == r && cr[i] >= 0 && cr[i] < m);
    }
    uint8_t f = c_cubesphere_face(ex[0], ex[1], ex[2]);
    REQUIRE(f <= 5);
}

static void check_extremes(void) {
    const int64_t ex[] = {INT64_MIN, INT64_MIN + 1, -1, 0, 1, INT64_MAX - 1, INT64_MAX};
    for (size_t a = 0; a < 7; a++) for (size_t b = 0; b < 7; b++) for (size_t c = 0; c < 7; c++) {
        uint8_t f = c_cubesphere_face(ex[a], ex[b], ex[c]); REQUIRE(f <= 5);
        for (uint8_t t = 0; t < 7; t++) {                      /* contract is total over all int64 */
            int64_t in[3] = {ex[a], ex[b], ex[c]}, o[3], r[3];
            c_lattice_contract(in, t, o, r);
            for (int i = 0; i < 3; i++) REQUIRE(r[i] >= 0 && r[i] < LADDER[t]);
        }
        for (uint8_t t = 0; t < 7; t++) {                      /* expand must be UB-free for ANY input (wraps) */
            int64_t in[3] = {ex[a], ex[b], ex[c]}, rs[3] = {ex[c], ex[a], ex[b]}, o[3];
            c_lattice_expand(in, t, rs, o);
        }
    }
}

typedef struct { const uint8_t *p; size_t n; } Rd;
static uint64_t rd64(Rd *r) { uint64_t v = 0; for (int i = 0; i < 8; i++) v = (v << 8) | (r->n ? (r->n--, *r->p++) : (uint8_t)(i * 37)); return v; }

static void one_input(const uint8_t *data, size_t n) {
    Rd r = {data, n};
    uint64_t a = rd64(&r), b = rd64(&r), c = rd64(&r), d = rd64(&r), e = rd64(&r), f = rd64(&r);
    check_secded_arbitrary(a, (uint8_t)b);
    if ((c & 0x3F) == 0) check_secded(a);                      /* exhaustive 72C2 only 1/64 of inputs */
    /* in-range lattice inputs: |in| * m must fit in int64 */
    uint8_t tier = (uint8_t)(d % 7);
    int64_t lim = INT64_MAX / LADDER[tier] - 1;
    int64_t in[3] = {(int64_t)(c % (uint64_t)lim) - lim / 2, (int64_t)(e % (uint64_t)lim) - lim / 2, (int64_t)(f % (uint64_t)lim) - lim / 2};
    int64_t rs[3] = {(int64_t)a, (int64_t)b, (int64_t)(a ^ b)};
    check_lattice(in, tier, rs);
    c_cubesphere_face((int64_t)a, (int64_t)b, (int64_t)c);
}

#ifdef LIBFUZZER
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t n) { static int once; if (!once) { once = 1; check_extremes(); } one_input(data, n); return 0; }
#else
int main(int argc, char **argv) {
    unsigned long iters = argc > 1 ? strtoul(argv[1], 0, 10) : 200000UL;
    uint64_t s = 0x9E3779B97F4A7C15ULL;
    check_extremes();
    for (unsigned long i = 0; i < iters; i++) {
        uint8_t buf[48];
        for (int k = 0; k < 48; k += 8) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; memcpy(buf + k, &s, 8); }
        one_input(buf, sizeof buf);
    }
    printf("FUZZ PASS: %lu iterations, extremes ok\n", iters);
    return 0;
}
#endif
