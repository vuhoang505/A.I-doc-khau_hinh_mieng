#include "lipvision.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstring>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <mfapi.h>
#include <mfidl.h>
#endif

int lv_abi() noexcept { return 1; }

int lv_threads() noexcept {
    return static_cast<int>(std::max(1U, std::thread::hardware_concurrency()));
}

unsigned lv_simd() noexcept {
#ifdef _WIN32
    return unsigned(IsProcessorFeaturePresent(10)) |
           (unsigned(IsProcessorFeaturePresent(39)) << 1) |
           (unsigned(IsProcessorFeaturePresent(40)) << 2);
#else
    return 0;
#endif
}

int lv_cameras(wchar_t* names, int count, int stride) noexcept {
    if (!names || count < 1 || count > 64 || stride < 2 || stride > 1024) return -1;
#ifdef _WIN32
    // Enumeration only. MFActivate::ActivateObject is never called here.
    const auto com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    if (FAILED(com) && com != RPC_E_CHANGED_MODE) return -1;
    int written = -1;
    if (SUCCEEDED(MFStartup(MF_VERSION, MFSTARTUP_LITE))) {
        IMFAttributes* attributes = nullptr;
        if (SUCCEEDED(MFCreateAttributes(&attributes, 1))) {
            IMFActivate** devices = nullptr;
            UINT32 total = 0;
            if (SUCCEEDED(attributes->SetGUID(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE,
                                               MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_GUID)) &&
                SUCCEEDED(MFEnumDeviceSources(attributes, &devices, &total))) {
                written = 0;
                for (UINT32 i = 0; i < total; ++i) {
                    if (written < count) {
                        auto* name = names + written * stride;
                        name[0] = L'\0';
                        if (FAILED(devices[i]->GetString(MF_DEVSOURCE_ATTRIBUTE_FRIENDLY_NAME,
                                                          name, static_cast<UINT32>(stride), nullptr)))
                            name[0] = L'\0';
                        ++written;
                    }
                    devices[i]->Release();
                }
                CoTaskMemFree(devices);
            }
            attributes->Release();
        }
        MFShutdown();
    }
    if (SUCCEEDED(com)) CoUninitialize();
    return written;
#else
    return -1;
#endif
}

namespace {
using namespace std::chrono_literals;
struct Slot {
    LvFrame frame{};
    std::unique_ptr<uint8_t[]> data;
    int bytes = 0;
};

struct Queue {
    explicit Queue(int length, int maximum) : slots(length), limit(maximum) {
        for (auto& slot : slots) slot.data.reset(new uint8_t[maximum]);
    }
    std::vector<Slot> slots;
    const int limit;
    std::size_t first = 0, count = 0;
    uint64_t dropped = 0;
    bool closed = false;
    std::mutex mutex;
    std::condition_variable changed;
};
} // namespace

void* lv_queue_create(int slots, int max_bytes) noexcept {
    if (slots < 1 || slots > 32 || max_bytes < 3 ||
        int64_t(slots) * max_bytes > 128 * 1024 * 1024) return nullptr;
    try { return new Queue(slots, max_bytes); } catch (...) { return nullptr; }
}

void lv_queue_free(void* handle) noexcept { delete static_cast<Queue*>(handle); }

void lv_queue_close(void* handle) noexcept {
    if (!handle) return;
    auto& q = *static_cast<Queue*>(handle);
    {
        std::lock_guard guard(q.mutex);
        q.closed = true;
    }
    q.changed.notify_all();
}

int lv_push(void* handle, const uint8_t* src, int bytes, const LvFrame* frame, int drop) noexcept {
    if (!handle || !src || !frame || frame->width < 1 || frame->height < 1 ||
        frame->width > 8192 || frame->height > 8192 ||
        bytes != frame->width * frame->height * 3 ||
        !std::isfinite(frame->media_ms) || !std::isfinite(frame->acquired_s)) return -2;
    auto& q = *static_cast<Queue*>(handle);
    if (bytes > q.limit) return -2;
    try {
        std::unique_lock lock(q.mutex);
        if (!drop && !q.changed.wait_for(lock, 30ms, [&] { return q.closed || q.count < q.slots.size(); }))
            return 0;
        if (q.closed) return -1;
        const bool full = q.count == q.slots.size();
        if (full) {
            q.first = (q.first + 1) % q.slots.size();
            --q.count;
            ++q.dropped;
        }
        Slot& slot = q.slots[(q.first + q.count) % q.slots.size()];
        std::memcpy(slot.data.get(), src, bytes);
        slot.frame = *frame;
        slot.bytes = bytes;
        ++q.count;
        lock.unlock();
        q.changed.notify_all();
        return full ? 2 : 1;
    } catch (...) { return -2; }
}

int lv_pop(void* handle, uint8_t* dst, int capacity, LvFrame* frame) noexcept {
    if (!handle || !dst || !frame) return -2;
    auto& q = *static_cast<Queue*>(handle);
    try {
        std::unique_lock lock(q.mutex);
        if (!q.changed.wait_for(lock, 30ms, [&] { return q.closed || q.count > 0; })) return 0;
        if (!q.count) return -1;
        const Slot& slot = q.slots[q.first];
        if (capacity < slot.bytes) return -2;
        std::memcpy(dst, slot.data.get(), slot.bytes);
        *frame = slot.frame;
        q.first = (q.first + 1) % q.slots.size();
        --q.count;
        lock.unlock();
        q.changed.notify_all();
        return 1;
    } catch (...) { return -2; }
}

int lv_queue_stats(void* handle, uint64_t* dropped) noexcept {
    if (!handle || !dropped) return -2;
    auto& q = *static_cast<Queue*>(handle);
    std::lock_guard guard(q.mutex);
    *dropped = q.dropped;
    return static_cast<int>(q.count);
}
