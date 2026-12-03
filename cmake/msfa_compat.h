// Force-included before upstream msfa's sources when they are compiled as the dx7
// test oracle (cmake/AdxDependencies.cmake). synth.h otherwise reaches `#warning
// Memory barrier is not enabled` on MSVC; the oracle is single-threaded, so the
// barrier is nothing.
#pragma once
#define SynthMemoryBarrier()

// On arm64 synth.h switches the operator kernel to its NEON intrinsics, which is not
// the scalar code the port copies (and is not bit-exact with it). Read synth.h once
// here with the ARM macros hidden, so its include guard keeps the oracle scalar on
// every platform; the system headers it and the kernels need come first, with the
// macros intact.
#if defined(__aarch64__) || defined(__ARM_NEON__)
#    include <math.h>
#    include <stdint.h>
#    include <stdlib.h>
#    include <string.h>
#    ifdef __APPLE__
#        include <libkern/OSAtomic.h>
#    endif
#    ifdef __cplusplus
#        include <cmath>
#        include <cstdint>
#        include <cstdlib>
#        include <cstring>
#    endif
#    if defined(__aarch64__)
#        define ADX_MSFA_HAD_AARCH64 1
#        undef __aarch64__
#    endif
#    if defined(__ARM_NEON__)
#        define ADX_MSFA_HAD_ARM_NEON 1
#        undef __ARM_NEON__
#    endif
#    include "synth.h"
#    ifdef ADX_MSFA_HAD_AARCH64
#        define __aarch64__ 1
#    endif
#    ifdef ADX_MSFA_HAD_ARM_NEON
#        define __ARM_NEON__ 1
#    endif
#endif
