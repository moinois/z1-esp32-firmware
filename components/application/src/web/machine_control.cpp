/** @file @brief Implements strict browser-control command construction. */
#include "application/web/machine_control.hpp"

#include "application/controller/controller_command_frames.hpp"
#include "core/protocol/protocol_constants.hpp"

#include <array>
#include <string>

namespace firmware::application {
namespace {

constexpr std::array<std::string_view, 4U> allowed_axes{"X", "Y", "Z", "A"};
constexpr std::array<std::string_view, 5U> allowed_steps{
    "0.01", "0.1", "1", "5", "10"};

template <std::size_t Size>
bool contains(const std::array<std::string_view, Size>& values,
              std::string_view candidate) {
    for (const auto value : values) {
        if (value == candidate) return true;
    }
    return false;
}

core::Frame general_command(std::string_view command) {
    return {core::protocol::general_command,
            {command.begin(), command.end()}};
}

}  // namespace

std::optional<core::Frame> make_machine_jog_frame(
    std::string_view axis, std::int32_t direction, std::string_view step) {
    if (!contains(allowed_axes, axis) ||
        (direction != -1 && direction != 1) ||
        !contains(allowed_steps, step)) {
        return std::nullopt;
    }
    std::string command = "$J ";
    command.append(axis);
    if (direction < 0) command.push_back('-');
    command.append(step);
    return general_command(command);
}

core::Frame make_machine_emergency_stop_frame() {
    return general_command("M112");
}

core::Frame make_machine_unlock_frame() {
    return general_command("$X");
}

core::Frame make_machine_safe_z_frame() {
    return general_command("M496.6");
}

core::Frame make_machine_home_frame() {
    return general_command("$H");
}

core::Frame make_machine_reset_frame() {
    return controller_reset_command();
}

core::Frame make_machine_sleep_frame() {
    return general_command("sleep");
}

core::Frame make_machine_wake_frame() {
    // The controller's physical button wakes SLEEP by issuing its normal
    // controller reset, so the web control uses the same source-grounded path.
    return controller_reset_command();
}

bool machine_home_available(bool connected, std::string_view state,
                            bool transfer_active) {
    return connected && !transfer_active &&
           (state == "Idle" || state == "Alarm");
}

bool machine_reset_available(bool connected, bool transfer_active) {
    return connected && !transfer_active;
}

bool machine_sleep_available(bool connected, std::string_view state,
                             bool transfer_active) {
    return connected && !transfer_active && state == "Idle";
}

bool machine_wake_available(bool connected, std::string_view state,
                            bool transfer_active) {
    return connected && !transfer_active && state == "Sleep";
}

core::Frame make_machine_model_query_frame() {
    return general_command("model");
}

std::string_view machine_model_name(std::uint32_t identifier) {
    if (identifier == 3U) return "Makera Z1";
    if (identifier == 4U) return "Makera Z1 Pro";
    return {};
}

}  // namespace firmware::application
