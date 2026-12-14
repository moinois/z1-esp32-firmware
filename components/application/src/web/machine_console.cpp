/** @file @brief Implements bounded machine-command activity for the Web UI. */
#include "application/web/machine_console.hpp"

#include "core/protocol/protocol_constants.hpp"
#include "core/protocol/text.hpp"

#include <algorithm>
#include <cstdio>
#include <optional>
#include <string_view>

namespace firmware::application {
namespace {

std::string display_text(core::BytesView payload, bool& truncated,
                         std::size_t payload_limit) {
    const std::size_t retained =
        std::min(payload.size(), payload_limit);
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

bool starts_with(core::BytesView payload, std::string_view prefix) {
    return payload.size() >= prefix.size() &&
           std::equal(prefix.begin(), prefix.end(), payload.begin());
}

}  // namespace

void MachineConsoleHistory::observe(
    MachineConsoleSource source, MachineConsoleDirection direction,
    std::uint8_t slot, std::uint32_t generation, std::string_view peer_address,
    std::string_view session_id, const core::Frame& frame,
    std::uint64_t milliseconds) {
    bool truncated = false;
    const std::size_t payload_limit =
        frame.type == core::protocol::machine_status
            ? machine_console_status_payload_limit
            : machine_console_payload_limit;
    std::string text = display_text(frame.payload, truncated, payload_limit);
    events_.push_back({next_sequence_++, milliseconds, source, direction, slot,
                       generation, std::string(peer_address),
                       std::string(session_id), frame.type, std::move(text),
                       truncated});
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

std::optional<MachineConsoleCommand> make_machine_console_command(
    std::string_view command) {
    if (command.empty() || command.size() > machine_mdi_command_limit ||
        command.find('\0') != std::string_view::npos ||
        command.find('\r') != std::string_view::npos ||
        command.find('\n') != std::string_view::npos) {
        return std::nullopt;
    }
    core::Frame frame{core::protocol::general_command,
                      {command.begin(), command.end()}};
    if (frame.payload.front() == '?') {
        frame.type = core::protocol::single_command;
        return MachineConsoleCommand{std::move(frame),
                                     MachineConsoleCommandRoute::local_status};
    }

    if (starts_with(frame.payload, "play")) {
        return MachineConsoleCommand{
            std::move(frame), MachineConsoleCommandRoute::unsupported_local};
    }

    const auto match = core::recognize_command(frame.payload);
    if (match.kind == core::CommandKind::unknown || !match.accepted) {
        return MachineConsoleCommand{
            std::move(frame), MachineConsoleCommandRoute::controller};
    }
    if (match.kind == core::CommandKind::diagnose) {
        return MachineConsoleCommand{
            std::move(frame), MachineConsoleCommandRoute::local_diagnostic};
    }
    if (match.kind == core::CommandKind::version) {
        return MachineConsoleCommand{
            std::move(frame), MachineConsoleCommandRoute::local_version};
    }
    return MachineConsoleCommand{
        std::move(frame), MachineConsoleCommandRoute::unsupported_local};
}

}  // namespace firmware::application
