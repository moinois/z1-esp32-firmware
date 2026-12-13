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
