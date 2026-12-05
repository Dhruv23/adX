# adx_plugin_host_x86 (phase_21.md G2): the sandbox child built for 32-bit Windows, so
# adX loads 32-bit plugins the way FL Studio does. The same source as adx_plugin_host,
# compiled on its own: the child needs only the plugin modules, the protocol and the
# platform layer, not the engine, so this project lists exactly those and nothing else
# has to build for x86.
#
# Configured by tools/build_host_x86.py with the x86 MSVC toolchain. The CLAP headers and
# the VST3 SDK come from the 64-bit build's dependency cache (ADX_DEPS_DIR), so no second
# download.
cmake_minimum_required(VERSION 3.25)
project(adx_plugin_host_x86 LANGUAGES CXX)

if(NOT CMAKE_SIZEOF_VOID_P EQUAL 4)
    message(FATAL_ERROR "adx_plugin_host_x86 is the 32-bit child: configure it with the x86 toolchain")
endif()
if(NOT ADX_DEPS_DIR)
    message(FATAL_ERROR "ADX_DEPS_DIR: a 64-bit build's .deps/<preset> folder")
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

get_filename_component(adx_root "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(adx_plugin "${adx_root}/engine/plugin")
set(adx_vst3sdk_root "${ADX_DEPS_DIR}/vst3sdk")
set(adx_vst3_public "${adx_vst3sdk_root}/public.sdk/source")

add_library(adx_vst3sdk_x86 STATIC
    "${adx_vst3sdk_root}/pluginterfaces/base/coreiids.cpp"
    "${adx_vst3sdk_root}/pluginterfaces/base/funknown.cpp"
    "${adx_vst3sdk_root}/pluginterfaces/base/ustring.cpp"
    "${adx_vst3_public}/common/commoniids.cpp"
    "${adx_vst3_public}/common/commonstringconvert.cpp"
    "${adx_vst3_public}/common/memorystream.cpp"
    "${adx_vst3_public}/vst/vstinitiids.cpp"
    "${adx_vst3_public}/vst/utility/stringconvert.cpp"
    "${adx_vst3_public}/vst/hosting/eventlist.cpp"
    "${adx_vst3_public}/vst/hosting/hostclasses.cpp"
    "${adx_vst3_public}/vst/hosting/module.cpp"
    "${adx_vst3_public}/vst/hosting/module_win32.cpp"
    "${adx_vst3_public}/vst/hosting/parameterchanges.cpp"
    "${adx_vst3_public}/vst/hosting/pluginterfacesupport.cpp"
    "${adx_vst3_public}/vst/hosting/processdata.cpp"
)
target_include_directories(adx_vst3sdk_x86 SYSTEM PUBLIC "${adx_vst3sdk_root}")
target_compile_definitions(adx_vst3sdk_x86 PUBLIC
    $<$<CONFIG:Debug>:DEVELOPMENT=1> $<$<NOT:$<CONFIG:Debug>>:RELEASE=1>)
set_target_properties(adx_vst3sdk_x86 PROPERTIES CXX_STANDARD 17)
target_compile_options(adx_vst3sdk_x86 PRIVATE /W0)

add_executable(adx_plugin_host_x86
    "${adx_plugin}/Bridge/ChildMain.cpp"
    "${adx_plugin}/Bridge/AudioLink.cpp"
    "${adx_plugin}/Bridge/Protocol.cpp"
    "${adx_plugin}/Bridge/PlatformWin32.cpp"
    "${adx_plugin}/Bridge/EditorWindow.cpp"
    "${adx_plugin}/clap/ClapModule.cpp"
    "${adx_plugin}/vst2/Vst2Module.cpp"
    "${adx_plugin}/vst3/Vst3Module.cpp"
    "${adx_plugin}/Json.cpp"
    "${adx_plugin}/Module.cpp"
    "${adx_plugin}/PeFile.cpp"
    "${adx_plugin}/PluginDescriptor.cpp"
    "${adx_plugin}/StateBlob.cpp"
    "${adx_root}/engine/rt/RealtimeThread.cpp"
)
target_include_directories(adx_plugin_host_x86 PRIVATE "${adx_root}")
target_include_directories(adx_plugin_host_x86 SYSTEM PRIVATE "${ADX_DEPS_DIR}/clap-src/include")
target_compile_definitions(adx_plugin_host_x86 PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN
    _CRT_SECURE_NO_WARNINGS)
target_compile_options(adx_plugin_host_x86 PRIVATE /W3 /utf-8 /permissive-)
target_link_libraries(adx_plugin_host_x86 PRIVATE adx_vst3sdk_x86 ole32 user32 winmm avrt)

# The 32-bit VST2 test synth (phase_21.md G7, vst2_fixture_x86): the same source as the
# 64-bit fixture, so the test can compare the two children sample for sample.
add_library(adx_test_plugin_vst2_synth_x86 MODULE "${adx_root}/tests/fixtures/plugins/Vst2TestPlugin.cpp")
target_include_directories(adx_test_plugin_vst2_synth_x86 PRIVATE "${adx_root}")
target_compile_definitions(adx_test_plugin_vst2_synth_x86 PRIVATE ADX_VST2_SYNTH NOMINMAX
    _CRT_SECURE_NO_WARNINGS)
target_compile_options(adx_test_plugin_vst2_synth_x86 PRIVATE /W3)
set_target_properties(adx_test_plugin_vst2_synth_x86 PROPERTIES PREFIX "")
