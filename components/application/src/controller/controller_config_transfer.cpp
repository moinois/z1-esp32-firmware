/** @file @brief Implements configuration record selection and aggregation for the controller. */
#include "application/controller/controller_config_transfer.hpp"

#include "application/controller/controller_transfer.hpp"
#include "core/protocol/protocol_constants.hpp"

#include <algorithm>
#include <utility>

namespace firmware::application {
namespace {

constexpr std::size_t minimum_remaining_space = 80U;
constexpr std::size_t maximum_untruncated_record_size = 64U;
constexpr std::size_t truncated_record_size = maximum_untruncated_record_size - 1U;

// Reports whether a chunk is selectable as controller configuration content.
bool eligible_record(const ControllerConfigurationRead& read) {
    const auto& text = read.observed_text;
    if (text.size() <= 2U || text.front() == '#' || text.front() == '*') {
        return false;
    }
    return text.back() == '\n' || read.observed_end_of_file;
}

// Normalizes the LPC delimiter and applies its maximum-length transformation.
core::ByteVector transform_record(const core::ByteVector& record) {
    core::ByteVector transformed;
    if (record.size() <= maximum_untruncated_record_size) {
        transformed = record;
    } else {
        transformed.assign(record.begin(),
                           record.begin() + truncated_record_size);
        transformed.push_back('\n');
    }
    const auto delimiter =
        std::find(transformed.begin(), transformed.end(), '=');
    if (delimiter != transformed.end()) {
        *delimiter = ' ';
    }
    return transformed;
}

}  // namespace

void ControllerConfigTransfer::handle(const core::Frame& frame, ControllerConfigPort& port) {
    switch (transfer_operation(frame.type)) {
        case TransferOperation::start:
            handle_start(port);
            break;
        case TransferOperation::geometry:
            handle_geometry(frame.payload, port);
            break;
        case TransferOperation::data:
            handle_data(frame.payload, port);
            break;
        case TransferOperation::complete:
        case TransferOperation::cancel:
            finish();
            break;
        case TransferOperation::unknown:
            break;
    }
}

void ControllerConfigTransfer::handle_start(ControllerConfigPort& port) {
    const bool acknowledgement_sent = port.send(make_transfer_reply(
        core::protocol::configuration_family, core::protocol::transfer_start));
    const bool available = port.configuration_available();
    if (available) {
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::start));
        active_ = true;
    }
    if (!acknowledgement_sent || !available) {
        if (!available) port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::missing_content));
        report_error(port);
    }
}

void ControllerConfigTransfer::handle_geometry(core::BytesView payload,
                                               ControllerConfigPort& port) {
    if (!parse_transfer_geometry(payload).has_value()) {
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::short_layout));
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::layout));
        report_error(port);
        return;
    }
    const auto reads =
        port.read_configuration_lines(controller_transfer_chunk_size);
    if (!reads.has_value()) {
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::data_open_failure));
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::layout));
        report_error(port);
        return;
    }

    frame_count_ = static_cast<std::uint32_t>(std::count_if(
        reads->begin(), reads->end(), [](const ControllerConfigurationRead& read) {
            return read.observed_text.size() > 2U;
        }));
    frame_data_size_ = controller_transfer_frame_data_size;
    if (!port.send(make_transfer_reply(core::protocol::configuration_family,
                                       core::protocol::transfer_geometry,
                                       encode_transfer_geometry(frame_count_,
                                        controller_transfer_frame_data_size)))) {
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::layout_reply_failure));
        report_error(port);
    }
    port.diagnose(controller_transfer_diagnostic(
        ControllerTransferFamily::configuration,
        ControllerTransferDiagnosticEvent::layout));
}

void ControllerConfigTransfer::handle_data(core::BytesView payload,
                                           ControllerConfigPort& port) {
    port.diagnose(controller_transfer_diagnostic(
        ControllerTransferFamily::configuration,
        ControllerTransferDiagnosticEvent::data));
    const auto request = parse_transfer_data_request(payload);
    if (!request.has_value()) {
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::short_data));
        report_error(port);
        return;
    }
    port.diagnose(controller_transfer_diagnostic(
        ControllerTransferFamily::configuration,
        ControllerTransferDiagnosticEvent::data_request, request->index));
    if (frame_data_size_ == 0U) {
        return;
    }
    const auto reads =
        port.read_configuration_lines(controller_transfer_chunk_size);
    if (!reads.has_value()) {
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::data_open_failure));
        report_error(port);
        return;
    }

    std::vector<core::ByteVector> records;
    for (const auto& read : *reads) {
        if (eligible_record(read)) {
            records.push_back(transform_record(read.observed_text));
        }
    }

    const std::size_t skip = request->index <= 1U ? 0U : request->index;
    core::ByteVector data;
    for (std::size_t index = skip; index < records.size(); ++index) {
        data.insert(data.end(), records[index].begin(), records[index].end());
        if (controller_transfer_frame_data_size - data.size() <
            minimum_remaining_space) {
            break;
        }
    }
    if (data.empty()) {
        return;
    }
    if (data.size() < controller_transfer_frame_data_size) {
        data.push_back('\n');
    }

    const std::size_t response_size = request->wire_index.size() + data.size();
    if (!port.response_data_memory_available(response_size)) {
        port.diagnose(controller_transfer_diagnostic(
            ControllerTransferFamily::configuration,
            ControllerTransferDiagnosticEvent::frame_data_allocation_failure));
        report_error(port);
        return;
    }

    core::ByteVector response = request->wire_index;
    response.insert(response.end(), data.begin(), data.end());
    if (!port.send(make_transfer_reply(core::protocol::configuration_family,
                                       core::protocol::transfer_data,
                                       std::move(response)))) {
        report_error(port);
    }
}

void ControllerConfigTransfer::finish() {
    active_ = false;
    frame_count_ = 0U;
    frame_data_size_ = 0U;
}

void ControllerConfigTransfer::report_error(ControllerConfigPort& port) {
    port.send(make_transfer_reply(core::protocol::configuration_family,
                                  core::protocol::transfer_cancel));
}

bool ControllerConfigTransfer::active() const {
    return active_;
}

std::uint32_t ControllerConfigTransfer::frame_count() const {
    return frame_count_;
}

std::uint16_t ControllerConfigTransfer::frame_data_size() const {
    return frame_data_size_;
}

}  // namespace firmware::application
