/** @file @brief Implements portable ESP application-image validation. */
#include "core/update/esp_image.hpp"

#include <cstddef>
#include <cstdint>

namespace firmware::core {
namespace {

constexpr std::uint8_t image_magic = 0xE9U;
constexpr std::uint8_t checksum_seed = 0xEFU;
constexpr std::size_t image_header_size = 24U;
constexpr std::size_t segment_header_size = 8U;
constexpr std::size_t maximum_segments = 16U;
constexpr std::size_t checksum_alignment = 16U;

std::uint32_t decode_little_endian_u32(BytesView bytes) {
    return static_cast<std::uint32_t>(bytes[0]) |
           (static_cast<std::uint32_t>(bytes[1]) << 8U) |
           (static_cast<std::uint32_t>(bytes[2]) << 16U) |
           (static_cast<std::uint32_t>(bytes[3]) << 24U);
}

}  // namespace

bool valid_esp_application_image(BytesView image) {
    if (image.size() < image_header_size || image[0] != image_magic) return false;
    const std::size_t segment_count = image[1];
    if (segment_count == 0U || segment_count > maximum_segments) return false;

    std::size_t offset = image_header_size;
    std::uint8_t checksum = checksum_seed;
    for (std::size_t index = 0U; index < segment_count; ++index) {
        if (offset > image.size() ||
            segment_header_size > image.size() - offset) {
            return false;
        }
        const std::uint32_t segment_size = decode_little_endian_u32(
            {image.data() + offset + 4U, sizeof(std::uint32_t)});
        offset += segment_header_size;
        if (segment_size > image.size() - offset) return false;
        for (std::size_t byte = 0U; byte < segment_size; ++byte) {
            checksum ^= image[offset + byte];
        }
        offset += segment_size;
    }

    // ESP-IDF stores the checksum as the last byte of a padded 16-byte block.
    if (offset == image.size()) return false;
    const std::size_t checksum_offset =
        ((offset + 1U + checksum_alignment - 1U) / checksum_alignment) *
            checksum_alignment -
        1U;
    return checksum_offset < image.size() && image[checksum_offset] == checksum;
}

}  // namespace firmware::core
