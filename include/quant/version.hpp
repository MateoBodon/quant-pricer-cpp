/// @file
/// Source version information.
#pragma once

#include <string>

namespace quant {

/// Project semantic version components
constexpr int kVersionMajor = 0;
/// Minor version
constexpr int kVersionMinor = 4;
/// Patch version
constexpr int kVersionPatch = 0;

/// Return major.minor.patch. To distinguish development builds, also record the source commit.
inline std::string version_string() {
    return std::to_string(kVersionMajor) + "." + std::to_string(kVersionMinor) + "." +
           std::to_string(kVersionPatch);
}

} // namespace quant
