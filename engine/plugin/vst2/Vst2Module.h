// adx-thread: main
//
// VST 2.4 hosting (phase_21.md G1), in the sandbox child: a plugin DLL's entry point and
// an Instance over one AEffect. VST2 has one plugin per file (shell plugins aside, which
// adX does not open).
#pragma once

#include <memory>
#include <string>

#include "engine/plugin/Instance.h"

namespace adx::plugin::vst2 {

[[nodiscard]] std::unique_ptr<Module> loadVst2(const std::string& path, std::string& error);

} // namespace adx::plugin::vst2
