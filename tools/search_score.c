/* Exact integer scorer for the original section-order search.
 * Host code only. ELF interpretation, PRNG, proposals, acceptance and ld checks
 * stay in Python. Scratch buffers are allocated once by the Python caller. */
#include <stdint.h>
#include <string.h>

int64_t os3k_search_score(const int32_t *order, int32_t n,
    const int64_t *strides, int64_t origin, int64_t *bases,
    const int64_t *calls, int32_t ncalls, int32_t *counts,
    const uint8_t *protected_slots, int32_t nslots,
    const int64_t *hard, int32_t nhard, int64_t constant)
{
    int64_t cursor = origin;
    for (int32_t i=0; i<n; ++i) {
        int32_t key = order[i];
        bases[key] = cursor;
        cursor += strides[key];
    }
    memset(counts, 0, (size_t)nslots * sizeof(*counts));
    int64_t far_count=0, retained=0, bad=0;
    for (int32_t i=0; i<ncalls; ++i) {
        const int64_t *c = calls + 5*i;
        int64_t distance = bases[c[1]]+c[3]-bases[c[0]]-c[2];
        if (distance < -32256 || distance > 32255) {
            ++far_count;
            ++counts[c[4]];
        }
    }
    for (int32_t i=0; i<nslots; ++i)
        retained += counts[i] != 0 && !protected_slots[i];
    for (int32_t i=0; i<nhard; ++i) {
        const int64_t *h = hard + 4*i;
        int64_t distance = bases[h[1]]+h[3]-bases[h[0]]-h[2];
        bad += distance < -32256 || distance > 32255;
    }
    return constant + 2*far_count + 24*retained + 100000*bad;
}

/* Lexicographic hard-range, retained GOT-slot, then code-byte ranking. */
int64_t os3k_ram_score(const int32_t *order, int32_t n,
    const int64_t *strides, int64_t origin, int64_t *bases,
    const int64_t *calls, int32_t ncalls, int32_t *counts,
    const uint8_t *protected_slots, int32_t nslots,
    const int64_t *hard, int32_t nhard, int64_t constant)
{
    (void)constant;
    int64_t cursor=origin;
    for (int32_t i=0;i<n;++i) { bases[order[i]]=cursor; cursor+=strides[order[i]]; }
    memset(counts,0,(size_t)nslots*sizeof(*counts));
    int64_t far=0,retained=0,bad=0;
    for (int32_t i=0;i<ncalls;++i) {
        const int64_t *c=calls+5*i;
        int64_t d=bases[c[1]]+c[3]-bases[c[0]]-c[2];
        if (d < -32256 || d > 32255) { ++far; ++counts[c[4]]; }
    }
    for (int32_t i=0;i<nslots;++i) retained+=counts[i] && !protected_slots[i];
    for (int32_t i=0;i<nhard;++i) {
        const int64_t *h=hard+4*i;
        int64_t d=bases[h[1]]+h[3]-bases[h[0]]-h[2];
        bad+=d < -32256 || d > 32255;
    }
    int64_t slot_weight=2*(int64_t)ncalls+1;
    int64_t hard_weight=((int64_t)nslots+1)*slot_weight;
    return hard_weight*bad+slot_weight*retained+2*far;
}
