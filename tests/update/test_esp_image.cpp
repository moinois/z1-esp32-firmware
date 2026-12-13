// Verifies ESP image segment bounds and the ESP-IDF-aligned checksum byte.
#include "test.hpp"

#include "core/update/esp_image.hpp"

#include <cstddef>
#include <cstdint>

namespace {

firmware::core::ByteVector image_with_one_segment(bool align_checksum) {
    firmware::core::ByteVector image(24U, 0U);
    image[0] = 0xE9U;
    image[1] = 1U;
    image[23] = 1U;
    image.insert(image.end(), {0x00U, 0x00U, 0x00U, 0x3FU});
    image.insert(image.end(), {0x03U, 0x00U, 0x00U, 0x00U});
    const firmware::core::ByteVector segment{0x11U, 0x22U, 0x33U};
    image.insert(image.end(), segment.begin(), segment.end());
    std::uint8_t checksum = 0xEFU;
    for (const std::uint8_t byte : segment) checksum ^= byte;
    if (align_checksum) {
        while ((image.size() + 1U) % 16U != 0U) image.push_back(0U);
    }
    image.push_back(checksum);
    image.insert(image.end(), 32U, 0U);
    return image;
}

}  // namespace

TEST_CASE(upd_014_esp_image_checksum_uses_idf_sixteen_byte_alignment) {
    const auto image = image_with_one_segment(true);
    REQUIRE(firmware::core::valid_esp_application_image(image));
}

TEST_CASE(upd_014_esp_image_rejects_the_pre_padding_checksum_location) {
    const auto image = image_with_one_segment(false);
    REQUIRE(!firmware::core::valid_esp_application_image(image));
}

TEST_CASE(upd_014_esp_image_rejects_invalid_segment_bounds_and_checksum) {
    auto image = image_with_one_segment(true);
    image[28] = 0xFFU;
    image[29] = 0xFFU;
    image[30] = 0xFFU;
    image[31] = 0x7FU;
    REQUIRE(!firmware::core::valid_esp_application_image(image));

    image = image_with_one_segment(true);
    image[47] ^= 0x01U;
    REQUIRE(!firmware::core::valid_esp_application_image(image));
}
