/** @file @brief Implements recording segment lifecycle over camera, AVI, and FAT adapters. */
#include "recording_task_adapter.hpp"

#include "hardware_adapter_factory.hpp"
#include "camera_hardware_adapter.hpp"
#include "play_runtime_state.hpp"
#include "recording_file_adapter.hpp"
#include "recording_request_state.hpp"
#include "runtime_play_observer.hpp"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "application/camera/camera_settings.hpp"
#include "application/web/recording_policy.hpp"
#include "core/media/avi_writer.hpp"

#include <ctime>
#include <cstdint>
#include <optional>
#include <string>

namespace firmware::target {
namespace {

constexpr std::uint32_t recording_task_stack_size = 6144U;
constexpr UBaseType_t recording_task_priority = 3U;

// Finalizes and durably writes one active in-memory AVI segment.
void close_segment(std::optional<firmware::core::AviWriter>& writer,
                   std::optional<std::string>& path) {
    if (!writer.has_value() || !path.has_value()) {
        writer.reset();
        path.reset();
        return;
    }
    const auto data = writer->finalize();
    if (data.has_value()) {
        RecordingFileAdapter{}.write_segment(*path, *data);
    }
    writer.reset();
    path.reset();
}

// Runs one recording interval and applies the shared segment policy.
void recording_task(void*) {
    RecordingRequestState request;
    std::optional<firmware::core::AviWriter> writer;
    std::optional<std::string> path;
    firmware::application::RecordingSegmentState state;
    auto& camera = HardwareAdapterFactory::camera();
    const auto& settings = camera.settings();
    const auto dimensions = firmware::application::camera_dimensions(
        settings.recording_frame_size);
    for (;;) {
        const bool active = firmware::application::recording_conditions_active(
            request.requested(), streamed_play_running(), controller_running());
        if (active && !writer.has_value()) {
            const auto recording_source_path = retained_play_path_for_recording();
            path = recording_source_path.has_value()
                       ? firmware::application::recording_segment_path(
                             *recording_source_path,
                             static_cast<std::int64_t>(std::time(nullptr)))
                       : std::nullopt;
            if (path.has_value() &&
                RecordingFileAdapter{}.prepare_segment(*path)) {
                camera.set_frame_dimensions(dimensions);
                writer.emplace(dimensions.width, dimensions.height);
                state = {};
            } else {
                path.reset();
            }
        }
        bool capture_succeeded = false;
        bool write_succeeded = false;
        if (writer.has_value()) {
            const auto frame = camera.capture_jpeg();
            capture_succeeded = frame.has_value();
            write_succeeded = capture_succeeded && writer->append_frame(*frame);
        }
        if (writer.has_value()) {
            const bool close = firmware::application::advance_recording_segment(
                state, active, capture_succeeded, write_succeeded,
                settings.frames_per_file);
            if (close) {
                close_segment(writer, path);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(settings.frame_interval_milliseconds));
    }
}

}  // namespace

void RecordingTaskAdapter::start() {
    xTaskCreate(recording_task, "recording", recording_task_stack_size, nullptr,
                recording_task_priority, nullptr);
}

}  // namespace firmware::target
