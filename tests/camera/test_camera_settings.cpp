// Tests one-shot camera setting loading, normalization, and frame dimensions.
#include "test.hpp"

#include "application/camera/camera_settings.hpp"

#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

using firmware::application::CameraConfigSource;
using firmware::application::CameraSettingsLoader;
using firmware::application::FrameDimensions;

namespace {

class FakeCameraConfigSource final : public CameraConfigSource {
public:
    // Returns the retained first configuration value for one exact key.
    std::optional<std::string_view> find(std::string_view key) const override {
        ++find_count;
        const auto found = values.find(std::string(key));
        if (found == values.end()) {
            return std::nullopt;
        }
        return found->second;
    }

    void report_conversion_diagnostic(
        firmware::application::CameraConversionDiagnostic diagnostic,
        std::string_view suffix) const override {
        diagnostics.emplace_back(diagnostic, suffix);
    }

    std::unordered_map<std::string, std::string> values;
    mutable std::size_t find_count = 0U;
    mutable std::vector<std::pair<
        firmware::application::CameraConversionDiagnostic, std::string>> diagnostics;
};

}  // namespace

TEST_CASE(cam_001_missing_and_invalid_values_keep_field_specific_defaults) {
    FakeCameraConfigSource source;
    source.values["*mainboard.video_stream_framesize"] = "10x";
    source.values["*mainboard.video_rec_framesize"] = "";
    source.values["*mainboard.Time_interval_frames"] = "+";
    source.values["*mainboard.frames_of_one_file"] = "300";
    CameraSettingsLoader loader;

    const auto& settings = loader.load_once(source);

    REQUIRE_EQ(settings.stream_frame_size, 10U);
    REQUIRE_EQ(settings.recording_frame_size, 15U);
    REQUIRE_EQ(settings.frame_interval_milliseconds, 1000U);
    REQUIRE_EQ(settings.frames_per_file, 300U);
    REQUIRE_EQ(source.diagnostics.size(), 3U);
    REQUIRE_EQ(source.diagnostics[0].second, std::string("x"));
}

TEST_CASE(cam_001_complete_values_are_normalized_by_each_setting_rule) {
    FakeCameraConfigSource source;
    source.values["*mainboard.video_stream_framesize"] = "16";
    source.values["*mainboard.video_rec_framesize"] = "0";
    source.values["*mainboard.Time_interval_frames"] = "250";
    source.values["*mainboard.frames_of_one_file"] = "0";
    CameraSettingsLoader loader;

    const auto& settings = loader.load_once(source);

    REQUIRE_EQ(settings.stream_frame_size, 10U);
    REQUIRE_EQ(settings.recording_frame_size, 10U);
    REQUIRE_EQ(settings.frame_interval_milliseconds, 1000U);
    REQUIRE_EQ(settings.frames_per_file, 0U);
}

TEST_CASE(cam_001_frame_limit_uses_signed_32_bit_value_modulo_2_to_32) {
    FakeCameraConfigSource negative;
    negative.values["*mainboard.frames_of_one_file"] = "-1";
    CameraSettingsLoader negative_loader;
    REQUIRE_EQ(negative_loader.load_once(negative).frames_per_file, 4294967295U);

    FakeCameraConfigSource valid;
    valid.values["*mainboard.Time_interval_frames"] = "2500";
    valid.values["*mainboard.frames_of_one_file"] = "4294967295";
    CameraSettingsLoader valid_loader;
    REQUIRE_EQ(valid_loader.load_once(valid).frame_interval_milliseconds,
               2500U);
    REQUIRE_EQ(valid_loader.load_once(valid).frames_per_file, 2147483647U);
}

TEST_CASE(cam_001_parses_only_31_bytes_and_clamps_signed_overflow) {
    FakeCameraConfigSource source;
    source.values["*mainboard.video_stream_framesize"] =
        "9999999999999999999999999999999ignored";
    source.values["*mainboard.frames_of_one_file"] =
        "-999999999999999999999999999999ignored";
    CameraSettingsLoader loader;

    const auto& settings = loader.load_once(source);

    REQUIRE_EQ(settings.stream_frame_size, 10U);
    REQUIRE_EQ(settings.frames_per_file, 2147483648U);
    REQUIRE(source.diagnostics.empty());
}

TEST_CASE(cam_001_chunk_token_requires_exact_key_and_nonempty_value) {
    using firmware::application::camera_value_token_from_chunk;

    REQUIRE(!camera_value_token_from_chunk(
                 "*mainboard.video_stream_framesize_extra=9\n",
                 "*mainboard.video_stream_framesize").has_value());
    REQUIRE(!camera_value_token_from_chunk(
                 "*mainboard.video_stream_framesize =   \r\n",
                 "*mainboard.video_stream_framesize").has_value());
    REQUIRE_EQ(*camera_value_token_from_chunk(
                   "*mainboard.video_stream_framesize = 12ignored tail\n",
                   "*mainboard.video_stream_framesize"),
               std::string_view("12ignored"));
}

TEST_CASE(cam_001_chunk_token_accepts_canonical_uppercase_config_keys) {
    using firmware::application::camera_value_token_from_chunk;

    REQUIRE_EQ(*camera_value_token_from_chunk(
                   "*MAINBOARD.VIDEO_STREAM_FRAMESIZE=13\n",
                   "*mainboard.video_stream_framesize"),
               std::string_view("13"));
}

TEST_CASE(cam_002_all_frame_size_numbers_map_to_exact_dimensions) {
    constexpr FrameDimensions expected[] = {
        {160U, 120U}, {128U, 128U}, {176U, 144U}, {240U, 176U},
        {240U, 240U}, {320U, 240U}, {320U, 320U}, {400U, 296U},
        {480U, 320U}, {640U, 480U}, {800U, 600U}, {1024U, 768U},
        {1280U, 720U}, {1280U, 1024U}, {1600U, 1200U}};

    for (std::uint8_t value = 1U; value <= 15U; ++value) {
        REQUIRE_EQ(firmware::application::camera_dimensions(value),
                   expected[value - 1U]);
    }
}

TEST_CASE(cam_005_unavailable_dimensions_use_uxga_fallback) {
    REQUIRE_EQ(firmware::application::fallback_camera_dimensions,
               FrameDimensions({1600U, 1200U}));
}

TEST_CASE(cam_008_settings_are_loaded_only_once_per_loader_lifetime) {
    FakeCameraConfigSource source;
    source.values["*mainboard.video_stream_framesize"] = "9";
    CameraSettingsLoader loader;
    REQUIRE_EQ(loader.load_once(source).stream_frame_size, 9U);
    const std::size_t initial_reads = source.find_count;
    source.values["*mainboard.video_stream_framesize"] = "4";

    REQUIRE_EQ(loader.load_once(source).stream_frame_size, 9U);
    REQUIRE_EQ(source.find_count, initial_reads);
}
