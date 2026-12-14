/** @file @brief Implements bounded snapshot retention and byte-exact local response formatting. */
#include "application/controller/controller_snapshots.hpp"

#include "z1_firmware_version_config.hpp"

#include "core/protocol/protocol_constants.hpp"

#include <algorithm>
#include <charconv>
#include <cstdio>
#include <string>
#include <string_view>

namespace firmware::application {
namespace {

constexpr std::size_t retained_text_size =
    core::protocol::controller_maximum_frame_size;
constexpr std::size_t maximum_status_size = 519U;
constexpr std::size_t maximum_pending_statuses = 3U;
constexpr std::size_t maximum_controller_version_prefix = 63U;
constexpr std::string_view model_prefix = "model = ";

constexpr std::string_view initial_status =
    "<Idle|MPos:-1.0000,-1.0000,-1.0000,0.0000,0.0000|WPos:144.4120,158.7000,77.9550,8.0010,0.0000|"
    "    F:0.0,3000.0,100.0|S:0.0,10000.0,100.0,0,27.0|T:1,-15.180|W:4.13|L:0,0,0,0.0,100.0|"
    "P:1234,50,1200|A:1|O:-1.351|H:1|C:1,5,0,1>\n";

constexpr std::string_view fallback_status =
    "<Idle|MPos:-1.0000,-1.0000,-1.0000,0.0000,0.0000|WPos:144.4120,158.7000,77.9550,8.0010,0.0000|"
    "F:0.0,3000.0,100.0|S:0.0,10000.0,100.0,0,27.0|T:1,-15.180|W:4.13|L:0,0,0,0.0,100.0|"
    "P:1234,50,1200|A:1|O:-1.351|H:1|C:1,5,0,1>\n";

// Converts retained bytes to a non-owning text view without NUL assumptions.
std::string_view as_text(const core::ByteVector& bytes) {
    return {reinterpret_cast<const char*>(bytes.data()), bytes.size()};
}

// Reports whether a retained status has the minimum structural delimiters.
bool usable_status(std::string_view status) {
    return !status.empty() && status.front() == '<' && status.find('>') != std::string_view::npos;
}

}  // namespace

ControllerSnapshots::ControllerSnapshots()
    : latest_status_(initial_status.begin(), initial_status.end()),
      diagnostic_(retained_text_size, 0U), version_(retained_text_size, 0U) {}

core::ByteVector ControllerSnapshots::bounded_status_copy(core::BytesView payload) {
    const std::size_t size = std::min(payload.size(), maximum_status_size);
    return {payload.begin(), payload.begin() + static_cast<std::ptrdiff_t>(size)};
}

void ControllerSnapshots::replace_text_prefix(core::ByteVector& retained,
                                              core::BytesView payload) {
    if (payload.size() == 0U) {
        return;
    }
    const std::size_t size = std::min(payload.size(), retained.size());
    std::copy_n(payload.begin(), size, retained.begin());
}

void ControllerSnapshots::update_status(core::BytesView payload) {
    if (payload.size() == 0U) {
        return;
    }
    const std::lock_guard<std::mutex> lock(status_mutex_);
    latest_status_ = bounded_status_copy(payload);
    status_observed_ = true;
    if (pending_statuses_.size() == maximum_pending_statuses) {
        pending_statuses_.pop_front();
    }
    pending_statuses_.push_back(latest_status_);
}

void ControllerSnapshots::update_diagnostic(core::BytesView payload) {
    replace_text_prefix(diagnostic_, payload);
}

void ControllerSnapshots::update_version(core::BytesView payload) {
    const std::lock_guard<std::mutex> lock(version_mutex_);
    replace_text_prefix(version_, payload);
}

void ControllerSnapshots::observe_console_message(core::BytesView payload) {
    const std::string_view message(
        reinterpret_cast<const char*>(payload.data()), payload.size());
    if (message.size() <= model_prefix.size() ||
        message.substr(0U, model_prefix.size()) != model_prefix) {
        return;
    }
    const std::size_t name_end = message.find(',', model_prefix.size());
    if (name_end == std::string_view::npos) return;
    std::size_t identifier_start = name_end + 1U;
    while (identifier_start < message.size() &&
           message[identifier_start] == ' ') {
        ++identifier_start;
    }
    const std::size_t identifier_end = message.find(',', identifier_start);
    if (identifier_end == std::string_view::npos ||
        identifier_end == identifier_start) {
        return;
    }
    std::uint32_t identifier = 0U;
    const char* first = message.data() + identifier_start;
    const char* last = message.data() + identifier_end;
    const auto parsed = std::from_chars(first, last, identifier);
    if (parsed.ec != std::errc{} || parsed.ptr != last) return;

    const std::lock_guard<std::mutex> lock(model_mutex_);
    model_identifier_ = identifier;
}

std::optional<core::Frame> ControllerSnapshots::status_reply(const core::StatusExtension& extension) {
    const std::lock_guard<std::mutex> lock(status_mutex_);
    core::ByteVector selected = latest_status_;
    if (!pending_statuses_.empty()) {
        selected = pending_statuses_.back();
        pending_statuses_.clear();
    }

    std::string_view selected_text = as_text(selected);
    if (!usable_status(selected_text)) {
        selected_text = fallback_status;
    }
    const auto extended = core::extend_status(selected_text, extension);
    if (!extended.has_value()) {
        return std::nullopt;
    }
    return core::Frame{core::protocol::machine_status,
                       {extended->begin(), extended->end()}};
}

std::optional<core::Frame> ControllerSnapshots::diagnostic_reply(std::int32_t rssi) const {
    const auto nul = std::find(diagnostic_.begin(), diagnostic_.end(), 0U);
    const std::string_view diagnostic(
        reinterpret_cast<const char*>(diagnostic_.data()),
        static_cast<std::size_t>(nul - diagnostic_.begin()));
    if (diagnostic.empty() || diagnostic.front() != '{') {
        return std::nullopt;
    }
    const std::size_t closing = diagnostic.find('}');
    if (closing == std::string_view::npos) {
        return std::nullopt;
    }

    char insertion[32];
    const int insertion_length = std::snprintf(insertion, sizeof(insertion), "|RSSI:%ld", static_cast<long>(rssi));
    const std::size_t complete_size = closing + static_cast<std::size_t>(insertion_length) + 2U;
    if (insertion_length < 0 || static_cast<std::size_t>(insertion_length) >= sizeof(insertion) ||
        diagnostic.size() + static_cast<std::size_t>(insertion_length) >= retained_text_size) {
        return core::Frame{
            core::protocol::diagnostic_data,
            {diagnostic_.begin(), nul}};
    }

    core::ByteVector payload;
    payload.reserve(complete_size);
    payload.insert(payload.end(), diagnostic_.begin(), diagnostic_.begin() + static_cast<std::ptrdiff_t>(closing));
    payload.insert(payload.end(), insertion, insertion + insertion_length);
    payload.push_back('}');
    payload.push_back('\n');
    return core::Frame{core::protocol::diagnostic_data, std::move(payload)};
}

core::Frame ControllerSnapshots::version_reply(bool community_version) const {
    constexpr std::string_view prefix = "version = ";
    core::ByteVector payload(prefix.begin(), prefix.end());

    const std::lock_guard<std::mutex> lock(version_mutex_);
    const auto nul = std::find(version_.begin(), version_.end(), 0U);
    const std::size_t controller_length = static_cast<std::size_t>(nul - version_.begin());
    if (controller_length > 0U && controller_length <= maximum_controller_version_prefix) {
        payload.insert(payload.end(), version_.begin(), nul);
    }
    payload.push_back('.');
    payload.insert(payload.end(), core::version::text.begin(),
                   core::version::text.end());
    if (community_version) {
        payload.push_back('c');
    }
    payload.push_back('\n');
    return {core::protocol::console_message, std::move(payload)};
}

std::optional<std::string> ControllerSnapshots::latest_controller_version() const {
    const std::lock_guard<std::mutex> lock(version_mutex_);
    const auto nul = std::find(version_.begin(), version_.end(), 0U);
    if (nul == version_.begin()) return std::nullopt;
    return std::string(reinterpret_cast<const char*>(version_.data()),
                       static_cast<std::size_t>(nul - version_.begin()));
}

std::optional<core::ByteVector> ControllerSnapshots::latest_observed_status() const {
    const std::lock_guard<std::mutex> lock(status_mutex_);
    if (!status_observed_) return std::nullopt;
    return latest_status_;
}

std::optional<std::uint32_t> ControllerSnapshots::latest_model_identifier() const {
    const std::lock_guard<std::mutex> lock(model_mutex_);
    return model_identifier_;
}

std::size_t ControllerSnapshots::latest_status_size() const {
    const std::lock_guard<std::mutex> lock(status_mutex_);
    return latest_status_.size();
}

std::size_t ControllerSnapshots::diagnostic_size() const {
    return diagnostic_.size();
}

std::size_t ControllerSnapshots::version_size() const {
    return version_.size();
}

std::size_t ControllerSnapshots::pending_status_count() const {
    const std::lock_guard<std::mutex> lock(status_mutex_);
    return pending_statuses_.size();
}

}  // namespace firmware::application
