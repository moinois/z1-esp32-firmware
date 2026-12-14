/** @file @brief Provides low-cost communication-core and heap diagnostics. */
#pragma once

#include <cstdint>

namespace firmware::target {

struct RuntimeDiagnosticsSnapshot {
    bool communication_core_0_available = false;
    bool communication_core_1_available = false;
    std::uint32_t communication_core_0_busy_percent = 0U;
    std::uint32_t communication_core_1_busy_percent = 0U;
    std::uint32_t free_heap_bytes = 0U;
    std::uint32_t minimum_free_heap_bytes = 0U;
    std::uint32_t task_count = 0U;
    std::uint32_t sample_age_milliseconds = 0U;
    std::uint32_t sample_window_milliseconds = 0U;
};

/** Samples only the counters needed by the Diagnostics page. */
class RuntimeDiagnostics {
public:
    /// Returns a fresh low-cost sample and the latest stable values.
    RuntimeDiagnosticsSnapshot sample();

private:
    struct State;
    State* state_ = nullptr;
};

RuntimeDiagnostics& runtime_diagnostics();

}  // namespace firmware::target
