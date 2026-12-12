/** @file @brief Implements literal static paths, MIME selection, and firmware identity. */
#include "core/web/web_static.hpp"

#include "z1_firmware_version_config.hpp"

namespace firmware::core {
namespace {

constexpr std::string_view html_marker = ".html";
constexpr std::string_view css_marker = ".css";
constexpr std::string_view javascript_marker = ".js";
constexpr std::string_view html_mime_type = "text/html";
constexpr std::string_view css_mime_type = "text/css";
constexpr std::string_view javascript_mime_type = "application/javascript";
constexpr std::string_view plain_text_mime_type = "text/plain";
constexpr std::string_view firmware_build_date = "2026.08.05";
constexpr std::string_view firmware_idf_version = "v5.4.1";

std::string make_firmware_identity(bool community_version) {
    std::string identity = "{\"version\":\"";
    identity.append(version::text);
    if (community_version) {
        identity.push_back('c');
    }
    identity.append("\",\"build_date\":\"");
    identity.append(firmware_build_date);
    identity.append("\",\"idf_ver\":\"");
    identity.append(firmware_idf_version);
    identity.append("\"}");
    return identity;
}

const std::string fixed_firmware_identity = make_firmware_identity(false);
const std::string community_firmware_identity = make_firmware_identity(true);

// Reports whether the complete path names a directory resource.
bool ends_in_directory_separator(std::string_view path) {
    return !path.empty() && path.back() == '/';
}

}  // namespace

std::optional<std::string> resolve_static_path(std::string_view request_uri) {
    std::string path(web::volume_prefix);
    const std::size_t maximum_characters = web::static_path_capacity - 1U;
    path.append(request_uri.substr(
        0U, maximum_characters > path.size() ? maximum_characters - path.size()
                                             : 0U));
    if (ends_in_directory_separator(path)) {
        path.append(web::directory_index_name.substr(
            0U, maximum_characters - path.size()));
    }
    return path;
}

std::string_view static_mime_type(std::string_view path) {
    if (path.find(html_marker) != std::string_view::npos) {
        return html_mime_type;
    }
    if (path.find(css_marker) != std::string_view::npos) {
        return css_mime_type;
    }
    if (path.find(javascript_marker) != std::string_view::npos) {
        return javascript_mime_type;
    }
    return plain_text_mime_type;
}

std::string_view firmware_identity_json(bool community_version) {
    const std::string& selected = community_version
        ? community_firmware_identity
        : fixed_firmware_identity;
    return std::string_view(selected);
}

}  // namespace firmware::core
