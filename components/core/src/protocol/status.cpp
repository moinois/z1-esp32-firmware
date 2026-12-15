/** @file @brief Implements bounded generation of the host-visible machine-status extension. */
#include "core/protocol/status.hpp"

#include "core/protocol/protocol_constants.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <cinttypes>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <optional>
#include <string>
#include <string_view>

namespace firmware::core {
namespace {

constexpr std::size_t maximum_machine_state_size = 31U;

std::optional<std::string_view> status_field(std::string_view status,
                                             std::string_view name) {
    std::string marker;
    marker.reserve(name.size() + 2U);
    marker.push_back('|');
    marker.append(name);
    marker.push_back(':');
    const std::size_t begin = status.find(marker);
    if (begin == std::string_view::npos) return std::nullopt;
    const std::size_t value_begin = begin + marker.size();
    const std::size_t end = status.find_first_of("|>", value_begin);
    if (end == std::string_view::npos) return std::nullopt;
    return status.substr(value_begin, end - value_begin);
}

std::optional<double> parse_number(std::string_view text) {
    if (text.empty()) return std::nullopt;
    const std::string bounded(text);
    char* end = nullptr;
    errno = 0;
    const double value = std::strtod(bounded.c_str(), &end);
    if (errno == ERANGE || !std::isfinite(value) ||
        end != bounded.c_str() + bounded.size()) {
        return std::nullopt;
    }
    return value;
}

std::optional<std::array<double, 4U>> parse_position(
    std::optional<std::string_view> text) {
    if (!text.has_value()) return std::nullopt;
    std::array<double, 4U> position{};
    std::size_t begin = 0U;
    for (std::size_t axis = 0U; axis < position.size(); ++axis) {
        const std::size_t end = text->find(',', begin);
        const std::size_t length = end == std::string_view::npos
                                       ? text->size() - begin
                                       : end - begin;
        const auto value = parse_number(text->substr(begin, length));
        if (!value.has_value()) return std::nullopt;
        position[axis] = *value;
        if (axis + 1U < position.size()) {
            if (end == std::string_view::npos) return std::nullopt;
            begin = end + 1U;
        }
    }
    return position;
}

std::optional<double> parse_csv_number(std::optional<std::string_view> text,
                                       std::size_t index) {
    if (!text.has_value()) return std::nullopt;
    std::size_t begin = 0U;
    for (std::size_t current = 0U; current <= index; ++current) {
        const std::size_t end = text->find(',', begin);
        const std::size_t length = end == std::string_view::npos
                                       ? text->size() - begin
                                       : end - begin;
        if (current == index) return parse_number(text->substr(begin, length));
        if (end == std::string_view::npos) return std::nullopt;
        begin = end + 1U;
    }
    return std::nullopt;
}

std::optional<std::string> parse_coordinate_system(
    std::optional<std::string_view> text) {
    if (!text.has_value() || text->empty()) return std::nullopt;
    std::uint32_t index = 0U;
    for (const char digit : *text) {
        if (digit < '0' || digit > '9') return std::nullopt;
        index = index * 10U + static_cast<std::uint32_t>(digit - '0');
    }
    if (index <= 5U) return "G" + std::to_string(54U + index);
    if (index <= 8U) return "G59." + std::to_string(index - 5U);
    return std::nullopt;
}

}  // namespace

ControllerStatus parse_controller_status(std::string_view status) {
    ControllerStatus parsed;
    const std::size_t opening = status.find('<');
    if (opening == std::string_view::npos) return parsed;
    const std::size_t closing = status.find('>', opening + 1U);
    if (closing == std::string_view::npos) return parsed;
    const std::size_t separator = status.find('|', opening + 1U);
    if (separator == std::string_view::npos || separator > closing) return parsed;
    const std::string_view frame =
        status.substr(opening, closing - opening + 1U);
    parsed.state = std::string(status.substr(
        opening + 1U,
        std::min(separator - opening - 1U, maximum_machine_state_size)));
    parsed.machine_position = parse_position(status_field(frame, "MPos"));
    parsed.work_position = parse_position(status_field(frame, "WPos"));
    parsed.coordinate_system =
        parse_coordinate_system(status_field(frame, "G"));
    // The controller's S field carries spindle and power temperatures after
    // the four spindle-status values: S:rpm,target,override,chip_clear,M,P.
    parsed.spindle_temperature = parse_csv_number(status_field(frame, "S"), 4U);
    parsed.power_temperature = parse_csv_number(status_field(frame, "S"), 5U);
    return parsed;
}

std::optional<std::string> extend_status(std::string_view status, const StatusExtension& extension) {
    if (status.empty() || status.front() != '<') {
        return std::nullopt;
    }
    const auto closing = status.find('>');
    if (closing == std::string_view::npos) {
        return std::nullopt;
    }

    char suffix[96];
    const int length = std::snprintf(
        suffix, sizeof(suffix), "|E:%u,%u,%u,%" PRIu32 ",%" PRIu32 "|OTA:%" PRIu32 ",%" PRIu32 ">\n",
        extension.transfer_active ? 1U : 0U, extension.record_requested ? 1U : 0U,
        extension.recording ? 1U : 0U, extension.sd_used_mib, extension.sd_total_mib,
        extension.update_phase, extension.update_progress);
    if (length < 0 || static_cast<std::size_t>(length) >= sizeof(suffix) ||
        closing + static_cast<std::size_t>(length) >
            protocol::controller_maximum_frame_size) {
        return std::nullopt;
    }

    std::string output(status.substr(0, closing));
    output.append(suffix, static_cast<std::size_t>(length));
    return output;
}

bool status_reports_running(std::string_view status) {
    return status.find("|P:") != std::string_view::npos;
}

}  // namespace firmware::core
