/** @file @brief Builds bounded controller commands for the browser control surface. */
#pragma once

#include "core/protocol/frame.hpp"

#include <cstdint>
#include <optional>
#include <string_view>

namespace firmware::application {

/** Builds one source-grounded point-jog command for an allowed axis and step. */
std::optional<core::Frame> make_machine_jog_frame(
    std::string_view axis, std::int32_t direction, std::string_view step);

/** Builds the controller's immediate M112 emergency-stop command. */
core::Frame make_machine_emergency_stop_frame();

/** Builds the controller's source-grounded $X alarm-unlock command. */
core::Frame make_machine_unlock_frame();

/** Builds the controller command that raises Z to its configured clearance. */
core::Frame make_machine_safe_z_frame();

/** Builds the controller-native homing command. */
core::Frame make_machine_home_frame();

/** Builds the line-feed-terminated controller reboot command. */
core::Frame make_machine_reset_frame();

/** Builds the controller shell command that enters its sleep state. */
core::Frame make_machine_sleep_frame();

/** Builds the controller reset command used to wake the sleeping controller. */
core::Frame make_machine_wake_frame();

/** Reports whether homing is safe to admit for the newest observed state. */
bool machine_home_available(bool connected, std::string_view state,
                            bool transfer_active);

/** Reports whether a controller reboot can be admitted. */
bool machine_reset_available(bool connected, bool transfer_active);

/** Reports whether entering sleep is safe for the newest observed state. */
bool machine_sleep_available(bool connected, std::string_view state,
                             bool transfer_active);

/** Reports whether waking the sleeping controller can be admitted. */
bool machine_wake_available(bool connected, std::string_view state,
                            bool transfer_active);

/** Builds the controller's read-only machine-model query. */
core::Frame make_machine_model_query_frame();

/** Maps source-grounded Z1-family model identifiers to user-facing names. */
std::string_view machine_model_name(std::uint32_t identifier);

}  // namespace firmware::application
