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
                 const core::Frame& frame,
                 std::uint64_t milliseconds);

    std::vector<MachineConsoleEvent> events_after(std::uint64_t sequence) const;
    std::uint64_t latest_sequence() const;
    std::size_t size() const;

private:
    std::deque<MachineConsoleEvent> events_;
    std::uint64_t next_sequence_ = 1U;
};

/** Builds one controller-native general-command frame from one bounded MDI line. */
std::optional<core::Frame> make_machine_mdi_frame(std::string_view command);

}  // namespace firmware::application
