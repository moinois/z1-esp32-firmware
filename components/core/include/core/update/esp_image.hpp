/** @file @brief Validates the bounded structure and checksum of an ESP app image. */
#pragma once

#include "core/protocol/bytes.hpp"

namespace firmware::core {

/** Returns true when every ESP image segment and its aligned checksum are valid. */
bool valid_esp_application_image(BytesView image);

}  // namespace firmware::core
