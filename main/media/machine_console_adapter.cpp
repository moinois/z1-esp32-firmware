/** @file @brief Implements the synchronized target machine-console observer. */
#include "machine_console_adapter.hpp"

#include "core/protocol/protocol_constants.hpp"

#include "esp_timer.h"

#include <mutex>

namespace firmware::target {
namespace {

std::mutex history_mutex;
firmware::application::MachineConsoleHistory history;

std::uint64_t now_milliseconds() {
    return static_cast<std::uint64_t>(esp_timer_get_time() / 1000LL);
}

bool command_frame(const firmware::core::Frame& frame) {
    return frame.type == firmware::core::protocol::single_command ||
           frame.type == firmware::core::protocol::general_command;
}

bool textual_controller_response(const firmware::core::Frame& frame) {
    return frame.type == firmware::core::protocol::text_response ||
           frame.type == firmware::core::protocol::operation_success ||
           frame.type == firmware::core::protocol::operation_failure ||
           frame.type == firmware::core::protocol::console_message;
}

}  // namespace

void observe_host_machine_command(
    const firmware::application::HostIdentity& host,
    const firmware::core::Frame& frame, std::string_view peer_address) {
    if (!command_frame(frame)) return;
    const auto source =
        host.transport == firmware::application::HostTransport::usb
            ? firmware::application::MachineConsoleSource::usb
            : firmware::application::MachineConsoleSource::tcp;
    std::lock_guard<std::mutex> lock(history_mutex);
    history.observe(source,
                    firmware::application::MachineConsoleDirection::request,
                    host.slot, host.generation, peer_address, {}, frame,
                    now_milliseconds());
}

void observe_web_machine_command(const firmware::core::Frame& frame,
                                 std::string_view session_id,
                                 std::string_view peer_address) {
    if (!command_frame(frame)) return;
    std::lock_guard<std::mutex> lock(history_mutex);
    history.observe(firmware::application::MachineConsoleSource::web,
                    firmware::application::MachineConsoleDirection::request,
                    0U, 0U, peer_address, session_id, frame,
                    now_milliseconds());
}

void observe_web_machine_response(const firmware::core::Frame& frame,
                                  std::string_view session_id,
                                  std::string_view peer_address) {
    std::lock_guard<std::mutex> lock(history_mutex);
    history.observe(firmware::application::MachineConsoleSource::web,
                    firmware::application::MachineConsoleDirection::response,
                    0U, 0U, peer_address, session_id, frame,
                    now_milliseconds());
}

void observe_controller_machine_response(const firmware::core::Frame& frame) {
    if (!textual_controller_response(frame)) return;
    std::lock_guard<std::mutex> lock(history_mutex);
    history.observe(firmware::application::MachineConsoleSource::controller,
                    firmware::application::MachineConsoleDirection::response,
                    0U, 0U, {}, {}, frame, now_milliseconds());
}

std::vector<firmware::application::MachineConsoleEvent>
machine_console_events_after(std::uint64_t sequence) {
    std::lock_guard<std::mutex> lock(history_mutex);
    return history.events_after(sequence);
}

std::uint64_t latest_machine_console_sequence() {
    std::lock_guard<std::mutex> lock(history_mutex);
    return history.latest_sequence();
}

}  // namespace firmware::target
