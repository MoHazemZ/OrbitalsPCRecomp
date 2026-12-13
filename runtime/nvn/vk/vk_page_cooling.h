// C17 | Orbitals.exe | SwitchRecomp NVN Vulkan | UE5, minor version unverified
#pragma once
#include <stdint.h>

// Cool each group once per period. Keep 16 adjacent pages together to avoid
// fragmenting VirtualProtect calls. Fold the pool base so aligned pools do
// not all cool their first group together. No persistent cursor to invalidate
// when pools are destroyed, compacted or added mid-period.
enum { VKM_COOL_PERIOD = 240, VKM_COOL_GROUP = 16 };

static inline uint64_t vkm_cool_pages(uint64_t base, uint64_t count, uint64_t frame,
                                      uint8_t *hot, uint8_t *streak, uint64_t *uploaded,
                                      int stagger) {
    uint64_t cooled = 0;
    const uint64_t seed = ((base >> 12) * UINT64_C(0x9e3779b97f4a7c15)) >> 32;
    uint64_t phase = (frame % VKM_COOL_PERIOD + seed) % VKM_COOL_PERIOD;
    const uint64_t first = stagger ? phase * VKM_COOL_GROUP : 0;
    const uint64_t stride = VKM_COOL_GROUP * (stagger ? VKM_COOL_PERIOD : 1);
    for (uint64_t i = first; i < count; i += stride) {
        const uint64_t end = count - i < VKM_COOL_GROUP ? count : i + VKM_COOL_GROUP;
        for (uint64_t pg = i; pg < end; ++pg) {
            if (!hot[pg]) continue;
            hot[pg] = 0;
            uploaded[pg] = 0;  // force a fresh copy and protection at the next use
            streak[pg] = 0;
            ++cooled;
        }
    }
    return cooled;
}
