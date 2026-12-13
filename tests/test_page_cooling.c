// C17 | Orbitals.exe | SwitchRecomp NVN Vulkan | UE5, minor version unverified
#include "../runtime/nvn/vk/vk_page_cooling.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { N = 16385 };
static uint8_t hot[N + 1], streak[N + 1];
static uint64_t uploaded[N + 1];

static void check(uint64_t base, size_t n) {
    memset(hot, 1, sizeof hot);
    memset(streak, 3, sizeof streak);
    for (size_t i = 0; i <= N; ++i) uploaded[i] = i + 1;
    uint64_t above = 0;
    for (unsigned tick = 0; tick < VKM_COOL_PERIOD; ++tick) {
        uint64_t count = vkm_cool_pages(base, n, 187 + tick, hot, streak, uploaded, 1);
        assert(count <= (n / (VKM_COOL_PERIOD * VKM_COOL_GROUP) + 1) * VKM_COOL_GROUP);
        assert(!vkm_cool_pages(base, n, 187 + tick, hot, streak, uploaded, 1));
        above += count;
    }
    assert(above == n);
    for (size_t i = 0; i < n; ++i) assert(!hot[i] && !streak[i] && !uploaded[i]);
    assert(hot[n] == 1 && streak[n] == 3 && uploaded[n] == n + 1);

    for (size_t i = 0; i < n; ++i) {
        hot[i] = i % 2;
        streak[i] = 2;
        uploaded[i] = 999;
    }
    assert(vkm_cool_pages(base, n, 240, hot, streak, uploaded, 0) == n / 2);
    for (size_t i = 0; i < n; ++i) {
        assert(!hot[i]);
        assert(streak[i] == (i % 2 ? 0 : 2));
        assert(uploaded[i] == (i % 2 ? 0 : 999));
    }
}

int main(void) {
    const size_t lengths[] = {0, 1, 15, 16, 17, 1024, 3839, 3840, 3841, N};
    for (size_t i = 0; i < sizeof lengths / sizeof lengths[0]; ++i)
        for (unsigned pool = 0; pool < 39; ++pool)
            check(UINT64_C(0x101000000) + pool * UINT64_C(0x400000), lengths[i]);
    puts("390 Vulkan cooling cases passed");
    return 0;
}
