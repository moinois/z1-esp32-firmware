/** @file @brief Declares aggregate update loading, validation, and exact failure effects. */
#pragma once

#include "core/protocol/bytes.hpp"
#include "core/update/update_package.hpp"

#include <cstdint>
#include <optional>
#include <memory>
#include <initializer_list>
#include <string_view>

namespace firmware::application {

/// Distinguishes absent, nondestructive, and destructive aggregate read results.
enum class UpdateLoadFailure {
    none,
    absent,
    allocation,
    short_read,
};

/// Explicitly fallible contiguous ownership for a complete aggregate image.
class UpdateBytes {
public:
    UpdateBytes() = default;
    UpdateBytes(core::ByteVector bytes);
    UpdateBytes(std::initializer_list<std::uint8_t> bytes);
    static std::optional<UpdateBytes> allocate(std::size_t size);
    std::uint8_t* data() { return data_.get(); }
    const std::uint8_t* data() const { return data_.get(); }
    std::size_t size() const { return size_; }
    operator core::BytesView() const { return {data(), size()}; }
private:
    explicit UpdateBytes(std::size_t size, std::unique_ptr<std::uint8_t[]> data)
        : data_(std::move(data)), size_(size) {}
    std::unique_ptr<std::uint8_t[]> data_;
    std::size_t size_ = 0U;
};

/// Holds a complete aggregate or the exact stage at which loading failed.
struct UpdateLoadResult {
    UpdateLoadFailure failure;
    UpdateBytes bytes;
};

/// Holds one fully validated aggregate and its decoded metadata.
struct ValidatedUpdatePackage {
    core::UpdateHeader header;
    UpdateBytes bytes;
};

/// Isolates validation policy from storage, phase state, hosts, and ESP images.
class UpdateValidationPort {
public:
    /// Enables safe destruction through a substituted validation adapter.
    virtual ~UpdateValidationPort() = default;

    /// Best-effort removes the exact partial aggregate path.
    virtual void remove_partial(std::string_view path) = 0;

    /// Best-effort clears FAT attributes before opening the aggregate.
    virtual void clear_attributes(std::string_view path) = 0;

    /// Loads the complete aggregate or classifies its failure stage.
    virtual UpdateLoadResult load_aggregate(std::string_view path) = 0;

    /// Clears persisted prior-failure state after a successful open.
    virtual void aggregate_opened() = 0;

    /// Best-effort removes an aggregate after a destructive validation error.
    virtual void remove_aggregate(std::string_view path) = 0;

    /// Publishes volatile update phase 3.
    virtual void publish_error() = 0;

    /// Requests the shared rate-limited damaged-package broadcast.
    virtual void broadcast_validation_error(
        std::uint64_t now_milliseconds) = 0;

    /// Sends one exact packet toward the controller.
    virtual void send_controller_packet(std::uint8_t type,
                                        core::BytesView payload) = 0;

    /// Reports whether a staged controller image already owns the reset handoff.
    virtual bool staged_controller_exists() const = 0;

    /// Delegates structural bootable-image validation to the ESP32-S3 adapter.
    virtual bool valid_mainboard_image(core::BytesView image) = 0;

    /// Emits the ordered diagnostics for one fully validated aggregate header.
    virtual void report_valid_header(const core::UpdateHeader& header,
                                     core::BytesView encoded_header) = 0;
};

/// Orchestrates one aggregate cleanup, load, and validation operation.
class UpdateValidationService {
public:
    /// Binds validation ordering to replaceable storage and state adapters.
    explicit UpdateValidationService(UpdateValidationPort& port);

    /// Returns one validated package or applies the exact selected failure path.
    std::optional<ValidatedUpdatePackage> validate(
        std::uint64_t now_milliseconds);

private:
    /// Applies broadcast, deletion, and phase publication for format errors.
    void reject_format(std::uint64_t now_milliseconds);

    UpdateValidationPort& port_;
};

}  // namespace firmware::application
