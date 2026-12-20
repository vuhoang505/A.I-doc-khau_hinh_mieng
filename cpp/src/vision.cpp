#include "lipvision.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <new>
#include <numbers>

namespace {
constexpr double missing = std::numeric_limits<double>::quiet_NaN();
constexpr int side = 88;
struct Motion {
    double time = missing, ratio = 0, velocity = missing, prior_dt = 0;
    std::array<double, 8> shape{};
};

bool valid(const double* xy, int size) noexcept {
    return xy && std::all_of(xy, xy + size, [](double v) {
        return std::isfinite(v) && std::abs(v) < 100000;
    });
}

double dist(const double* a, const double* b) noexcept {
    return std::hypot(a[0] - b[0], a[1] - b[1]);
}

// Four means of landmarks 36:42, 42:48, 31:36 and 48:68 of the
// Auto-AVSR 256 px reference face. See THIRD_PARTY_NOTICES.md.
constexpr std::array<double, 8> reference = {
    102.073943057, 94.272303524, 156.361305416, 93.578156052,
    129.003737870, 135.903430286, 129.313373226, 157.822996349
};

double luminance(const uint8_t* pixel) noexcept {
    return 0.299 * pixel[0] + 0.587 * pixel[1] + 0.114 * pixel[2];
}
} // namespace

void* lv_motion_create() noexcept { return new (std::nothrow) Motion(); }

void lv_motion_free(void* state) noexcept { delete static_cast<Motion*>(state); }

void lv_motion_reset(void* state) noexcept {
    if (state) *static_cast<Motion*>(state) = Motion{};
}

int lv_measure(void* state, const double* p, double time_ms, LvMotion* out) noexcept {
    if (!state || !out || !valid(p, 16) || !std::isfinite(time_ms) || time_ms < 0) return -1;
    auto& prev = *static_cast<Motion*>(state);
    const double width = dist(p + 8, p + 10), opening = dist(p + 12, p + 14);
    const double eyes = dist(p, p + 2);
    if (width < 1 || eyes < 2) return -1;
    const double dx = (p[2] - p[0]) / eyes, dy = (p[3] - p[1]) / eyes;
    const double dt = (time_ms - prev.time) / 1000;
    const double ratio = opening / width;
    *out = {width, opening, ratio, missing, missing, missing,
            std::atan2(dy, dx) * 180.0 / std::numbers::pi};
    std::array<double, 8> shape{};
    double sum_sq = 0;
    for (int i = 0; i < 8; i += 2) {
        const double x = (p[i] - p[0]) / eyes, y = (p[i + 1] - p[1]) / eyes;
        shape[i] = dx * x + dy * y;
        shape[i + 1] = dx * y - dy * x;
        const double delta_x = shape[i] - prev.shape[i];
        const double delta_y = shape[i + 1] - prev.shape[i + 1];
        sum_sq += delta_x * delta_x + delta_y * delta_y;
    }
    if (dt >= 0.001 && dt <= 0.25) {
        out->velocity = (ratio - prev.ratio) / dt;
        if (std::isfinite(prev.velocity))
            out->acceleration = 2 * (out->velocity - prev.velocity) / (dt + prev.prior_dt);
        // RMS change of nose and mouth in eye-normalized coordinates (% interocular distance).
        out->jitter = 100.0 * std::sqrt(sum_sq / 2.0);
    }
    prev = {time_ms, ratio, out->velocity, dt, shape};
    return 0;
}

int lv_crop(const uint8_t* rgb, int width, int height, const double* p,
            uint8_t* gray, double* coverage) noexcept {
    if (!rgb || !gray || !coverage || !valid(p, 8) || width < 2 || height < 2 ||
        width > 8192 || height > 8192 || dist(p, p + 2) < 2) return -1;
    double sx = 0, sy = 0, tx = 0, ty = 0;
    for (int i = 0; i < 8; i += 2) {
        sx += p[i] / 4; sy += p[i + 1] / 4;
        tx += reference[i] / 4; ty += reference[i + 1] / 4;
    }
    double dot = 0, cross = 0, norm = 0;
    for (int i = 0; i < 8; i += 2) {
        const double x = p[i] - sx, y = p[i + 1] - sy;
        const double u = reference[i] - tx, v = reference[i + 1] - ty;
        dot += x * u + y * v;
        cross += x * v - y * u;
        norm += x * x + y * y;
    }
    // Invert the least-squares similarity transform around the mouth centre.
    const double denominator = dot * dot + cross * cross;
    if (denominator < 1e-8) return -1;
    const double a = norm * dot / denominator, b = norm * cross / denominator;
    if (a * a + b * b > 16384) return -1;
    int inside = 0;
    for (int row = 0; row < side; ++row) {
        const double dy = row - side / 2;
        double x = p[6] - a * side / 2 + b * dy;
        double y = p[7] + b * side / 2 + a * dy;
        for (int col = 0; col < side; ++col, x += a, y -= b) {
            auto& pixel = gray[row * side + col];
            if (x < 0 || x >= width - 1 || y < 0 || y >= height - 1) {
                pixel = 0;
                continue;
            }
            const int ix = static_cast<int>(x), iy = static_cast<int>(y);
            const auto* base = rgb + 3 * (iy * width + ix);
            const auto* next = base + 3 * width;
            const double fx = x - ix, fy = y - iy;
            const double upper = std::lerp(luminance(base), luminance(base + 3), fx);
            const double lower = std::lerp(luminance(next), luminance(next + 3), fx);
            pixel = static_cast<uint8_t>(std::lerp(upper, lower, fy) + 0.5);
            ++inside;
        }
    }
    *coverage = static_cast<double>(inside) / (side * side);
    return 0;
}

int lv_normalize(const uint8_t* gray, int frames, float* out) noexcept {
    if (!gray || !out || frames < 1 || frames > 500) return -1;
    for (int i = 0; i < frames * side * side; ++i)
        out[i] = (gray[i] / 255.0f - 0.421f) / 0.165f;
    return 0;
}
