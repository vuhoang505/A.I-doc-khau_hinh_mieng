#pragma once
#include <cstdint>

#if defined(_WIN32)
#define LV_API extern "C" __declspec(dllexport)
#else
#define LV_API extern "C" __attribute__((visibility("default")))
#endif

// All buffers are borrowed only for the duration of a call. No exceptions cross this ABI.
struct LvFrame {
    int32_t width, height;
    double media_ms, acquired_s;
};

struct LvMotion {
    double width, opening, ratio, velocity, acceleration, jitter, roll;
};

LV_API int lv_abi() noexcept;
LV_API int lv_threads() noexcept;
LV_API unsigned lv_simd() noexcept;
LV_API int lv_cameras(wchar_t* names, int count, int stride) noexcept;

LV_API void* lv_queue_create(int slots, int max_bytes) noexcept;
LV_API void lv_queue_free(void* queue) noexcept;
LV_API void lv_queue_close(void* queue) noexcept;
// Push returns 1 on success, 2 if it replaced the oldest, 0 on timeout,
// -1 on shutdown, -2 for invalid arguments. Pop drains queued frames after close.
LV_API int lv_push(void* queue, const uint8_t* src, int bytes, const LvFrame* frame, int drop) noexcept;
LV_API int lv_pop(void* queue, uint8_t* dst, int capacity, LvFrame* frame) noexcept;
LV_API int lv_queue_stats(void* queue, uint64_t* dropped) noexcept;

LV_API void* lv_motion_create() noexcept;
LV_API void lv_motion_free(void* state) noexcept;
LV_API void lv_motion_reset(void* state) noexcept;
// xy is eight (x,y) pairs: two eyes, nose, mouth centre, two lip corners,
// upper and lower inner lip. Null derivatives use NaN until enough samples exist.
LV_API int lv_measure(void* state, const double* xy, double time_ms, LvMotion* out) noexcept;
// Transform smoothed anchors to the Auto-AVSR reference and sample a central 88x88 patch.
LV_API int lv_crop(const uint8_t* rgb, int width, int height, const double* anchors,
                   uint8_t* gray, double* coverage) noexcept;
LV_API int lv_normalize(const uint8_t* gray, int frames, float* out) noexcept;
