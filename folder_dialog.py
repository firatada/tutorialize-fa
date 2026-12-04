"""Windows' own "Select Folder" window, for the server to ask where something should be saved.

A web page cannot learn a folder's path (the browser keeps it from the page), so the server, which runs
on this same machine, opens the window instead. It is the modern Explorer folder picker (the same
COM object Windows' own apps use, IFileOpenDialog with FOS_PICKFOLDERS), called through ctypes so it
needs nothing outside the standard library and works in the embeddable Python of the client install,
which has no tkinter.

Run as its own process (`python folder_dialog.py <title> [start folder]`) so a window left open can
be killed instead of wedging the server. Prints the chosen folder as UTF-8, or nothing if cancelled.
"""
import ctypes
import sys
from ctypes import wintypes as w

ole32 = ctypes.OleDLL("ole32")
shell32 = ctypes.OleDLL("shell32")
user32 = ctypes.WinDLL("user32")

CLSID_FILE_OPEN_DIALOG = "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"
IID_FILE_OPEN_DIALOG = "{D57C7288-D4AD-4768-BE02-9D969532D960}"
IID_SHELL_ITEM = "{43826D1E-E718-42EE-BC55-A1E261C37BFE}"
FOS_PICKFOLDERS, FOS_FORCEFILESYSTEM, FOS_PATHMUSTEXIST = 0x20, 0x40, 0x800
SIGDN_FILESYSPATH = 0x80058000
# vtable slots (IUnknown 0-2, then IModalWindow::Show, then IFileDialog in declaration order)
SHOW, GET_OPTIONS, SET_OPTIONS, SET_FOLDER, SET_TITLE, GET_RESULT = 3, 10, 9, 12, 17, 20
GET_DISPLAY_NAME = 5  # IShellItem


class GUID(ctypes.Structure):
    _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]


def guid(text):
    g = GUID()
    ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
    return g


def method(obj, slot, *argtypes):
    """The COM method in this vtable slot, bound to obj. A failing HRESULT raises OSError."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(table[slot])
    return lambda *args: fn(obj, *args)


def pick(title, start=None):
    ole32.CoInitializeEx(None, 2)  # apartment-threaded, as every shell window needs
    dlg = ctypes.c_void_p()
    ole32.CoCreateInstance(ctypes.byref(guid(CLSID_FILE_OPEN_DIALOG)), None, 1,
                           ctypes.byref(guid(IID_FILE_OPEN_DIALOG)), ctypes.byref(dlg))
    opts = w.DWORD()
    method(dlg, GET_OPTIONS, ctypes.POINTER(w.DWORD))(ctypes.byref(opts))
    method(dlg, SET_OPTIONS, w.DWORD)(opts.value | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST)
    method(dlg, SET_TITLE, w.LPCWSTR)(title)
    if start:
        item = ctypes.c_void_p()
        try:
            shell32.SHCreateItemFromParsingName(ctypes.c_wchar_p(start), None,
                                                ctypes.byref(guid(IID_SHELL_ITEM)), ctypes.byref(item))
            method(dlg, SET_FOLDER, ctypes.c_void_p)(item)
        except OSError:
            pass  # a start folder that is gone just opens wherever Windows would
    # This process has no window of its own yet, so Windows would open the picker behind the browser.
    # A tap of Alt counts as input from this process, after which it may take the foreground.
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    try:
        method(dlg, SHOW, w.HWND)(None)
    except OSError:
        return None  # cancelled (or closed)
    result = ctypes.c_void_p()
    method(dlg, GET_RESULT, ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(result))
    path = w.LPWSTR()
    method(result, GET_DISPLAY_NAME, ctypes.c_uint, ctypes.POINTER(w.LPWSTR))(SIGDN_FILESYSPATH, ctypes.byref(path))
    return path.value


if __name__ == "__main__":
    chosen = pick(sys.argv[1] if len(sys.argv) > 1 else "Choose a folder",
                  sys.argv[2] if len(sys.argv) > 2 else None)
    if chosen:
        sys.stdout.buffer.write(chosen.encode("utf-8"))
