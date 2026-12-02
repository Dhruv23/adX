// adx-thread: main
//
// The editor window where there is no native one yet (phase_20.md §3 step 4): create()
// fails, so openEditor() reports no editor and adX shows the generic one. On a Mac the
// floating NSPanel (EditorWindowMac.mm, step 5) replaces this file in adx_plugin_host.
#include "engine/plugin/Bridge/EditorWindow.h"

namespace adx::plugin::bridge {

EditorWindow::~EditorWindow() {
    destroy();
}

bool EditorWindow::create(const char* title, std::uint32_t width, std::uint32_t height) {
    static_cast<void>(title);
    static_cast<void>(width);
    static_cast<void>(height);
    return false;
}

void EditorWindow::resize(std::uint32_t width, std::uint32_t height) noexcept {
    static_cast<void>(width);
    static_cast<void>(height);
}

void EditorWindow::show() noexcept {}

void EditorWindow::destroy() noexcept {
    m_window = nullptr;
}

void pumpMessages() noexcept {}

} // namespace adx::plugin::bridge
