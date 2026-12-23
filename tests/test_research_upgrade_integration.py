"""Integration checks for Research Desk upgrades; never use the live workspace."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch
from uuid import uuid4

from research_desk.app import ResearchDesk
from research_desk.store import attach_research_sources, load_boards, new_board, save_board
from research_desk.visuals import EvidenceMap, export_citations, research_report
from workspace_fixture import Store, draft, encode, new_workspace, validate
from research_desk.ui import Context, configure


def item(**fields):
    return {'id': str(uuid4()), **fields}


def board_fixture():
    board = new_board('A local economy')
    claim = item(text='Employment changed after the policy.')
    source = item(title='A field study', url='https://example.com/study', notes='Methods vary.',
                  authors='Ada Example; N. Sample', date='2025-02-04', publisher='Example Press',
                  doi='10.1234/example.study', type='Article')
    board['claims'] = [claim]
    board['sources'] = [source]
    board['evidence'] = [item(claimId=claim['id'], sourceId=source['id'], relation='Challenges',
                              notes='The study does not measure the comparison group.')]
    board['notes'] = [
        item(title='A caveat', text='Confirm the denominator.', sourceId=source['id'], location='p. 14'),
        item(title='Follow-up', text='Compare the next release.')
    ]
    board['report'] = 'A change does not by itself establish causation.'
    return board


class ResearchUpgradeIntegrationTests(unittest.TestCase):
    def setUp(self):
        tests = Path(__file__).resolve().parent
        temp = self.enterContext(TemporaryDirectory(dir=tests, prefix='research-upgrade-'))
        self.root = Path(temp).resolve()
        self.assertTrue(self.root.is_relative_to(tests))
        self.enterContext(patch('socket.create_connection', side_effect=AssertionError('Offline test')))
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('Offline test')))

    def test_relocated_backup_keeps_all_upgraded_fields(self):
        old = self.root / 'origin'
        new = self.root / 'restored'
        expected = save_board(old, board_fixture())
        with closing(Store(old)) as store:
            payload = validate(json.loads(encode(store.load())))
        with closing(Store(new)) as store:
            store.load()
            store.import_backup(payload)
        self.assertEqual(load_boards(new), [expected])

    def test_legacy_and_upgraded_boards_coexist_without_rewriting_legacy(self):
        legacy = board_fixture()
        legacy['title'] = 'Legacy'
        legacy.pop('report')
        legacy.pop('notes')
        for key in ('authors', 'date', 'publisher', 'doi', 'type'):
            legacy['sources'][0].pop(key)
        (self.root / 'research.json').write_text(encode([legacy]), encoding='utf-8')
        new = save_board(self.root, board_fixture())
        self.assertEqual(load_boards(self.root), [legacy, new])

    def test_invalid_note_or_stale_edit_does_not_change_saved_board(self):
        original = save_board(self.root, board_fixture())
        corrupt = deepcopy(original)
        corrupt['notes'][0]['sourceId'] = 'missing-source'
        with self.assertRaises(ValueError):
            save_board(self.root, corrupt, expected=original)
        stale = deepcopy(original)
        stale['report'] = 'A stale rewrite'
        fresh = deepcopy(original)
        fresh['notes'][0]['text'] = 'A newer edit'
        fresh = save_board(self.root, fresh, expected=original)
        with self.assertRaises(OSError):
            save_board(self.root, stale, expected=original)
        self.assertEqual(load_boards(self.root), [fresh])

    def test_report_and_citations_reflect_saved_content(self):
        board = save_board(self.root, board_fixture())
        report = research_report(board)
        for needle in (board['title'], board['report'], 'A field study', 'Challenges',
                       'A caveat', 'Confirm the denominator.', 'p. 14'):
            self.assertIn(needle, report)
        filtered = research_report(board, include={'claims'}, narrative='New draft text')
        self.assertIn('New draft text', filtered)
        self.assertIn(board['claims'][0]['text'], filtered)
        self.assertNotIn(board['sources'][0]['title'], filtered)
        for export_format in ('bibtex', 'ris'):
            with self.subTest(format=export_format):
                citations = export_citations(board['sources'], format=export_format)
                self.assertIn('A field study', citations)
                self.assertIn('10.1234/example.study', citations)
                self.assertNotIn('A stale rewrite', citations)

    def test_native_map_picker_filter_and_report_export(self):
        try:
            gui = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'No Tk desktop: {exc}')
        self.addCleanup(gui.destroy)
        gui.geometry('1024x680')
        configure(gui)
        board = save_board(self.root / 'writing-studio', board_fixture())
        desk = ResearchDesk(gui, Context(self.root / 'research', lambda *args: None, lambda: None))
        desk.pack(fill='both', expand=True)
        desk.board_table.selection_set(board['id'])
        desk.open_board()
        gui.update()

        def open_tab(name):
            tab = next(tab for tab in desk.tab.tabs() if desk.tab.tab(tab, 'text') == name)
            desk.tab.select(tab)
            gui.update()
            return gui.nametowidget(tab)

        map_tab = open_tab('Map')
        graph = next(child for child in map_tab.winfo_children() if isinstance(child, EvidenceMap))
        match = next(i for i, value in enumerate(graph.pick.cget('values')) if 'Challenges' in value)
        graph.pick.current(match)
        graph.pick.event_generate('<<ComboboxSelected>>')
        gui.update()
        self.assertIn('does not measure', graph.detail.get('1.0', 'end'))
        graph.filter.set('Supports')
        graph.filter.event_generate('<<ComboboxSelected>>')
        gui.update()
        self.assertNotIn('Challenges', ' '.join(graph.pick.cget('values')))
        self.assertIn('0 visible connections', graph.detail.get('1.0', 'end'))

        open_tab('Report')
        output = self.root / 'report.md'
        with patch('research_desk.app.filedialog.asksaveasfilename', return_value=str(output)):
            desk.export_board()
            self.assertIn('A change does not by itself establish causation.', output.read_text(encoding='utf-8'))
            with patch.object(desk, '_error') as error:
                output.write_text('Keep this draft.', encoding='utf-8')
                desk.export_board()
                error.assert_called_once()
            self.assertEqual(output.read_text(encoding='utf-8'), 'Keep this draft.')


    def test_native_board_shows_integrated_tabs_and_source_removal_preserves_note(self):
        try:
            gui = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'No Tk desktop: {exc}')
        self.addCleanup(gui.destroy)
        gui.geometry('1024x680')
        configure(gui)
        board = save_board(self.root / 'writing-studio', board_fixture())
        desk = ResearchDesk(gui, Context(self.root / 'research', lambda *args: None, lambda: None))
        desk.pack(fill='both', expand=True)
        desk.board_table.selection_set(board['id'])
        desk.open_board()
        gui.update()
        names = ' '.join(desk.tab.tab(tab, 'text') for tab in desk.tab.tabs()).casefold()
        for token in ('source', 'note', 'map', 'report'):
            self.assertIn(token, names)
        source_tab = next(tab for tab in desk.tab.tabs() if 'source' in desk.tab.tab(tab, 'text').casefold())
        desk.tab.select(source_tab)
        gui.update()
        with patch('research_desk.app.messagebox.askyesno', return_value=True), \
                patch.object(desk, '_error', side_effect=AssertionError('Unexpected native UI error')):
            desk.tab_tables['sources'].selection_set(board['sources'][0]['id'])
            desk.remove_item('sources')
            gui.update()
        saved, = load_boards(self.root / 'writing-studio')
        self.assertEqual(saved['sources'], [])
        self.assertEqual(saved['evidence'], [])
        self.assertEqual(saved['notes'][0]['text'], board['notes'][0]['text'])
        self.assertFalse(saved['notes'][0].get('sourceId'))
        self.assertEqual(saved['report'], board['report'])


if __name__ == '__main__':
    unittest.main()

