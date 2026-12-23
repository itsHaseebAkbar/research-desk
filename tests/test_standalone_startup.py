"""Exercise the actual standalone app entry with a private, disposable board."""
from contextlib import redirect_stdout
import io
import os
import sys
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from research_desk.store import new_board, save_board

BASE = Path(__file__).resolve().parents[1]


class StandaloneStartupTests(unittest.TestCase):
    def test_cli_help_and_default(self):
        app = runpy.run_path(str(BASE / 'app.pyw'))
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as seen:
            app['main'](['--help'])
        self.assertEqual(seen.exception.code, 0)
        self.assertIn('--workspace', out.getvalue())

    def test_frozen_data_defaults_to_executable_folder_not_extraction(self):
        app = runpy.run_path(str(BASE / 'app.pyw'))
        with TemporaryDirectory(dir=BASE / 'tests', prefix='standalone-') as fixture:
            parent = Path(fixture)
            executable = parent / 'portable' / 'Research-Desk.exe'
            extraction = parent / 'extraction'
            with patch.object(sys, 'frozen', True, create=True), patch.object(
                    sys, 'executable', str(executable)), patch.object(
                    sys, '_MEIPASS', str(extraction), create=True):
                self.assertEqual(app['default_workspace'](), executable.parent / 'Research Desk Data')
                self.assertFalse(extraction.exists())
                with patch.dict(os.environ, {'LOCALAPPDATA': str(parent / 'profile')}), patch.dict(
                        app['default_workspace'].__globals__, {
                            'writable_directory': lambda path: (
                                (_ for _ in ()).throw(PermissionError('fixture'))
                                if path == executable.parent / 'Research Desk Data' else path)
                        }):
                    self.assertEqual(app['default_workspace'](), parent / 'profile' / 'Research Desk')

    def test_smoke_protects_nonempty_workspace(self):
        app = runpy.run_path(str(BASE / 'app.pyw'))
        with TemporaryDirectory(dir=BASE / 'tests', prefix='standalone-') as fixture:
            existing = Path(fixture) / 'existing.txt'
            existing.write_text('do not modify', encoding='utf-8')
            self.assertEqual(app['main'](['--smoke-test', '--workspace', fixture]), 1)
            self.assertEqual(existing.read_text(encoding='utf-8'), 'do not modify')

    def test_synthetic_smoke(self):
        app = runpy.run_path(str(BASE / 'app.pyw'))
        with TemporaryDirectory(dir=BASE / 'tests', prefix='standalone-') as fixture:
            self.assertEqual(app['main'](['--smoke-test', '--workspace', fixture]), 0)
            self.assertTrue((Path(fixture) / 'writing-studio' / 'research.json').exists())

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

