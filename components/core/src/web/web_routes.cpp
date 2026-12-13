/** @file @brief Implements exact endpoint matching and GET-only static fallback behavior. */
#include "core/web/web_routes.hpp"

#include "core/web/http_policy.hpp"

namespace firmware::core {
namespace {

constexpr std::string_view camera_resolution_path = "/api/camera/resolution";
constexpr std::string_view firmware_info_path = "/api/firmware/info";
constexpr std::string_view wifi_diagnostics_path = "/api/wifi/diagnostics";
constexpr std::string_view machine_path = "/api/machine";
constexpr std::string_view machine_console_path = "/api/console";
constexpr std::string_view configuration_path = "/api/config";
constexpr std::string_view raw_configuration_path = "/api/config/raw";
constexpr std::string_view gcodes_path = "/api/gcodes";
constexpr std::string_view gcode_file_path = "/api/gcodes/file";
constexpr std::string_view application_update_path = "/update";
constexpr std::string_view web_volume_update_path = "/updateffs";
constexpr std::string_view video_websocket_path = "/ws_video";
constexpr std::string_view preview_websocket_path = "/ws_preview";

}  // namespace

HttpRoute select_main_http_route(std::string_view method,
                                 std::string_view complete_uri) {
    const std::string_view path = http_uri_path(complete_uri);
    if (method == "POST") {
        if (path == machine_path) return HttpRoute::machine;
        if (path == machine_console_path) return HttpRoute::machine_console;
        if (path == gcode_file_path) return HttpRoute::gcode_file;
        if (path == configuration_path) {
            return HttpRoute::configuration;
        }
        if (path == raw_configuration_path) {
            return HttpRoute::configuration_raw;
        }
        if (path == camera_resolution_path) {
            return HttpRoute::camera_resolution;
        }
        if (path == application_update_path) {
            return HttpRoute::application_update;
        }
        if (path == web_volume_update_path) {
            return HttpRoute::web_volume_update;
        }
        return HttpRoute::none;
    }
    if (method == "GET") {
        if (path == gcodes_path) return HttpRoute::gcodes_collection;
        if (path == gcode_file_path) return HttpRoute::gcode_file;
        if (path == firmware_info_path) {
            return HttpRoute::firmware_info;
        }
        if (path == wifi_diagnostics_path) {
            return HttpRoute::wifi_diagnostics;
        }
        if (path == machine_path) return HttpRoute::machine;
        if (path == machine_console_path) return HttpRoute::machine_console;
        if (path == configuration_path) {
            return HttpRoute::configuration;
        }
        if (path == raw_configuration_path) {
            return HttpRoute::configuration_raw;
        }
        return HttpRoute::static_file;
    }
    if (method == "DELETE" && path == gcode_file_path) {
        return HttpRoute::gcode_file;
    }
    return HttpRoute::none;
}

HttpRoute select_video_http_route(std::string_view method,
                                  std::string_view complete_uri) {
    if (method != "GET") {
        return HttpRoute::none;
    }
    const std::string_view path = http_uri_path(complete_uri);
    if (path == video_websocket_path) {
        return HttpRoute::video_websocket;
    }
    if (path == preview_websocket_path) {
        return HttpRoute::preview_websocket;
    }
    return HttpRoute::none;
}

}  // namespace firmware::core
