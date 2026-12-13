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

}  // namespace firmware::application
