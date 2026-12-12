# Loads the four authoritative firmware version fields and generates a C++ header.
set(Z1_FIRMWARE_VERSION_CONFIG
    "${CMAKE_CURRENT_SOURCE_DIR}/firmware-version.conf")
file(STRINGS "${Z1_FIRMWARE_VERSION_CONFIG}" Z1_FIRMWARE_VERSION_LINES)

set(Z1_FIRMWARE_VERSION_KEYS
    VERSION_MAJOR VERSION_MINOR VERSION_REVISION VERSION_COMMUNITY)
foreach(Z1_VERSION_LINE IN LISTS Z1_FIRMWARE_VERSION_LINES)
    if(Z1_VERSION_LINE MATCHES "^[ \t]*($|#)")
        continue()
    endif()
    if(NOT Z1_VERSION_LINE MATCHES "^([A-Z_]+)=([^ \t]+)$")
        message(FATAL_ERROR
            "Invalid firmware version configuration line: ${Z1_VERSION_LINE}")
    endif()
    set(Z1_VERSION_KEY "${CMAKE_MATCH_1}")
    set(Z1_VERSION_VALUE "${CMAKE_MATCH_2}")
    if(NOT Z1_VERSION_KEY IN_LIST Z1_FIRMWARE_VERSION_KEYS)
        message(FATAL_ERROR
            "Unknown firmware version configuration key: ${Z1_VERSION_KEY}")
    endif()
    if(DEFINED Z1_CONFIG_${Z1_VERSION_KEY})
        message(FATAL_ERROR
            "Duplicate firmware version configuration key: ${Z1_VERSION_KEY}")
    endif()
    set(Z1_CONFIG_${Z1_VERSION_KEY} "${Z1_VERSION_VALUE}")
endforeach()

foreach(Z1_VERSION_KEY IN LISTS Z1_FIRMWARE_VERSION_KEYS)
    if(NOT DEFINED Z1_CONFIG_${Z1_VERSION_KEY})
        message(FATAL_ERROR
            "Missing firmware version configuration key: ${Z1_VERSION_KEY}")
    endif()
endforeach()

foreach(Z1_VERSION_KEY IN ITEMS VERSION_MAJOR VERSION_MINOR VERSION_REVISION)
    if(NOT Z1_CONFIG_${Z1_VERSION_KEY} MATCHES "^(0|[1-9][0-9]*)$")
        message(FATAL_ERROR "${Z1_VERSION_KEY} must be an unsigned decimal byte")
    endif()
    if(Z1_CONFIG_${Z1_VERSION_KEY} GREATER 255)
        message(FATAL_ERROR "${Z1_VERSION_KEY} must fit in one byte")
    endif()
endforeach()

if(NOT Z1_CONFIG_VERSION_COMMUNITY MATCHES "^(true|false)$")
    message(FATAL_ERROR "VERSION_COMMUNITY must be true or false")
endif()

set(Z1_FIRMWARE_VERSION_MAJOR "${Z1_CONFIG_VERSION_MAJOR}")
set(Z1_FIRMWARE_VERSION_MINOR "${Z1_CONFIG_VERSION_MINOR}")
set(Z1_FIRMWARE_VERSION_REVISION "${Z1_CONFIG_VERSION_REVISION}")
set(Z1_FIRMWARE_VERSION_TEXT
    "${Z1_FIRMWARE_VERSION_MAJOR}.${Z1_FIRMWARE_VERSION_MINOR}.${Z1_FIRMWARE_VERSION_REVISION}")
math(EXPR Z1_FIRMWARE_VERSION_ENCODED
    "(${Z1_FIRMWARE_VERSION_MAJOR} << 16) | (${Z1_FIRMWARE_VERSION_MINOR} << 8) | ${Z1_FIRMWARE_VERSION_REVISION}"
    OUTPUT_FORMAT HEXADECIMAL)

set(Z1_FIRMWARE_VERSION_COMMUNITY "${Z1_CONFIG_VERSION_COMMUNITY}")
if(DEFINED Z1_VERSION_COMMUNITY_OVERRIDE)
    if(Z1_VERSION_COMMUNITY_OVERRIDE)
        set(Z1_FIRMWARE_VERSION_COMMUNITY true)
    else()
        set(Z1_FIRMWARE_VERSION_COMMUNITY false)
    endif()
endif()
set(Z1_FIRMWARE_VERSION_COMMUNITY_CPP
    "${Z1_FIRMWARE_VERSION_COMMUNITY}")

file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/generated")
configure_file(
    "${CMAKE_CURRENT_SOURCE_DIR}/cmake/firmware_version_config.hpp.in"
    "${CMAKE_BINARY_DIR}/generated/z1_firmware_version_config.hpp"
    @ONLY)
