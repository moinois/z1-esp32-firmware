/** @file @brief Implements complete AVI segment writes through the ESP-IDF POSIX VFS. */
#include "recording_file_adapter.hpp"

#include "posix_file.hpp"

#include <cstdio>
#include <cstdint>
#include <string>
#include <sys/stat.h>
#include <unistd.h>

namespace firmware::target {

bool RecordingFileAdapter::prepare_segment(std::string_view path) const {
    constexpr std::uint32_t recording_directory_mode = 0777U;
    const auto slash = path.find_last_of('/');
    if (slash == std::string_view::npos || slash == 0U) return false;
    if (!create_posix_parent_directories(path, recording_directory_mode)) {
        return false;
    }
    const std::string directory(path.substr(0U, slash));
    struct stat status {};
    return stat(directory.c_str(), &status) == 0 && S_ISDIR(status.st_mode);
}

bool RecordingFileAdapter::write_segment(
    std::string_view path, firmware::core::BytesView data) const {
    std::FILE* file = std::fopen(std::string(path).c_str(), "wb");
    if (file == nullptr) {
        return false;
    }
    std::size_t written = 0U;
    while (written < data.size()) {
        const std::size_t count =
            std::fwrite(data.data() + written, 1U, data.size() - written, file);
        if (count == 0U) {
            std::fclose(file);
            return false;
        }
        written += count;
    }
    if (std::fflush(file) != 0 || fsync(fileno(file)) != 0) {
        std::fclose(file);
        return false;
    }
    return std::fclose(file) == 0;
}

}  // namespace firmware::target
