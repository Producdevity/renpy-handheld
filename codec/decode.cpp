// Loaded with ctypes, so one build works with every Python and Ren'Py version.

#include <algorithm>
#include <cstddef>
#include <cstdint>

#include "astcenc.h"

// Decodes one mipmap level to straight-alpha RGBA. Returns 0, or an astcenc error code.
extern "C" __attribute__((visibility("default"))) int rastc_decode(const uint8_t *blocks, size_t length,
                                                                   unsigned block_w, unsigned block_h, unsigned w,
                                                                   unsigned h, uint8_t *rgba) {
    astcenc_config config;
    astcenc_context *ctx = nullptr;
    astcenc_error e = astcenc_config_init(ASTCENC_PRF_LDR, block_w, block_h, 1, ASTCENC_PRE_FASTEST,
                                          ASTCENC_FLG_DECOMPRESS_ONLY | ASTCENC_FLG_USE_DECODE_UNORM8, &config);
    if (e == ASTCENC_SUCCESS) e = astcenc_context_alloc(&config, 1, &ctx, nullptr);
    if (e != ASTCENC_SUCCESS) return int(e);

    void *slice = rgba;
    astcenc_image image{w, h, 1, ASTCENC_TYPE_U8, &slice};
    astcenc_swizzle swizzle{ASTCENC_SWZ_R, ASTCENC_SWZ_G, ASTCENC_SWZ_B, ASTCENC_SWZ_A};
    e = astcenc_decompress_image(ctx, blocks, length, &image, &swizzle, 0);
    astcenc_context_free(ctx);
    if (e != ASTCENC_SUCCESS) return int(e);

    for (size_t i = 0, n = size_t(w) * h * 4; i < n; i += 4) {
        unsigned a = rgba[i + 3];
        if (a == 0 || a == 255) continue;
        for (int c = 0; c < 3; c++) rgba[i + c] = uint8_t(std::min(255u, (rgba[i + c] * 255u + a / 2) / a));
    }
    return 0;
}
