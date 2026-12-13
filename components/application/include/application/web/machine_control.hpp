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

/** Builds the controller's read-only machine-model query. */
core::Frame make_machine_model_query_frame();

/** Maps source-grounded Z1-family model identifiers to user-facing names. */
std::string_view machine_model_name(std::uint32_t identifier);

}  // namespace firmware::application
