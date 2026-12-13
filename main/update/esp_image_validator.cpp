/** @file @brief Implements bounded ESP image header, segment, and checksum validation. */
#include "esp_image_validator.hpp"

#include "core/update/esp_image.hpp"

namespace firmware::target {

bool EspImageValidator::valid_mainboard_image(
    firmware::core::BytesView image) const {
    return firmware::core::valid_esp_application_image(image);
}

}  // namespace firmware::target
