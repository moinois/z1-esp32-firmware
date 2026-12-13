/** @file @brief Declares the synchronized target machine-console observer. */
#pragma once

#include "application/runtime/ownership.hpp"
#include "application/web/machine_console.hpp"
#include "core/protocol/frame.hpp"

#include <cstdint>
#include <string_view>
#include <vector>

namespace firmware::target {

/** Observes one decoded host command before local routing or LPC forwarding. */
void observe_host_machine_command(
    const firmware::application::HostIdentity& host,
    const firmware::core::Frame& frame,
    std::string_view peer_address = {});

/** Observes one Web UI command after it has entered controller output capacity. */
void observe_web_machine_command(const firmware::core::Frame& frame,
                                 std::string_view session_id = {},
                                 std::string_view peer_address = {});

/** Observes a response generated locally for one identified Web UI session. */
void observe_web_machine_response(const firmware::core::Frame& frame,
                                  std::string_view session_id = {},
                                  std::string_view peer_address = {});

/** Observes one textual LPC response before it is broadcast to host clients. */
void observe_controller_machine_response(const firmware::core::Frame& frame);

/** Copies retained events newer than the supplied monotonically increasing ID. */
std::vector<firmware::application::MachineConsoleEvent>
machine_console_events_after(std::uint64_t sequence);

/** Returns the newest assigned event ID, including events already aged out. */
std::uint64_t latest_machine_console_sequence();

}  // namespace firmware::target
