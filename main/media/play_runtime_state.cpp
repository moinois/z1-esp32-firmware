/** @file @brief Owns the process-wide streamed-play session instance. */
#include "play_runtime_state.hpp"
#include "posix_file.hpp"

#include <cstdio>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace firmware::target {
namespace {
firmware::application::PlaySession play_session;
std::unique_ptr<PosixFile> active_play_file;
std::vector<std::unique_ptr<PosixFile>> superseded_play_files;
std::mutex play_path_mutex;
std::optional<std::string> active_play_path;
std::optional<std::string> retained_recording_path;
}  // namespace

firmware::application::PlaySession& shared_play_session() {
    return play_session;
}

std::optional<std::uint64_t> open_shared_play_file(std::string_view path) {
    auto candidate = std::make_unique<PosixFile>();
    if (!candidate->open(path, "rb")) return std::nullopt;
    const std::uint64_t observed_size = candidate->size().value_or(0U);
    if (active_play_file != nullptr) {
        superseded_play_files.push_back(std::move(active_play_file));
    }
    active_play_file = std::move(candidate);
    {
        const std::lock_guard<std::mutex> lock(play_path_mutex);
        active_play_path = std::string(path);
    }
    return observed_size;
}

void close_shared_play_file() {
    if (active_play_file != nullptr) active_play_file->close();
    active_play_file.reset();
    const std::lock_guard<std::mutex> lock(play_path_mutex);
    active_play_path.reset();
}

void retain_active_play_path_for_recording() {
    const std::lock_guard<std::mutex> lock(play_path_mutex);
    if (active_play_path.has_value()) {
        retained_recording_path = active_play_path;
    }
}

std::optional<std::string> retained_play_path_for_recording() {
    const std::lock_guard<std::mutex> lock(play_path_mutex);
    return retained_recording_path;
}

bool rewind_shared_play_file() {
    return active_play_file != nullptr && active_play_file->rewind();
}

std::optional<firmware::application::PlayLineChunk> read_shared_play_chunk(
    std::size_t maximum_size) {
    if (active_play_file == nullptr || active_play_file->get() == nullptr) {
        return std::nullopt;
    }
    auto bytes = active_play_file->read_line_chunk(maximum_size);
    if (!bytes.has_value()) return std::nullopt;
    const bool end = std::feof(active_play_file->get()) != 0;
    return firmware::application::PlayLineChunk{std::move(*bytes), end};
}

}  // namespace firmware::target
