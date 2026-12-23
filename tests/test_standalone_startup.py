"""Exercise the actual standalone app entry with a private, disposable board."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from apps.research.store import new_board, save_board

BASE = Path(__file__).resolve().parents[1]


class StandaloneStartupTests(unittest.TestCase):
    def test_cli_help_and_default(self):
        app = runpy.run_path(str(BASE / 'app.pyw'))
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as seen:
            app['main'](['--help'])
        self.assertEqual(seen.exception.code, 0)
        self.assertIn('--workspace', out.getvalue())

    def test_native_entry_opens_research_desk_directly(self):
        app = runpy.run_path(str(BASE / 'app.pyw'))
        tests = BASE / 'tests'
        with TemporaryDirectory(dir=tests, prefix='standalone-') as fixture:
            workspace = Path(fixture)
            board = save_board(workspace / 'writing-studio', new_board('Isolated startup fixture'))
            root = tk.Tk()
            failures = []

            def check():
                try:
                    root.update()
                    self.assertEqual(root.title(), 'Research Desk')
                    view = next(child for child in root.winfo_children()
                                if type(child).__name__ == 'ResearchDesk')
                    self.assertTrue(view.board_table.exists(board['id']))
                    self.assertTrue(view.winfo_ismapped())
                    self.assertEqual(view.library, workspace / 'writing-studio')
                    root.geometry('780x540')
                    root.update_idletasks()
                    view.board_table.selection_set(board['id'])
                    view.open_board()
                    for key in ('sources', 'map', 'notes', 'report'):
                        view.tab.select(view.tab_frames[key])
                        root.update()
                        self.assertTrue(view.tab_frames[key].winfo_ismapped())
                except BaseException as exc:
                    failures.append(exc)
                finally:
                    root.destroy()

            with patch.object(tk, 'Tk', return_value=root), patch(
                    'tkinter.messagebox.showerror', side_effect=AssertionError('Startup error')):
                root.after(150, check)
                self.assertEqual(app['main'](['--workspace', str(workspace)]), 0)
            if failures:
                raise failures[0]

