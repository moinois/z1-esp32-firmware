/** @file @brief Implements low-cost communication-core and heap diagnostics. */
#include "runtime_diagnostics.hpp"

#include "esp_heap_caps.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/idf_additions.h"
#include "freertos/task.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <limits>
#include <mutex>

namespace firmware::target {
namespace {

constexpr std::size_t communication_core_count = 2U;

struct RuntimeDiagnosticsState {
    std::mutex sample_mutex;
    bool has_sample = false;
    std::uint64_t previous_time_microseconds = 0U;
    std::array<std::uint32_t, communication_core_count> previous_idle_runtime{};
    RuntimeDiagnosticsSnapshot snapshot{};
};

std::uint32_t busy_percent(std::uint32_t current_idle,
                           std::uint32_t previous_idle,
                           std::uint64_t elapsed_microseconds) {
    if (elapsed_microseconds == 0U) return 0U;
    const std::uint32_t idle_delta = current_idle - previous_idle;
    const std::uint64_t idle_percent =
        (static_cast<std::uint64_t>(idle_delta) * 100U) /
        elapsed_microseconds;
    return static_cast<std::uint32_t>(
        idle_percent >= 100U ? 0U : 100U - idle_percent);
}

}  // namespace

struct RuntimeDiagnostics::State : RuntimeDiagnosticsState {};

RuntimeDiagnosticsSnapshot RuntimeDiagnostics::sample() {
    static State state;
    state_ = &state;
    const std::lock_guard<std::mutex> lock(state_->sample_mutex);
    const std::uint64_t now_microseconds =
        static_cast<std::uint64_t>(esp_timer_get_time());

    state_->snapshot.free_heap_bytes =
        static_cast<std::uint32_t>(esp_get_free_heap_size());
    state_->snapshot.minimum_free_heap_bytes =
        static_cast<std::uint32_t>(esp_get_minimum_free_heap_size());
    state_->snapshot.task_count =
        static_cast<std::uint32_t>(uxTaskGetNumberOfTasks());

#if CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS && !CONFIG_FREERTOS_SMP
    std::array<std::uint32_t, communication_core_count> idle_runtime{};
    idle_runtime[0] = static_cast<std::uint32_t>(
        ulTaskGetIdleRunTimeCounterForCore(0));
    idle_runtime[1] = static_cast<std::uint32_t>(
        ulTaskGetIdleRunTimeCounterForCore(1));
    if (state_->has_sample) {
        const std::uint64_t elapsed =
            now_microseconds - state_->previous_time_microseconds;
        state_->snapshot.communication_core_0_busy_percent = busy_percent(
            idle_runtime[0], state_->previous_idle_runtime[0], elapsed);
        state_->snapshot.communication_core_1_busy_percent = busy_percent(
            idle_runtime[1], state_->previous_idle_runtime[1], elapsed);
        state_->snapshot.sample_window_milliseconds =
            static_cast<std::uint32_t>(std::min<std::uint64_t>(
                elapsed / 1000U, std::numeric_limits<std::uint32_t>::max()));
        state_->snapshot.communication_core_0_available = true;
        state_->snapshot.communication_core_1_available = true;
    }
    state_->previous_idle_runtime = idle_runtime;
#endif

    state_->previous_time_microseconds = now_microseconds;
    state_->has_sample = true;
    state_->snapshot.sample_age_milliseconds = 0U;
    return state_->snapshot;
}

RuntimeDiagnostics& runtime_diagnostics() {
    static RuntimeDiagnostics diagnostics;
    return diagnostics;
}

}  // namespace firmware::target
