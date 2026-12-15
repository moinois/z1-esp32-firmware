// Tests controller snapshot validation and the generated machine-status extension.
#include "test.hpp"
#include "core/protocol/status.hpp"

#include <array>
#include <string>

TEST_CASE(stat_005_status_extension_replaces_first_closing_bracket) {
    firmware::core::StatusExtension extension{};
    extension.transfer_active = true;
    extension.record_requested = false;
    extension.recording = true;
    extension.sd_used_mib = 12;
    extension.sd_total_mib = 34;
    extension.update_phase = 2;
    extension.update_progress = 75;
    REQUIRE_EQ(firmware::core::extend_status("<Idle|X:1>ignored", extension),
               std::string("<Idle|X:1|E:1,0,1,12,34|OTA:2,75>\n"));
}

TEST_CASE(stat_005_invalid_or_oversized_status_has_no_reply) {
    REQUIRE(!firmware::core::extend_status("Idle", {}).has_value());
    const std::string long_status = "<" + std::string(520, 'x') + ">";
    REQUIRE(!firmware::core::extend_status(long_status, {}).has_value());
}

TEST_CASE(stat_006_planner_marker_detects_machine_running) {
    REQUIRE(firmware::core::status_reports_running("<Idle|P:1>"));
    REQUIRE(!firmware::core::status_reports_running("<Idle|p:1>"));
}

TEST_CASE(controller_status_extracts_work_position_and_g54) {
    const auto status = firmware::core::parse_controller_status(
        "noise<Idle|MPos:1.0000,-2.5000,3.2500,45.0000,0.0000|"
        "WPos:0.5000,-1.5000,2.2500,44.0000,0.0000|R:0.0000|G:0|F:0>tail");
    const std::array<double, 4U> expected_machine{1.0, -2.5, 3.25, 45.0};
    const std::array<double, 4U> expected_work{0.5, -1.5, 2.25, 44.0};
    REQUIRE_EQ(status.state, std::string("Idle"));
    REQUIRE(status.machine_position.has_value());
    REQUIRE(status.work_position.has_value());
    REQUIRE_EQ(*status.machine_position, expected_machine);
    REQUIRE_EQ(*status.work_position, expected_work);
    REQUIRE_EQ(status.coordinate_system, std::optional<std::string>("G54"));
}

TEST_CASE(controller_status_extracts_spindle_and_power_temperatures) {
    const auto status = firmware::core::parse_controller_status(
        "<Idle|S:0.0,10000.0,100.0,0,29.9,23.3,0,0,0,0>");
    REQUIRE_EQ(status.spindle_temperature, std::optional<double>(29.9));
    REQUIRE_EQ(status.power_temperature, std::optional<double>(23.3));
}

TEST_CASE(controller_status_leaves_temperatures_unavailable_when_s_is_short) {
    const auto status = firmware::core::parse_controller_status(
        "<Idle|S:0.0,10000.0,100.0,0>");
    REQUIRE(!status.spindle_temperature.has_value());
    REQUIRE(!status.power_temperature.has_value());
}

TEST_CASE(controller_status_maps_extended_work_coordinate_systems) {
    REQUIRE_EQ(firmware::core::parse_controller_status("<Idle|G:5>")
                   .coordinate_system,
               std::optional<std::string>("G59"));
    REQUIRE_EQ(firmware::core::parse_controller_status("<Idle|G:6>")
                   .coordinate_system,
               std::optional<std::string>("G59.1"));
    REQUIRE_EQ(firmware::core::parse_controller_status("<Idle|G:8>")
                   .coordinate_system,
               std::optional<std::string>("G59.3"));
}

TEST_CASE(controller_status_rejects_malformed_optional_fields) {
    const auto status = firmware::core::parse_controller_status(
        "<Alarm|MPos:1,2,three,4|WPos:1,2,3|G:9>");
    REQUIRE_EQ(status.state, std::string("Alarm"));
    REQUIRE(!status.machine_position.has_value());
    REQUIRE(!status.work_position.has_value());
    REQUIRE(!status.coordinate_system.has_value());
    REQUIRE_EQ(firmware::core::parse_controller_status("invalid").state,
               std::string("Unknown"));
    REQUIRE_EQ(firmware::core::parse_controller_status(
                   "<Idle|MPos:1,2,3,4|WPos:5,6,7,8|G:0"
                   ">ignored|G:8>")
                   .coordinate_system,
               std::optional<std::string>("G54"));
}
