// Verifies that the browser control surface can emit only bounded controller commands.
#include "test.hpp"

#include "application/web/machine_control.hpp"

#include <string>

namespace {

std::string text(const firmware::core::ByteVector& bytes) {
    return {bytes.begin(), bytes.end()};
}

}  // namespace

TEST_CASE(web_control_point_jog_uses_the_controller_native_command) {
    const auto positive = firmware::application::make_machine_jog_frame(
        "X", 1, "0.01");
    const auto negative = firmware::application::make_machine_jog_frame(
        "A", -1, "10");

    REQUIRE(positive.has_value());
    REQUIRE_EQ(positive->type, 0xA2U);
    REQUIRE_EQ(text(positive->payload), std::string("$J X0.01"));
    REQUIRE(negative.has_value());
    REQUIRE_EQ(text(negative->payload), std::string("$J A-10"));
}

TEST_CASE(web_control_rejects_unlisted_axes_directions_and_steps) {
    REQUIRE(!firmware::application::make_machine_jog_frame("B", 1, "1").has_value());
    REQUIRE(!firmware::application::make_machine_jog_frame("X", 0, "1").has_value());
    REQUIRE(!firmware::application::make_machine_jog_frame("X", 1, "2").has_value());
    REQUIRE(!firmware::application::make_machine_jog_frame("x", 1, "1").has_value());
}

TEST_CASE(web_control_emergency_stop_uses_m112_without_parameters) {
    const auto frame = firmware::application::make_machine_emergency_stop_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("M112"));
}

TEST_CASE(web_control_alarm_unlock_uses_the_controller_native_command) {
    const auto frame = firmware::application::make_machine_unlock_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("$X"));
}

TEST_CASE(web_control_safe_z_uses_the_controller_clearance_move) {
    const auto frame = firmware::application::make_machine_safe_z_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("M496.6"));
}

TEST_CASE(web_control_home_uses_the_controller_native_command) {
    const auto frame = firmware::application::make_machine_home_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("$H"));
}

TEST_CASE(web_control_reset_reboots_only_the_controller) {
    const auto frame = firmware::application::make_machine_reset_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("reset\n"));
}

TEST_CASE(web_control_sleep_uses_the_controller_sleep_command) {
    const auto frame = firmware::application::make_machine_sleep_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("sleep"));
}

TEST_CASE(web_control_wake_uses_the_controller_reset_path) {
    const auto frame = firmware::application::make_machine_wake_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("reset\n"));
}

TEST_CASE(web_control_home_is_limited_to_connected_idle_or_alarm_states) {
    REQUIRE(firmware::application::machine_home_available(true, "Idle", false));
    REQUIRE(firmware::application::machine_home_available(true, "Alarm", false));
    REQUIRE(!firmware::application::machine_home_available(true, "Run", false));
    REQUIRE(!firmware::application::machine_home_available(false, "Idle", false));
    REQUIRE(!firmware::application::machine_home_available(true, "Idle", true));
}

TEST_CASE(web_control_reset_requires_a_connected_controller_and_no_transfer) {
    REQUIRE(firmware::application::machine_reset_available(true, false));
    REQUIRE(!firmware::application::machine_reset_available(false, false));
    REQUIRE(!firmware::application::machine_reset_available(true, true));
}

TEST_CASE(web_control_sleep_and_wake_require_the_matching_controller_state) {
    REQUIRE(firmware::application::machine_sleep_available(true, "Idle", false));
    REQUIRE(!firmware::application::machine_sleep_available(true, "Sleep", false));
    REQUIRE(!firmware::application::machine_sleep_available(true, "Idle", true));
    REQUIRE(!firmware::application::machine_sleep_available(false, "Idle", false));

    REQUIRE(firmware::application::machine_wake_available(true, "Sleep", false));
    REQUIRE(!firmware::application::machine_wake_available(true, "Idle", false));
    REQUIRE(!firmware::application::machine_wake_available(true, "Sleep", true));
    REQUIRE(!firmware::application::machine_wake_available(false, "Sleep", false));
}

TEST_CASE(web_control_machine_identity_uses_the_read_only_model_command) {
    const auto frame = firmware::application::make_machine_model_query_frame();

    REQUIRE_EQ(frame.type, 0xA2U);
    REQUIRE_EQ(text(frame.payload), std::string("model"));
}

TEST_CASE(web_control_maps_source_model_identifiers_to_product_names) {
    REQUIRE_EQ(firmware::application::machine_model_name(3U),
               std::string_view("Makera Z1"));
    REQUIRE_EQ(firmware::application::machine_model_name(4U),
               std::string_view("Makera Z1 Pro"));
    REQUIRE(firmware::application::machine_model_name(99U).empty());
}
