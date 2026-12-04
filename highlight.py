"""Draws a frame round what the meeting recorder will film, for a moment, when it is picked in the panel.

    python highlight.py <left> <top> <right> <bottom>     (screen pixels)

Four thin always-on-top strips along the rectangle's inner edge, which mouse clicks pass through; they
fade in, stay a few seconds and fade out, then the process ends. Its own process, so a window of its
own never touches the tray's WinForms thread."""
import ctypes
import sys
import tkinter as tk

COLOR = "#1b4df5"  # the app's accent
WIDTH = 6
FADE_IN_MS, HOLD_MS, FADE_OUT_MS = 200, 2600, 140  # design.md: under 300 ms, the exit quicker
STEP_MS = 16


def main():
    l, t, r, b = (int(x) for x in sys.argv[1:5])
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_ssize_t(-4))  # real pixels, as the tray
    except (AttributeError, OSError):
        pass
    on = ctypes.c_int(1)  # Windows' own "Show animations" setting: off means no fade
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION

    root = tk.Tk()
    root.withdraw()
    strips = []
    for x, y, w, h in ((l, t, r - l, WIDTH), (l, b - WIDTH, r - l, WIDTH),
                       (l, t, WIDTH, b - t), (r - WIDTH, t, WIDTH, b - t)):
        s = tk.Toplevel(root, bg=COLOR)
        s.overrideredirect(True)
        s.attributes("-topmost", True)
        s.attributes("-alpha", 0.0 if on.value else 1.0)
        s.geometry(f"{w}x{h}+{x}+{y}")
        s.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(s.winfo_id())
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20 | 0x80)  # LAYERED|TRANSPARENT|TOOLWINDOW
        strips.append(s)

    def alpha(a):
        for s in strips:
            s.attributes("-alpha", a)

    def fade(start, end, ms, then):
        n = max(1, ms // STEP_MS)

        def step(i):
            k = i / n
            k = 1 - (1 - k) ** 3  # ease-out
            alpha(start + (end - start) * k)
            if i < n:
                root.after(STEP_MS, step, i + 1)
            else:
                then()
        step(0)

    if on.value:
        fade(0.0, 1.0, FADE_IN_MS, lambda: root.after(HOLD_MS, fade, 1.0, 0.0, FADE_OUT_MS, root.destroy))
    else:
        root.after(HOLD_MS, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
