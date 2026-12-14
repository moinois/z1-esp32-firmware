/** @file @brief Implements frame encoding and delegation to the controller output queue. */
#include "application/controller/controller_frame_forwarder.hpp"

namespace firmware::application {

bool ControllerFrameForwarder::forward(const core::Frame& frame) {
    // Controller-bound frames use the alternate CRC for the firmware-update
    // family while retaining the common CRC for every other family.
    return queue_.enqueue(core::encode_controller_frame(frame));
}

std::optional<core::ByteVector> ControllerFrameForwarder::take_ready(
    std::uint64_t now_milliseconds) {
    return queue_.take_ready(now_milliseconds);
}

std::size_t ControllerFrameForwarder::pending() const {
    return queue_.pending();
}

bool ControllerFrameForwarder::full() const {
    return queue_.full();
}

}  // namespace firmware::application
