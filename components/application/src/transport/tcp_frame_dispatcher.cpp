/** @file @brief Implements callback-based TCP routing without transport dependencies. */
#include "application/transport/tcp_frame_dispatcher.hpp"

#include <utility>

namespace firmware::application {

TcpFrameDispatcher::TcpFrameDispatcher(Router& router, TcpDispatchSinks sinks)
    : router_(router), sinks_(std::move(sinks)) {}

void TcpFrameDispatcher::dispatch(TcpClientSession& session,
                                  const core::Frame& frame) const {
    const RouteDecision decision = router_.from_host(session.identity(), frame);
    if (decision.controller_requires_local_acceptance &&
        !router_.ownership().claim_play(session.identity())) {
        return;
    }
    if (decision.non_owner_file_data && sinks_.non_owner_file_data) {
        const auto owner = router_.ownership().file_owner();
        if (owner.has_value()) {
            sinks_.non_owner_file_data(session, *owner);
        }
    }
    if (decision.has(RouteTarget::controller) && sinks_.controller) {
        sinks_.controller(session, frame);
    }
    if (decision.has(RouteTarget::local_command) && sinks_.local_command) {
        sinks_.local_command(session, frame);
    }
    if (decision.has(RouteTarget::file_transfer) && sinks_.file_transfer) {
        sinks_.file_transfer(session, frame);
    }
    if (decision.has(RouteTarget::play_status) && sinks_.play_status) {
        sinks_.play_status(session, frame);
    }
}

}  // namespace firmware::application
