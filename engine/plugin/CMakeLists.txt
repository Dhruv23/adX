target_sources(adx_engine_static PRIVATE
    Bridge/AudioLink.cpp
    Bridge/HostProcess.cpp
    Bridge/Protocol.cpp
    clap/ClapModule.cpp
    vst2/Vst2Module.cpp
    vst3/Vst3Module.cpp
    PeFile.cpp
    Json.cpp
    Module.cpp
    PluginBinding.cpp
    PluginCache.cpp
    PluginCore.cpp
    PluginDescriptor.cpp
    PluginHost.cpp
    PluginNode.cpp
    ProjectSync.cpp
    PluginInstrument.cpp
    Scanner.cpp
    StateBlob.cpp
)

# PRIVATE: the formats' headers are the sandbox's business. Nothing outside
# engine/plugin includes them.
target_link_libraries(adx_engine_static PRIVATE adx_clap adx_vst3sdk)

# The editor window and the OS pieces under the sandbox. Windows: Win32 and COM. A Mac:
# CFBundle for plugin bundles here; the Cocoa editor lives only in adx_plugin_host
# (phase_20.md 4.1, 4.6), so adx_engine stays free of Objective-C.
if(WIN32)
    target_sources(adx_engine_static PRIVATE Bridge/EditorWindow.cpp Bridge/PlatformWin32.cpp)
    target_link_libraries(adx_engine_static PRIVATE ole32 user32)
    set(adx_host_platform_libs ole32 user32)
else()
    target_sources(adx_engine_static PRIVATE Bridge/EditorWindowNone.cpp Bridge/PlatformDarwin.cpp)
    set(adx_host_platform_libs)
endif()
if(APPLE)
    target_link_libraries(adx_engine_static PRIVATE "-framework CoreFoundation")
endif()

# The sandbox child (phase_9.md §4.2, §4.3): the one executable engine/ builds besides
# the library, because a plugin must never be loaded into adX's own process. It links
# the engine for the plugin modules and the protocol; the linker keeps only what they
# reach.
add_executable(adx_plugin_host Bridge/ChildMain.cpp)
target_link_libraries(adx_plugin_host PRIVATE adx::engine adx_clap adx_vst3sdk
    ${adx_host_platform_libs})
adx_set_warnings(adx_plugin_host)
# A console subsystem: the protocol is its stdin and stdout. The window it would open
# is suppressed by CREATE_NO_WINDOW at spawn.

if(ADX_BUILD_BINDINGS)
    # Beside adx_engine.pyd in the wheel, where PluginHost looks for it.
    install(TARGETS adx_plugin_host DESTINATION .)
endif()
