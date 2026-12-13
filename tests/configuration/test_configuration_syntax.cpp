// Verifies SD configuration lines and literal-space command tokenization.
#include "test.hpp"

#include "core/configuration/configuration_syntax.hpp"

#include <string>
#include <vector>

using firmware::core::ByteVector;

TEST_CASE(cfg_002_sd_chunks_skip_only_normative_leading_control_bytes) {
    REQUIRE(!firmware::core::parse_sd_config_line("; ignored = value").has_value());
    REQUIRE(!firmware::core::parse_sd_config_line("\nkey=value").has_value());
    REQUIRE(!firmware::core::parse_sd_config_line("\rkey=value").has_value());

    const auto parsed = firmware::core::parse_sd_config_line(" \tkey \t = value\rignored");
    REQUIRE(parsed.has_value());
    REQUIRE_EQ(parsed->key, std::string(" \tkey"));
    REQUIRE_EQ(parsed->value, std::string("value"));
}

TEST_CASE(cfg_002_and_003_sd_lines_prefer_equals_or_use_first_space_and_strip_comment) {
    const auto equals = firmware::core::parse_sd_config_line(
        " key with space = first # ignored = later ");
    REQUIRE(equals.has_value());
    REQUIRE_EQ(equals->key, std::string(" key with space"));
    REQUIRE_EQ(equals->value, std::string("first"));

    const auto space = firmware::core::parse_sd_config_line(
        "key    value with spaces # ignored ");
    REQUIRE(space.has_value());
    REQUIRE_EQ(space->key, std::string("key"));
    REQUIRE_EQ(space->value, std::string("value with spaces"));
}

TEST_CASE(cfg_002_and_003_sd_chunks_apply_legacy_bounds_and_whitespace) {
    const auto equals = firmware::core::parse_sd_config_line(
        std::string(70U, 'k') + "=\t  " + std::string(300U, 'v'));
    REQUIRE(equals.has_value());
    REQUIRE_EQ(equals->key.size(), 63U);
    REQUIRE_EQ(equals->value.size(), 255U);

    const auto space = firmware::core::parse_sd_config_line("key \tvalue  ");
    REQUIRE(space.has_value());
    REQUIRE_EQ(space->value, std::string("\tvalue"));

    const auto retained_whitespace =
        firmware::core::parse_sd_config_line("key \t  ");
    REQUIRE(retained_whitespace.has_value());
    REQUIRE_EQ(retained_whitespace->value, std::string("\t"));
}

TEST_CASE(project_webui_raw_configuration_validation_accepts_lossless_text) {
    const auto result = firmware::core::validate_sd_configuration(
        "# User notes\r\n"
        "; legacy comment\n"
        "\n"
        "NAME=Z1 # retained comment\n"
        "RATE 1200\n"
        "DUPLICATE first\n"
        "DUPLICATE second\n");
    REQUIRE(!result.has_value());
}

TEST_CASE(project_webui_raw_configuration_validation_reports_physical_line) {
    const auto missing_delimiter = firmware::core::validate_sd_configuration(
        "GOOD value\nBROKEN\nLATER value\n");
    REQUIRE(missing_delimiter.has_value());
    REQUIRE_EQ(missing_delimiter->line_number, 2U);
    REQUIRE_EQ(missing_delimiter->reason,
               std::string("Setting has no equals or space delimiter"));

    const auto oversized_key = firmware::core::validate_sd_configuration(
        "GOOD value\n" + std::string(64U, 'K') + "=value\n");
    REQUIRE(oversized_key.has_value());
    REQUIRE_EQ(oversized_key->line_number, 2U);
    REQUIRE_EQ(oversized_key->reason,
               std::string("Setting key exceeds 63 bytes"));

    const auto oversized_value = firmware::core::validate_sd_configuration(
        "GOOD value\nKEY=" + std::string(256U, 'V') + "\n");
    REQUIRE(oversized_value.has_value());
    REQUIRE_EQ(oversized_value->line_number, 2U);
    REQUIRE_EQ(oversized_value->reason,
               std::string("Setting value exceeds 255 bytes"));
}

TEST_CASE(project_webui_raw_configuration_validation_rejects_embedded_control_bytes) {
    const auto embedded_cr = firmware::core::validate_sd_configuration(
        "GOOD value\nKEY=value\rother\n");
    REQUIRE(embedded_cr.has_value());
    REQUIRE_EQ(embedded_cr->line_number, 2U);

    const std::string nul_content("GOOD value\nKEY=before\0after\n", 28U);
    const auto embedded_nul =
        firmware::core::validate_sd_configuration(nul_content);
    REQUIRE(embedded_nul.has_value());
    REQUIRE_EQ(embedded_nul->line_number, 2U);
}

TEST_CASE(cfg_010_tokens_split_on_literal_spaces_before_escape_decoding) {
    const ByteVector argument{' ', 's', 'd', ' ', 'm', 'y', 0x01U, 'k', 'e', 'y',
                              ' ', 'i', 'g', 'n', 'o', 'r', 'e', 'd'};
    const auto tokens = firmware::core::parse_configuration_tokens(argument, 2U);

    REQUIRE_EQ(tokens.size(), 2U);
    REQUIRE_EQ(tokens[0], std::string("sd"));
    REQUIRE_EQ(tokens[1], std::string("my key"));
}

TEST_CASE(cfg_010_tabs_and_control_whitespace_remain_inside_tokens) {
    const ByteVector argument{' ', 'l', 'i', 'v', 'e', '\t', 'k', 'e', 'y',
                              '\r', '\n', '\v', '\f'};
    const auto tokens = firmware::core::parse_configuration_tokens(argument, 3U);

    REQUIRE_EQ(tokens.size(), 1U);
    REQUIRE_EQ(tokens[0], std::string("live\tkey\r\n\v\f"));
}

TEST_CASE(cfg_010_each_token_stops_at_its_first_nul_and_extra_tokens_are_ignored) {
    const ByteVector argument{' ', 's', 'd', 0U, 'x', ' ', 'k', 'e', 'y',
                              ' ', 'v', 'a', 'l', 'u', 'e', ' ', 'e', 'x', 't', 'r', 'a'};
    const auto tokens = firmware::core::parse_configuration_tokens(argument, 3U);

    REQUIRE_EQ(tokens,
               std::vector<std::string>({"sd", "key", "value"}));
}
