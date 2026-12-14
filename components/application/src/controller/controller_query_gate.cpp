/** @file @brief Implements bounded controller-transfer admission suppression. */
#include "application/controller/controller_query_gate.hpp"

namespace firmware::application {

ControllerQueryGateResult ControllerQueryGate::evaluate(
    bool transfer_active, bool transfer_frame_pending,
    std::uint64_t now_milliseconds) {
    if (!transfer_frame_pending) {
        pending_since_valid_ = false;
        timeout_reported_ = false;
        return { !transfer_active, false };
    }

    if (!pending_since_valid_) {
        pending_since_milliseconds_ = now_milliseconds;
        pending_since_valid_ = true;
    }

    const bool admission_expired =
        now_milliseconds - pending_since_milliseconds_ >=
        admission_window_milliseconds;
    const bool admission_timeout = admission_expired && !timeout_reported_;
    if (admission_timeout) timeout_reported_ = true;

    return { !transfer_active && admission_expired, admission_timeout };
}

}  // namespace firmware::application
