/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <stdint.h>
#ifdef OS3K_TEST_LIBM
#include <math.h>
#include <errno.h>
#endif

/* Volatile operands force GCC to emit the runtime calls under test. */
static volatile uint32_t a = 0xfedcba98, b = 0x12345678;
static volatile int32_t c = -101, d = 9;
static volatile uint64_t wide = UINT64_C(0xfedcba9876543210), divisor = 0x123456789ULL;
static volatile unsigned shift = 37;
static volatile float f = 1.5f, g = 0.25f;
static volatile double x = -3.5, y = 0.125;
static volatile uint32_t nan_bits = 0x7fc00000;

int runtime_smoke(void)
{
    if (a * b != 0x35068740 || a / b != 14 || a % b != 0x8)
        return 1;
    if (c / d != -11 || c % d != -2)
        return 2;
    if (wide * divisor != UINT64_C(0xcccccccce1833a90) ||
        wide / divisor != UINT64_C(0xe0000000) || wide % divisor != 0x96543210)
        return 3;
    if (wide << shift != UINT64_C(0xca86420000000000) ||
        wide >> shift != 0x7f6e5d4 || (int64_t)wide >> shift != -0x91a2c)
        return 4;
    if (f + g != 1.75f || f - g != 1.25f || f * g != 0.375f || f / g != 6.0f)
        return 5;
    if (x + y != -3.375 || x - y != -3.625 || x * y != -0.4375 || x / y != -28)
        return 6;
    if ((int)x != -3 || (unsigned long long)f != 1 || (float)c != -101.0f ||
        (double)b != 305419896.0 || (double)g != y * 2 || (float)x != -3.5f)
        return 7;
    float nan = ((union { uint32_t bits; float value; }){.bits = nan_bits}).value;
    if (nan == f || nan < f || nan > f || nan <= f || nan >= f || !(nan != f))
        return 8;
    /* Regressions fixed by the 2023 and 2025 upstream m68k backports.
     * Inspect bits so comparisons cannot hide a wrong NaN or zero sign. */
    volatile union { uint32_t bits; float f; } infinity={.bits=0x7f800000};
    union { uint64_t bits; double d; } widened={.d=infinity.f};
    if (widened.bits!=UINT64_C(0x7ff0000000000000)) return 18;
    volatile union { uint32_t bits; float f; } largest={.bits=0x7f7fffff};
    union { uint32_t bits; float f; } overflow={.f=largest.f+largest.f};
    if (overflow.bits!=0x7f800000) return 19;
    volatile union { uint64_t bits; double d; } tiny={.bits=UINT64_C(0x8000000000000001)};
    volatile double zero=0;
    union { uint64_t bits; double d; } subnormal={.d=zero+tiny.d};
    if (subnormal.bits!=tiny.bits) return 20;
    volatile double negative_tiny=-1e-300, huge=1e300;
    union { uint64_t bits; double d; } underflow={.d=negative_tiny/huge};
    if (underflow.bits!=UINT64_C(0x8000000000000000)) return 21;
#if defined(OS3K_TEST_LIBGCC) && __SIZEOF_LONG_DOUBLE__ > 8
    /* Exercise the corrected extended significand and integer shift paths. */
    volatile long double extended=3.75L, negative_extended=-3.75L;
    if ((int)extended!=3 || (int)negative_extended!=-3) return 22;
    volatile double ordinary=1.5;
    volatile long double expanded=ordinary;
    if ((double)expanded!=ordinary || (float)expanded!=1.5f) return 23;
    volatile long double expanded_tiny=tiny.d;
    union { uint64_t bits; double d; } narrowed_tiny={.d=expanded_tiny};
    if (narrowed_tiny.bits!=tiny.bits) return 24;
    volatile long double expanded_infinity=infinity.f;
    union { uint64_t bits; double d; } narrowed_infinity={.d=expanded_infinity};
    if (narrowed_infinity.bits!=UINT64_C(0x7ff0000000000000)) return 25;
#endif
#ifdef OS3K_TEST_LIBM
    volatile double z=0.5, four=4.0, two=2.0;
    volatile float zf=0.5f, fourf=4.0f;
    double sn=sin(z), cs=cos(z), lg=log(two), pw=pow(two,four);
    if (sn<0.4794255385 || sn>0.4794255387 || cs<0.8775825618 || cs>0.8775825620)
        return 9;
    if (lg<0.6931471805 || lg>0.6931471807 || pw!=16.0 || sqrt(four)!=2.0)
        return 10;
    if (sinf(zf)<0.47942f || sinf(zf)>0.47943f || sqrtf(fourf)!=2.0f)
        return 11;
    volatile double negative=-1.0;
    double invalid=sqrt(negative);
    if (!isnan(invalid)) return 12;
    errno=23;
    if (errno!=23) return 13;
    volatile double half=0.5, neg_half=-0.5;
    double gamma_log=lgamma(neg_half);
    if (gamma_log<1.2655121233 || gamma_log>1.2655121237 || signgam!=-1) return 14;
    gamma_log=lgamma(half);
    if (gamma_log<0.5723649428 || gamma_log>0.5723649431 || signgam!=1) return 15;
    volatile float nh=-0.5f;
    float gamma_float=lgammaf(nh);
    if (gamma_float<1.26550f || gamma_float>1.26553f || signgam!=-1) return 16;
    int local_sign=0;
    signgam=7;
    gamma_log=lgamma_r(neg_half,&local_sign);
    if (gamma_log<1.2655121233 || gamma_log>1.2655121237 || local_sign!=-1 || signgam!=7) return 17;
#endif
    return 0;
}
