/** @file @brief Declares bounded machine-command activity retained for the Web UI. */
#pragma once

#include "core/protocol/frame.hpp"

#include <cstddef>
#include <cstdint>
#include <deque>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace firmware::application {

inline constexpr std::size_t machine_console_capacity = 96U;
inline constexpr std::size_t machine_console_payload_limit = 160U;
// Status payloads use the complete controller frame budget rather than the
// shorter limit applied to arbitrary console text.
inline constexpr std::size_t machine_console_status_payload_limit =
    core::protocol::controller_maximum_frame_size -
    core::protocol::common_frame_overhead;
inline constexpr std::size_t machine_mdi_command_limit = 128U;

enum class MachineConsoleSource {
    tcp,
    usb,
    web,
    controller,
};

enum class MachineConsoleDirection {
    request,
    response,
};

struct MachineConsoleEvent {
    std::uint64_t sequence = 0U;
    std::uint64_t milliseconds = 0U;
    MachineConsoleSource source = MachineConsoleSource::web;
    MachineConsoleDirection direction = MachineConsoleDirection::request;
    std::uint8_t slot = 0U;
    std::uint32_t generation = 0U;
    std::string peer_address;
    std::string session_id;
    std::uint8_t frame_type = 0U;
    std::string text;
    bool truncated = false;
};

/** Retains a bounded, non-persistent chronology of textual command traffic. */
class MachineConsoleHistory {
public:
    void observe(MachineConsoleSource source, MachineConsoleDirection direction,
                 std::uint8_t slot, std::uint32_t generation,
                 std::string_view peer_address,
                 std::string_view session_id,
                 const core::Frame& frame,
                 std::uint64_t milliseconds);

    std::vector<MachineConsoleEvent> events_after(std::uint64_t sequence) const;
    std::uint64_t latest_sequence() const;
    std::size_t size() const;

private:
    std::deque<MachineConsoleEvent> events_;
    std::uint64_t next_sequence_ = 1U;
};

/** Route required to preserve the native command semantics of one Web command. */
enum class MachineConsoleCommandRoute {
    controller,
    local_status,
    local_diagnostic,
    local_version,
    unsupported_local,
};

struct MachineConsoleCommand {
    core::Frame frame;
    MachineConsoleCommandRoute route = MachineConsoleCommandRoute::controller;
};

/** Classifies and frames one bounded Web command without executing it. */
std::optional<MachineConsoleCommand> make_machine_console_command(
    std::string_view command);

}  // namespace firmware::application
