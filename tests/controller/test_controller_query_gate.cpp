// Verifies bounded suppression while a controller-transfer frame is admitted.
#include "test.hpp"

#include "application/controller/controller_query_gate.hpp"

using firmware::application::ControllerQueryGate;

TEST_CASE(lpc_002_query_gate_suppresses_only_the_short_admission_window) {
    ControllerQueryGate gate;

    const auto initial = gate.evaluate(false, true, 1000U);
    REQUIRE(!initial.queries_allowed);
    REQUIRE(!initial.admission_timeout);

    const auto before_timeout = gate.evaluate(false, true, 1099U);
    REQUIRE(!before_timeout.queries_allowed);
    REQUIRE(!before_timeout.admission_timeout);

    const auto timeout = gate.evaluate(false, true, 1100U);
    REQUIRE(timeout.queries_allowed);
    REQUIRE(timeout.admission_timeout);

    const auto after_timeout = gate.evaluate(false, true, 1200U);
    REQUIRE(after_timeout.queries_allowed);
    REQUIRE(!after_timeout.admission_timeout);
}

TEST_CASE(lpc_002_query_gate_never_overrides_an_active_transfer) {
    ControllerQueryGate gate;

    REQUIRE(!gate.evaluate(true, true, 0U).queries_allowed);
    const auto result = gate.evaluate(true, true, 100U);
    REQUIRE(!result.queries_allowed);
    REQUIRE(result.admission_timeout);
}

TEST_CASE(lpc_002_query_gate_restarts_its_guard_after_pending_clears) {
    ControllerQueryGate gate;

    REQUIRE(gate.evaluate(false, true, 0U).admission_timeout == false);
    REQUIRE(gate.evaluate(false, true, 100U).admission_timeout);
    REQUIRE(gate.evaluate(false, false, 101U).queries_allowed);

    const auto next_frame = gate.evaluate(false, true, 200U);
    REQUIRE(!next_frame.queries_allowed);
    REQUIRE(!next_frame.admission_timeout);
}
