/** @file @brief Implements bounded machine-command activity for the Web UI. */
#include "application/web/machine_console.hpp"

#include "core/protocol/protocol_constants.hpp"

#include <algorithm>
#include <cstdio>
#include <optional>
#include <string_view>

namespace firmware::application {
namespace {

std::string display_text(core::BytesView payload, bool& truncated) {
    const std::size_t retained =
        std::min(payload.size(), machine_console_payload_limit);
    truncated = retained < payload.size();
    std::string output;
    output.reserve(retained);
    for (std::size_t index = 0U; index < retained; ++index) {
        const std::uint8_t value = payload[index];
        if (value == '\n' || value == '\r' || value == '\t' ||
            (value >= 0x20U && value <= 0x7eU)) {
            output.push_back(static_cast<char>(value));
            continue;
        }
        char escaped[5]{};
        std::snprintf(escaped, sizeof(escaped), "\\x%02X",
                      static_cast<unsigned>(value));
        output.append(escaped);
    }
    return output;
}

}  // namespace

void MachineConsoleHistory::observe(
    MachineConsoleSource source, MachineConsoleDirection direction,
    std::uint8_t slot, std::uint32_t generation, std::string_view peer_address,
    const core::Frame& frame, std::uint64_t milliseconds) {
    bool truncated = false;
    std::string text = display_text(frame.payload, truncated);
    events_.push_back({next_sequence_++, milliseconds, source, direction, slot,
                       generation, std::string(peer_address), frame.type,
                       std::move(text), truncated});
    if (events_.size() > machine_console_capacity) events_.pop_front();
}

std::vector<MachineConsoleEvent> MachineConsoleHistory::events_after(
    std::uint64_t sequence) const {
    std::vector<MachineConsoleEvent> result;
    for (const auto& event : events_) {
        if (event.sequence > sequence) result.push_back(event);
    }
    return result;
}

std::uint64_t MachineConsoleHistory::latest_sequence() const {
    return next_sequence_ - 1U;
}

std::size_t MachineConsoleHistory::size() const { return events_.size(); }

std::optional<core::Frame> make_machine_mdi_frame(std::string_view command) {
    if (command.empty() || command.size() > machine_mdi_command_limit ||
        command.find('\0') != std::string_view::npos ||
        command.find('\r') != std::string_view::npos ||
        command.find('\n') != std::string_view::npos) {
        return std::nullopt;
    }
    return core::Frame{core::protocol::general_command,
                       {command.begin(), command.end()}};
}

}  // namespace firmware::application
