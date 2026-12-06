"""Drive the production executable externally and measure its Windows process."""

import ctypes as ct
import os
import subprocess
from ctypes import wintypes as w
from pathlib import Path
from time import perf_counter, sleep

from PIL import ImageColor, ImageGrab

from minesweeper.desktop.theme import LIGHT
from minesweeper.version import APP_NAME
from release.windows.runtime_redist import DLL_NAME


def bind(dll, name, result, *arguments):
    call = getattr(dll, name)
    call.restype = result
    call.argtypes = list(arguments)
    return call


user32, kernel32, psapi, advapi = (ct.WinDLL(name, use_last_error=True)
                                for name in ("user32", "kernel32", "psapi", "advapi32"))
enum_callback = ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
enum_windows = bind(user32, "EnumWindows", w.BOOL, enum_callback, w.LPARAM)
visible = bind(user32, "IsWindowVisible", w.BOOL, w.HWND)
window_text = bind(user32, "GetWindowTextW", ct.c_int, w.HWND, w.LPWSTR, ct.c_int)
window_pid = bind(user32, "GetWindowThreadProcessId", w.DWORD, w.HWND, ct.POINTER(w.DWORD))
client_rect = bind(user32, "GetClientRect", w.BOOL, w.HWND, ct.POINTER(w.RECT))
window_rect = bind(user32, "GetWindowRect", w.BOOL, w.HWND, ct.POINTER(w.RECT))
to_screen = bind(user32, "ClientToScreen", w.BOOL, w.HWND, ct.POINTER(w.POINT))
set_foreground = bind(user32, "SetForegroundWindow", w.BOOL, w.HWND)
get_foreground = bind(user32, "GetForegroundWindow", w.HWND)
attach_input = bind(user32, "AttachThreadInput", w.BOOL, w.DWORD, w.DWORD, w.BOOL)
peek_message = bind(user32, "PeekMessageW", w.BOOL, ct.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT)
current_thread = bind(kernel32, "GetCurrentThreadId", w.DWORD)
window_position = bind(user32, "SetWindowPos", w.BOOL, w.HWND, w.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, w.UINT)
send_message = bind(user32, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
set_cursor = bind(user32, "SetCursorPos", w.BOOL, ct.c_int, ct.c_int)
get_cursor = bind(user32, "GetCursorPos", w.BOOL, ct.POINTER(w.POINT))
mouse_event = bind(user32, "mouse_event", None, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.WPARAM)
open_process = bind(kernel32, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
close_handle = bind(kernel32, "CloseHandle", w.BOOL, w.HANDLE)
process_image = bind(kernel32, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, ct.POINTER(w.DWORD))
enum_modules = bind(psapi, "EnumProcessModules", w.BOOL, w.HANDLE, ct.POINTER(w.HMODULE), w.DWORD, ct.POINTER(w.DWORD))
module_name = bind(psapi, "GetModuleFileNameExW", w.DWORD, w.HANDLE, w.HMODULE, w.LPWSTR, w.DWORD)
open_token = bind(advapi, "OpenProcessToken", w.BOOL, w.HANDLE, w.DWORD, ct.POINTER(w.HANDLE))
token_info = bind(advapi, "GetTokenInformation", w.BOOL, w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, ct.POINTER(w.DWORD))


class MemoryCounters(ct.Structure):
    _fields_ = [(name, kind) for name, kind in (
        ("size", w.DWORD), ("faults", w.DWORD), ("peak", ct.c_size_t), ("working_set", ct.c_size_t),
        ("quota_peak_paged", ct.c_size_t), ("quota_paged", ct.c_size_t),
        ("quota_peak_nonpaged", ct.c_size_t), ("quota_nonpaged", ct.c_size_t),
        ("pagefile", ct.c_size_t), ("peak_pagefile", ct.c_size_t),
    )]


get_memory = bind(psapi, "GetProcessMemoryInfo", w.BOOL, w.HANDLE, ct.POINTER(MemoryCounters), w.DWORD)


def sanitized_environment():
    """Use the Windows system path and let the bundle locate its own runtime."""
    excluded = ("PYTHON", "TCL", "TK_", "VIRTUAL_ENV", "_PYI", "PYINSTALLER", "CONDA")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(excluded)}
    system = Path(os.environ["SystemRoot"])
    env["PATH"] = os.pathsep.join((str(system / "System32"), str(system)))
    return env


def check(ok):
    if not ok:
        raise ct.WinError(ct.get_last_error())


def windows(expected_title=APP_NAME):
    found = {}
    title = ct.create_unicode_buffer(256)

    @enum_callback
    def collect(window, _):
        if visible(window) and window_text(window, title, len(title)) and title.value == expected_title:
            pid = w.DWORD()
            window_pid(window, ct.byref(pid))
            found[window] = pid.value
        return True

    enum_windows(collect, 0)
    return found


def window_for(process, command, previous, child, expected_title=APP_NAME):
    deadline = perf_counter() + 15
    while perf_counter() < deadline:
        for window, pid in windows(expected_title).items():
            if window in previous:
                continue
            if pid == process.pid:
                return window, pid
            if child:
                handle = open_process(0x1000, False, pid)
                if handle:
                    try:
                        path = ct.create_unicode_buffer(32768)
                        size = w.DWORD(len(path))
                        if process_image(handle, 0, path, ct.byref(size)) and Path(path.value) == Path(command[0]):
                            return window, pid
                    finally:
                        close_handle(handle)
        if process.poll() is not None:
            raise RuntimeError(f"Desktop exited before mapping with code {process.returncode}")
        sleep(.01)
    raise TimeoutError("Desktop did not map in 15 seconds")


def process_details(pid, distribution):
    handle = open_process(0x410, False, pid)
    check(handle)
    try:
        memory = MemoryCounters(size=ct.sizeof(MemoryCounters))
        check(get_memory(handle, ct.byref(memory), memory.size))
        modules = (w.HMODULE * 2048)()
        needed = w.DWORD()
        check(enum_modules(handle, modules, ct.sizeof(modules), ct.byref(needed)))
        module_path = ct.create_unicode_buffer(32768)
        bundled, names = [], []
        for module in modules[:needed.value // ct.sizeof(w.HMODULE)]:
            if module_name(handle, module, module_path, len(module_path)):
                path = Path(module_path.value)
                if path.name.lower().startswith(("python3", "tcl8", "tk8")):
                    names.append(path.name)
                    if distribution and path.resolve().is_relative_to(distribution):
                        bundled.append(path.name)
                if distribution and path.name.casefold() == DLL_NAME.casefold():
                    expected_runtime = distribution / "_internal" / DLL_NAME
                    assert path.resolve() == expected_runtime, f"Unexpected loaded CRT: {path.name}"
                    names.append(DLL_NAME)
                    bundled.append(DLL_NAME)
        assert any(name.startswith("python3") for name in names)
        assert any(name.startswith("tcl8") for name in names) and any(name.startswith("tk8") for name in names)
        if distribution:
            assert DLL_NAME in bundled, "The portable executable did not load the bundled CRT"
            assert sorted(bundled) == sorted(names), (bundled, names)
        token, elevation, size = w.HANDLE(), w.DWORD(), w.DWORD()
        check(open_token(handle, 0x8, ct.byref(token)))
        try:
            check(token_info(token, 20, ct.byref(elevation), ct.sizeof(elevation), ct.byref(size)))
        finally:
            close_handle(token)
        return dict(working_set_bytes=memory.working_set, peak_working_set_bytes=memory.peak,
                    native_runtime=sorted(names), bundled_runtime=sorted(bundled), elevated=bool(elevation.value))
    finally:
        close_handle(handle)


def capture(window, *, client_only=False):
    box = w.RECT()
    if client_only:
        origin = w.POINT()
        check(client_rect(window, ct.byref(box)))
        check(to_screen(window, ct.byref(origin)))
        return ImageGrab.grab(bbox=(origin.x, origin.y, origin.x + box.right, origin.y + box.bottom)).convert("RGB")
    check(window_rect(window, ct.byref(box)))
    return ImageGrab.grab(bbox=(box.left, box.top, box.right, box.bottom)).convert("RGB")


def color_count(image, bounds, color):
    region = tuple(round(n * fraction) for n, fraction in zip(image.size * 2, bounds))
    crop = image.crop(region)
    colors = crop.getcolors(crop.width * crop.height)
    return dict((pixel, count) for count, pixel in colors).get(ImageColor.getrgb(color), 0)


def painted_region(window, bounds, color, *, minimum, seconds=7):
    deadline = perf_counter() + seconds
    while perf_counter() < deadline:
        after = capture(window)
        if color_count(after, bounds, color) >= minimum:
            return after
        sleep(.03)
    raise AssertionError(f"The packaged desktop did not paint {color} in {bounds}")


def click(point):
    check(set_cursor(point.x, point.y))
    mouse_event(0x2, 0, 0, 0, 0)
    mouse_event(0x4, 0, 0, 0, 0)


def click_position(window, x_fraction, y_fraction):
    rect = w.RECT()
    check(client_rect(window, ct.byref(rect)))
    point = w.POINT(round(rect.right * x_fraction), round(rect.bottom * y_fraction))
    check(to_screen(window, ct.byref(point)))
    return point


def focus(window):
    message = w.MSG()
    peek_message(ct.byref(message), None, 0, 0, 0)
    set_foreground(window)
    foreground = get_foreground()
    if foreground and foreground != window:
        foreground_thread = window_pid(foreground, None)
        thread = current_thread()
        if foreground_thread != thread and attach_input(thread, foreground_thread, True):
            try:
                set_foreground(window)
            finally:
                attach_input(thread, foreground_thread, False)
    if get_foreground() != window:
        frame, client = w.RECT(), w.POINT()
        check(window_rect(window, ct.byref(frame)))
        check(to_screen(window, ct.byref(client)))
        click(w.POINT((frame.left + frame.right) // 2, (frame.top + client.y) // 2))
        deadline = perf_counter() + 2
        while get_foreground() != window:
            assert perf_counter() < deadline, "Could not focus the packaged desktop for scripted input"
            sleep(.025)


def play_through(window, screenshot):
    original = w.POINT()
    check(get_cursor(ct.byref(original)))
    flags = 0x0013  # Preserve position, size, and activation while raising the QA window.
    check(window_position(window, w.HWND(-1), 0, 0, 0, 0, flags))
    try:
        focus(window)
        board_area, hint_area = (.31, .34, .69, .74), (.05, .79, .95, .98)
        before = painted_region(window, board_area, LIGHT.hidden, minimum=5_000)
        assert color_count(before, board_area, LIGHT.revealed) < 100
        target = click_position(window, .5, .57)
        start = perf_counter()
        click(target)
        opened = painted_region(window, board_area, LIGHT.revealed, minimum=4_000)
        generation_ms = (perf_counter() - start) * 1000
        if screenshot:
            opened.save(screenshot)
        assert color_count(opened, hint_area, LIGHT.surface) < 3_000
        start = perf_counter()
        focus(window)
        click(click_position(window, .421, .205))
        try:
            painted_region(window, hint_area, LIGHT.surface, minimum=12_000, seconds=3)
        except AssertionError:
            focus(window)
            click(click_position(window, .421, .205))
            painted_region(window, hint_area, LIGHT.surface, minimum=12_000)
        return dict(board_screen_changed=True, hint_panel_screen_changed=True,
                    observed_generation_ms=generation_ms, observed_hint_ms=(perf_counter() - start) * 1000)
    finally:
        window_position(window, w.HWND(-2), 0, 0, 0, 0, flags)
        set_cursor(original.x, original.y)


def launch_once(command, directory, *, distribution=None, onefile=False, play=False, screenshot=None,
                local_appdata=None):
    existing = windows()
    started = perf_counter()
    env = sanitized_environment()
    if local_appdata is not None:
        env["LOCALAPPDATA"] = str(local_appdata)
    child = subprocess.Popen(command, cwd=directory, env=env, stdin=subprocess.DEVNULL)
    window = None
    try:
        window, pid = window_for(child, command, existing, onefile)
        startup = (perf_counter() - started) * 1000
        details = process_details(pid, distribution)
        gameplay = play_through(window, screenshot) if play else {}
        shutdown = perf_counter()
        check(send_message(window, 0x0010, 0, 0))
        assert child.wait(timeout=10) == 0, "Desktop process failed to exit normally"
        return dict(startup_ms=startup, shutdown_ms=(perf_counter() - shutdown) * 1000, **details, **gameplay)
    finally:
        if child.poll() is None:
            if window:
                send_message(window, 0x0010, 0, 0)
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)
