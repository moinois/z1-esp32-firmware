/** @file @brief Implements ASCII trimming, SD line parsing, and pre-decode token splitting. */
#include "core/configuration/configuration_syntax.hpp"

#include "core/protocol/text.hpp"

namespace firmware::core {
namespace {

// Reports whether a byte is one of the six ASCII whitespace characters.
bool is_ascii_whitespace(char character) {
    return character == ' ' || character == '\t' || character == '\n' ||
           character == '\r' || character == '\v' || character == '\f';
}

// Returns a view with ASCII whitespace removed from both ends.
std::string_view trim_ascii(std::string_view text) {
    while (!text.empty() && is_ascii_whitespace(text.front())) {
        text.remove_prefix(1U);
    }
    while (!text.empty() && is_ascii_whitespace(text.back())) {
        text.remove_suffix(1U);
    }
    return text;
}

}  // namespace

std::uint16_t configuration_hash(std::string_view text) {
    std::uint16_t value = 0U;
    for (const unsigned char byte : text) {
        value = static_cast<std::uint16_t>(value * 33U + byte);
    }
    return value;
}

std::optional<ConfigurationEntry> parse_sd_config_line(std::string_view line) {
    if (line.empty() || line.front() == ';' || line.front() == '\n' ||
        line.front() == '\r') {
        return std::nullopt;
    }

    const std::size_t terminator = line.find_first_of("\r\n");
    if (terminator != std::string_view::npos) {
        line = line.substr(0U, terminator);
    }

    std::size_t delimiter = line.find('=');
    bool space_delimiter = false;
    if (delimiter == std::string_view::npos) {
        delimiter = line.find(' ');
        space_delimiter = true;
    }
    if (delimiter == std::string_view::npos) {
        return std::nullopt;
    }

    std::string_view key = line.substr(0U, delimiter);
    if (key.size() > 63U) key = key.substr(0U, 63U);
    while (!key.empty() && (key.back() == ' ' || key.back() == '\t')) {
        key.remove_suffix(1U);
    }

    std::string_view value = line.substr(delimiter + 1U);
    while (!value.empty() && value.front() == ' ') value.remove_prefix(1U);
    if (!space_delimiter) {
        while (!value.empty() && value.front() == '\t') value.remove_prefix(1U);
    }
    const std::size_t comment = value.find('#');
    if (comment != std::string_view::npos) {
        value = value.substr(0U, comment);
    }
    while (value.size() >= 2U && is_ascii_whitespace(value.back())) {
        value.remove_suffix(1U);
    }
    if (value.size() > 255U) value = value.substr(0U, 255U);
    return ConfigurationEntry{
        std::string(key),
        std::string(value),
    };
}

std::optional<ConfigurationValidationError> validate_sd_configuration(
    std::string_view content) {
    std::size_t cursor = 0U;
    std::size_t line_number = 1U;
    while (cursor < content.size()) {
        const std::size_t newline = content.find('\n', cursor);
        const std::size_t line_end =
            newline == std::string_view::npos ? content.size() : newline;
        std::string_view line = content.substr(cursor, line_end - cursor);
        if (!line.empty() && line.back() == '\r') {
            line.remove_suffix(1U);
        }

        if (line.find('\0') != std::string_view::npos) {
            return ConfigurationValidationError{line_number,
                                                "NUL bytes are not accepted"};
        }
        if (line.find('\r') != std::string_view::npos) {
            return ConfigurationValidationError{
                line_number, "Carriage return is only accepted before line feed"};
        }
        if (line.size() > 511U) {
            return ConfigurationValidationError{
                line_number, "Line exceeds the 511-byte configuration read bound"};
        }

        std::string_view visible = line;
        while (!visible.empty() &&
               (visible.front() == ' ' || visible.front() == '\t')) {
            visible.remove_prefix(1U);
        }
        if (!visible.empty() && visible.front() != '#' &&
            visible.front() != ';') {
            std::size_t delimiter = line.find('=');
            const bool equals_delimiter = delimiter != std::string_view::npos;
            if (!equals_delimiter) {
                delimiter = line.find(' ');
            }
            if (delimiter == std::string_view::npos) {
                return ConfigurationValidationError{
                    line_number, "Setting has no equals or space delimiter"};
            }
            const auto parsed = parse_sd_config_line(line);
            if (!parsed.has_value()) {
                return ConfigurationValidationError{
                    line_number,
                    "Setting is not accepted by the configuration parser"};
            }

            std::string_view key = line.substr(0U, delimiter);
            while (!key.empty() &&
                   (key.back() == ' ' || key.back() == '\t')) {
                key.remove_suffix(1U);
            }
            if (key.empty()) {
                return ConfigurationValidationError{line_number,
                                                    "Setting key is empty"};
            }
            if (key.size() > 63U) {
                return ConfigurationValidationError{
                    line_number, "Setting key exceeds 63 bytes"};
            }

            std::string_view value = line.substr(delimiter + 1U);
            while (!value.empty() && value.front() == ' ') {
                value.remove_prefix(1U);
            }
            if (equals_delimiter) {
                while (!value.empty() && value.front() == '\t') {
                    value.remove_prefix(1U);
                }
            }
            const std::size_t comment = value.find('#');
            if (comment != std::string_view::npos) {
                value = value.substr(0U, comment);
            }
            while (value.size() >= 2U && is_ascii_whitespace(value.back())) {
                value.remove_suffix(1U);
            }
            if (value.size() > 255U) {
                return ConfigurationValidationError{
                    line_number, "Setting value exceeds 255 bytes"};
            }
        }

        if (newline == std::string_view::npos) break;
        cursor = newline + 1U;
        ++line_number;
    }
    return std::nullopt;
}

std::optional<ConfigurationEntry> parse_live_config_chunk(BytesView chunk) {
    if (chunk.size() == 0U || chunk[0] == ';' || chunk[0] == '\n' ||
        chunk[0] == '\r') {
        return std::nullopt;
    }
    const std::string_view text(
        reinterpret_cast<const char*>(chunk.data()), chunk.size());
    const std::size_t delimiter = text.find('=');
    if (delimiter == std::string_view::npos) {
        return std::nullopt;
    }
    const std::string_view key = trim_ascii(text.substr(0U, delimiter));
    if (key.empty()) {
        return std::nullopt;
    }
    const std::string_view value = trim_ascii(text.substr(delimiter + 1U));
    return ConfigurationEntry{
        std::string(key),
        std::string(value),
    };
}

std::vector<std::string> parse_configuration_tokens(
    BytesView argument, std::size_t maximum_tokens) {
    std::vector<std::string> tokens;
    tokens.reserve(maximum_tokens);
    std::size_t cursor = 0U;
    while (cursor < argument.size() && tokens.size() < maximum_tokens) {
        while (cursor < argument.size() && argument[cursor] == ' ') {
            ++cursor;
        }
        if (cursor == argument.size()) {
            break;
        }
        std::size_t end = cursor;
        while (end < argument.size() && argument[end] != ' ') {
            ++end;
        }
        tokens.push_back(decode_escaped(
            {argument.data() + cursor, end - cursor}));
        cursor = end;
    }
    return tokens;
}

std::string rewrite_sd_configuration(std::string_view content,
                                     std::string_view key,
                                     std::string_view value) {
    std::string rewritten;
    bool replaced = false;
    std::size_t cursor = 0U;
    while (cursor < content.size()) {
        const std::size_t newline = content.find('\n', cursor);
        const std::size_t line_end =
            newline == std::string_view::npos ? content.size() : newline;
        std::string_view line = content.substr(cursor, line_end - cursor);
        if (!line.empty() && line.back() == '\r') {
            line.remove_suffix(1U);
        }

        std::size_t delimiter = line.find('=');
        if (delimiter == std::string_view::npos) {
            delimiter = line.find(' ');
        }
        const bool matches = delimiter != std::string_view::npos &&
                             trim_ascii(line.substr(0U, delimiter)) == key;
        if (matches) {
            std::size_t value_start = delimiter + 1U;
            while (value_start < line.size() &&
                   is_ascii_whitespace(line[value_start])) {
                ++value_start;
            }
            std::size_t suffix_start = line.size();
            if (line.find('#', value_start) != std::string_view::npos) {
                suffix_start = value_start;
                while (suffix_start < line.size() &&
                       !is_ascii_whitespace(line[suffix_start]) &&
                       line[suffix_start] != '#') {
                    ++suffix_start;
                }
            }
            rewritten.append(key);
            rewritten.push_back(line[delimiter]);
            rewritten.append(value);
            rewritten.append(line.substr(suffix_start));
            rewritten.push_back('\n');
            replaced = true;
        } else {
            const std::size_t original_end =
                newline == std::string_view::npos ? line_end : newline + 1U;
            rewritten.append(content.substr(cursor, original_end - cursor));
        }
        if (newline == std::string_view::npos) {
            break;
        }
        cursor = newline + 1U;
    }

    if (!replaced) {
        if (!rewritten.empty() && rewritten.back() != '\n') {
            rewritten.push_back('\n');
        }
        rewritten.append(key);
        rewritten.push_back(' ');
        rewritten.append(value);
        rewritten.push_back('\n');
    }
    return rewritten;
}

}  // namespace firmware::core
