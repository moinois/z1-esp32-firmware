/** @file @brief Declares the ESP-IDF system-clock implementation of WallClockPort. */
#pragma once

#include "application/runtime/wall_clock.hpp"
#include "frame_sink.hpp"

namespace firmware::target {

/** Implements POSIX wall-clock operations with transport-neutral responses. */
class EspWallClockAdapter final : public firmware::application::WallClockPort {
public:
    /// Binds wall-clock responses to the requesting transport.
    explicit EspWallClockAdapter(FrameSink& sink);
    std::int64_t unix_seconds() const override;
    bool set_time(std::int64_t seconds, std::int32_t microseconds) override;
    std::optional<std::string> format_utc(std::int64_t seconds) override;
    void request_first_boot_recording() override;
    void log_info(std::string_view tag, std::string_view message) override;
    void log_error(std::string_view tag, std::string_view message) override;
    void send_response(std::uint8_t type, std::string_view payload) override;

private:
    FrameSink& sink_;
};

}  // namespace firmware::target
