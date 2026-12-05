# adx_test_plugin (phase_9.md §4.8): a CLAP and a VST3 plugin adX builds itself, so the
# sandbox's failure handling is tested against plugins whose misbehaviour is chosen,
# not hoped for. Both go to one directory the tests find through a compile definition.
set(adx_fixture_plugins "${CMAKE_BINARY_DIR}/fixtures/plugins")

add_library(adx_test_plugin_clap MODULE ClapTestPlugin.cpp)
target_link_libraries(adx_test_plugin_clap PRIVATE adx_clap)
target_compile_features(adx_test_plugin_clap PRIVATE cxx_std_20)

add_library(adx_test_plugin_vst3 MODULE Vst3TestPlugin.cpp)
target_link_libraries(adx_test_plugin_vst3 PRIVATE adx_vst3sdk)
target_compile_features(adx_test_plugin_vst3 PRIVATE cxx_std_20)

# VST2 (phase_21.md G7): one plugin per file, so a synth and an effect. Windows only,
# like adX's VST2 hosting. Built from adX's own ABI header.
set(adx_vst2_fixtures)
if(WIN32)
    foreach(kind synth effect)
        add_library(adx_test_plugin_vst2_${kind} MODULE Vst2TestPlugin.cpp)
        target_include_directories(adx_test_plugin_vst2_${kind} PRIVATE "${CMAKE_SOURCE_DIR}")
        target_compile_features(adx_test_plugin_vst2_${kind} PRIVATE cxx_std_20)
        list(APPEND adx_vst2_fixtures adx_test_plugin_vst2_${kind})
    endforeach()
    target_compile_definitions(adx_test_plugin_vst2_synth PRIVATE ADX_VST2_SYNTH)
endif()

foreach(target adx_test_plugin_clap adx_test_plugin_vst3 ${adx_vst2_fixtures})
    set_target_properties(${target} PROPERTIES
        PREFIX ""
        LIBRARY_OUTPUT_DIRECTORY "${adx_fixture_plugins}"
        LIBRARY_OUTPUT_DIRECTORY_DEBUG "${adx_fixture_plugins}"
        LIBRARY_OUTPUT_DIRECTORY_RELEASE "${adx_fixture_plugins}"
        LIBRARY_OUTPUT_DIRECTORY_RELWITHDEBINFO "${adx_fixture_plugins}"
        RUNTIME_OUTPUT_DIRECTORY "${adx_fixture_plugins}")
    if(MSVC)
        # Test scaffolding with deliberate faults in it: not held to adX's warnings.
        target_compile_options(${target} PRIVATE /W3)
    endif()
endforeach()
# A name each: one directory, and their import libraries and debug databases must not
# collide. The tests find them by target path.
set_target_properties(adx_test_plugin_clap PROPERTIES OUTPUT_NAME adx_test_plugin SUFFIX ".clap")
if(APPLE)
    # A Mac VST3 is a bundle: the SDK's loader opens it with CFBundle and calls its
    # bundleEntry. The binary is Contents/MacOS/adx_test_plugin_vst3.
    set_target_properties(adx_test_plugin_vst3 PROPERTIES
        OUTPUT_NAME adx_test_plugin_vst3 BUNDLE TRUE BUNDLE_EXTENSION vst3)
else()
    set_target_properties(adx_test_plugin_vst3 PROPERTIES
        OUTPUT_NAME adx_test_plugin_vst3 SUFFIX ".vst3")
endif()
