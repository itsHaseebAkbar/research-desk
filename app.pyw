"""Standalone Windows entry point for Research Desk."""
import argparse
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

from apps.research.app import APP
from hos.icons import bitmap
from hos.shell import Context, caption, configure
from hos.theme import ACCENT, BG, MONO, MUTED, SURFACE, WARNING

BASE = Path(__file__).resolve().parent


def build_window(root, workspace):
    root.title(APP.title)
    root.configure(bg=BG)
    root.geometry('1100x720')
    root.minsize(780, 540)
    configure(root)
    root.iconphoto(True, bitmap(root, APP.icon, 48, ACCENT),
                   bitmap(root, APP.icon, 24, ACCENT))
    status = caption(root, 'Local workspace', 9, MUTED, SURFACE,
                     family=MONO, anchor='w', padx=18, pady=7)
    status.pack(side='bottom', fill='x')

    def set_status(text, error=False):
        status.configure(text=text, fg=WARNING if error else MUTED)

    view = APP.factory(root, Context(workspace / APP.id, set_status, lambda: None))
    view.pack(fill='both', expand=True)
    view.show_status()

    def close():
        can_close = getattr(view, 'can_close', None)
        if can_close and not can_close():
            return
        on_close = getattr(view, 'on_close', None)
        if on_close:
            on_close()
        root.destroy()

    root.protocol('WM_DELETE_WINDOW', close)
    return view


def main(argv=None):
    parser = argparse.ArgumentParser(description='Open Research Desk.')
    parser.add_argument('--workspace', type=Path, default=BASE / 'storage',
                        help='Local storage root (default: storage beside this app).')
    options = parser.parse_args(argv)
    workspace = options.workspace.expanduser().resolve()
    if workspace.exists() and not workspace.is_dir():
        parser.error('--workspace must refer to a directory.')
    root = tk.Tk()
    try:
        build_window(root, workspace)
    except Exception as exc:
        root.withdraw()
        messagebox.showerror(f'{APP.title} startup', str(exc), parent=root)
        root.destroy()
        return 1
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

