"""Standalone Windows entry point for Research Desk."""
import argparse
import os
import sys
import tempfile
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

from research_desk.app import APP
from research_desk.icons import bitmap
from research_desk.ui import Context, caption, configure
from research_desk.theme import ACCENT, BG, MONO, MUTED, SURFACE, WARNING, load_fonts

BASE = Path(__file__).resolve().parent


def writable_directory(path):
    path.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix='.write-probe-', dir=path):
        pass
    return path


def default_workspace():
    if not getattr(sys, 'frozen', False):
        return BASE / 'storage'
    # The PyInstaller extraction folder is temporary and must never store user data.
    portable = Path(sys.executable).resolve().parent / 'Research Desk Data'
    try:
        return writable_directory(portable)
    except OSError:
        local = os.environ.get('LOCALAPPDATA')
        if not local or not Path(local).is_absolute():
            raise OSError('Choose a writable --workspace directory; LOCALAPPDATA is unavailable.')
        return writable_directory(Path(local) / 'Research Desk')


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


def native_smoke(workspace):
    """Exercise the same packaged Tk entry without touching regular user data."""
    from uuid import uuid4
    from research_desk.store import load_boards, new_board, save_board
    from research_desk.captures import add_capture

    # Smoke tests require a disposable, empty workspace explicitly chosen by the caller.
    if workspace.exists() and any(workspace.iterdir()):
        raise ValueError('The smoke-test workspace must be empty.')
    library = workspace / 'writing-studio'
    capture = add_capture(library, 'Synthetic reference', 'https://example.org/study',
                          'Only test data.')
    board = new_board('Synthetic Research Desk smoke')
    claim, source = str(uuid4()), str(uuid4())
    board['claims'] = [{'id': claim, 'text': 'A sample claim.'}]
    board['sources'] = [{'id': source, 'title': capture['title'], 'url': capture['url'],
                         'notes': capture['notes'], 'captureId': capture['id']}]
    board['evidence'] = [{'id': str(uuid4()), 'claimId': claim, 'sourceId': source,
                          'relation': 'Supports', 'notes': 'Test evidence.'}]
    save_board(library, board)
    root = tk.Tk()
    try:
        view = build_window(root, workspace)
        root.update()
        if root.title() != 'Research Desk' or not view.board_table.exists(board['id']):
            raise RuntimeError('Native board did not render.')
        if os.name == 'nt' and not load_fonts():
            raise RuntimeError('Bundled fonts did not load.')
        view.board_table.selection_set(board['id'])
        view.open_board()
        for key in ('sources', 'map', 'notes', 'report'):
            view.tab.select(view.tab_frames[key])
            root.update()
            if not view.tab_frames[key].winfo_ismapped():
                raise RuntimeError(f'Native tab did not render: {key}')
        if load_boards(library) != [board]:
            raise RuntimeError('Synthetic board did not persist correctly.')
        can_close = getattr(view, 'can_close', None)
        if can_close and not can_close():
            raise RuntimeError('App refused normal close.')
        on_close = getattr(view, 'on_close', None)
        if on_close:
            on_close()
    finally:
        root.destroy()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='Open Research Desk.')
    parser.add_argument('--workspace', type=Path,
                        help='Explicit local storage root for interoperable apps.')
    parser.add_argument('--smoke-test', action='store_true', help=argparse.SUPPRESS)
    options = parser.parse_args(argv)
    if options.smoke_test and options.workspace is None:
        parser.error('--smoke-test requires an explicit, disposable --workspace.')
    try:
        workspace = (options.workspace or default_workspace()).expanduser().resolve()
        if workspace.exists() and not workspace.is_dir():
            parser.error('--workspace must refer to a directory.')
        if options.smoke_test:
            return native_smoke(workspace)
    except (ValueError, OSError, RuntimeError, tk.TclError) as exc:
        if sys.stderr is not None:
            print(str(exc), file=sys.stderr)
        if not options.smoke_test and getattr(sys, 'frozen', False):
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror('Research Desk startup', str(exc), parent=root)
            root.destroy()
        return 1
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

