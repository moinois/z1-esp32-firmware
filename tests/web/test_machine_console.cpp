// Verifies bounded cross-transport machine-console history and MDI framing.
#include "test.hpp"

#include "application/web/machine_console.hpp"
#include "core/protocol/protocol_constants.hpp"

#include <string>

namespace {

std::string text(const firmware::core::ByteVector& bytes) {
    return {bytes.begin(), bytes.end()};
}

}  // namespace

TEST_CASE(machine_console_retains_commands_before_routing_and_filters_by_sequence) {
    firmware::application::MachineConsoleHistory history;
    history.observe(firmware::application::MachineConsoleSource::tcp,
                    firmware::application::MachineConsoleDirection::request,
                    2U, 17U, "192.168.8.25", {},
                    {firmware::core::protocol::single_command, {'?'}}, 10U);
    history.observe(firmware::application::MachineConsoleSource::controller,
                    firmware::application::MachineConsoleDirection::response,
                    0U, 0U, {}, {}, {firmware::core::protocol::console_message,
                         {'o', 'k', '\n'}}, 11U);

    const auto all = history.events_after(0U);
    REQUIRE_EQ(all.size(), 2U);
    REQUIRE_EQ(all[0].sequence, 1U);
    REQUIRE_EQ(all[0].slot, 2U);
    REQUIRE_EQ(all[0].generation, 17U);
    REQUIRE_EQ(all[0].peer_address, std::string("192.168.8.25"));
    REQUIRE_EQ(all[0].text, std::string("?"));
    REQUIRE_EQ(all[1].sequence, 2U);
    REQUIRE_EQ(all[1].text, std::string("ok\n"));
    REQUIRE_EQ(history.events_after(1U).size(), 1U);
    REQUIRE_EQ(history.events_after(2U).size(), 0U);
}

TEST_CASE(machine_console_is_bounded_and_escapes_binary_payload_bytes) {
    firmware::application::MachineConsoleHistory history;
    for (std::size_t index = 0U;
         index < firmware::application::machine_console_capacity + 3U; ++index) {
        history.observe(firmware::application::MachineConsoleSource::usb,
                        firmware::application::MachineConsoleDirection::request,
                        0U, 0U, {}, {}, {firmware::core::protocol::general_command,
                             {0x00U, 0x1fU, 'A'}}, index);
    }

    const auto events = history.events_after(0U);
    REQUIRE_EQ(events.size(), firmware::application::machine_console_capacity);
    REQUIRE_EQ(events.front().sequence, 4U);
    REQUIRE_EQ(events.back().text, std::string("\\x00\\x1FA"));
}

TEST_CASE(machine_console_truncates_retained_text_without_unbounded_growth) {
    firmware::application::MachineConsoleHistory history;
    const std::string long_command(
        firmware::application::machine_console_payload_limit + 5U, 'G');
    history.observe(
        firmware::application::MachineConsoleSource::web,
        firmware::application::MachineConsoleDirection::request, 0U, 0U, {},
        "web-session-1",
        {firmware::core::protocol::general_command,
         {long_command.begin(), long_command.end()}},
        1U);

    const auto event = history.events_after(0U).front();
    REQUIRE(event.truncated);
    REQUIRE_EQ(event.session_id, std::string("web-session-1"));
    REQUIRE_EQ(event.text.size(),
               firmware::application::machine_console_payload_limit);
}

TEST_CASE(machine_console_retains_complete_machine_status_payloads) {
    firmware::application::MachineConsoleHistory history;
    const std::string status(
        firmware::application::machine_console_payload_limit + 5U, 'S');
    history.observe(
        firmware::application::MachineConsoleSource::controller,
        firmware::application::MachineConsoleDirection::response, 0U, 0U, {},
        {}, {firmware::core::protocol::machine_status,
             {status.begin(), status.end()}},
        1U);

    const auto event = history.events_after(0U).front();
    REQUIRE(!event.truncated);
    REQUIRE_EQ(event.text.size(), status.size());
}

TEST_CASE(machine_console_commands_preserve_controller_and_status_protocols) {
    const auto gcode =
        firmware::application::make_machine_console_command("G0 X10");
    REQUIRE(gcode.has_value());
    REQUIRE_EQ(gcode->frame.type, firmware::core::protocol::general_command);
    REQUIRE_EQ(text(gcode->frame.payload), std::string("G0 X10"));
    REQUIRE_EQ(gcode->route,
               firmware::application::MachineConsoleCommandRoute::controller);

    const auto status =
        firmware::application::make_machine_console_command("?");
    REQUIRE(status.has_value());
    REQUIRE_EQ(status->frame.type, firmware::core::protocol::single_command);
    REQUIRE_EQ(status->route,
               firmware::application::MachineConsoleCommandRoute::local_status);
}

TEST_CASE(machine_console_commands_identify_supported_local_responses) {
    const auto version =
        firmware::application::make_machine_console_command("version");
    const auto diagnostic =
        firmware::application::make_machine_console_command("diagnose");
    const auto filesystem =
        firmware::application::make_machine_console_command("ls /sd");
    const auto playback =
        firmware::application::make_machine_console_command("play /sd/test.nc");
    REQUIRE(version.has_value());
    REQUIRE(diagnostic.has_value());
    REQUIRE(filesystem.has_value());
    REQUIRE(playback.has_value());
    REQUIRE_EQ(version->route,
               firmware::application::MachineConsoleCommandRoute::local_version);
    REQUIRE_EQ(diagnostic->route,
               firmware::application::MachineConsoleCommandRoute::local_diagnostic);
    REQUIRE_EQ(filesystem->route,
               firmware::application::MachineConsoleCommandRoute::unsupported_local);
    REQUIRE_EQ(playback->route,
               firmware::application::MachineConsoleCommandRoute::unsupported_local);
}

TEST_CASE(machine_console_commands_require_one_bounded_line) {
    REQUIRE(!firmware::application::make_machine_console_command("").has_value());
    REQUIRE(!firmware::application::make_machine_console_command(
                 "G0 X1\nG0 X2")
                 .has_value());
    REQUIRE(!firmware::application::make_machine_console_command(
        std::string(firmware::application::machine_mdi_command_limit + 1U, 'G'))
                 .has_value());
}
