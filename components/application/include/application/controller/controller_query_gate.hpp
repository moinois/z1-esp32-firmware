/** @file @brief Bounds periodic-query suppression during controller-transfer admission. */
#pragma once

#include <cstdint>

namespace firmware::application {

/// Result of evaluating the short transfer-admission query gate.
struct ControllerQueryGateResult {
    bool queries_allowed = false;
    bool admission_timeout = false;
};

/**
 * Keeps a queued transfer frame from being interleaved with its first reply
 * without allowing a failed or unavailable consumer to starve LPC queries.
 */
class ControllerQueryGate {
public:
    /// Ten 10 ms consumer cycles are the maximum admission-only window.
    static constexpr std::uint64_t admission_window_milliseconds = 100U;

    /// Evaluates whether periodic queries may be emitted at this monotonic time.
    ControllerQueryGateResult evaluate(bool transfer_active,
                                       bool transfer_frame_pending,
                                       std::uint64_t now_milliseconds);

private:
    std::uint64_t pending_since_milliseconds_ = 0U;
    bool pending_since_valid_ = false;
    bool timeout_reported_ = false;
};

}  // namespace firmware::application
