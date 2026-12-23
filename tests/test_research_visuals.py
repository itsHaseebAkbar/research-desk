"""Verifies Research Desk browse and exports using synthetic data only."""
import tkinter as tk
from types import SimpleNamespace
import unittest

from apps.research.store import RELATIONS, new_board
from apps.research.visuals import EvidenceMap, export_citations, format_citation, research_report


def fixture():
    board = new_board('Research & Development')
    board['claims'] = [{'id': 'claim', 'text': 'The trend is documented.'}]
    board['sources'] = [{
        'id': 'source', 'title': 'What the Data Say in WHO Reports',
        'notes': 'Scope: regional only.', 'url': 'https://example.org/report?year=2025&id=3',
        'authors': 'Doe, A.; Ross, J.', 'date': '2025-07-12', 'type': 'report',
        'publisher': 'An Agency', 'doi': '10.0000/a_b',
    }]
    board['questions'] = [{'id': 'question', 'text': 'How was this measured?'}]
    board['evidence'] = [
        {'id': f'edge{i}', 'claimId': 'claim', 'sourceId': 'source',
         'relation': relation, 'notes': f'Evidence detail {i}.'}
        for i, relation in enumerate(RELATIONS)
    ]
    board['notes'] = [{'id': 'note', 'title': 'Scope', 'text': 'Important <script> example.',
                       'sourceId': 'source', 'location': 'p. 12'}]
    board['report'] = 'Ask what the dataset omitted.\n\nDo not invent causation.'
    return board


class ResearchVisualsTests(unittest.TestCase):
    def test_report_locations_references_and_section_choice(self):
        board = fixture()
        report = research_report(board)
        self.assertIn('## Research summary\n\nAsk what the dataset omitted.\n\nDo not invent causation.', report)
        self.assertIn('**C1 · S1 · Supports**', report)
        self.assertIn('**Scope** · S1 What the Data Say in WHO Reports · p. 12', report)
        self.assertIn('<https://example.org/report?year=2025&id=3>', report)
        self.assertNotIn('<script>', report)
        filtered = research_report(board, include={'claims'}, narrative='')
        self.assertIn('## Claims', filtered)
        self.assertNotIn('## Sources', filtered)
        self.assertNotIn('## Research summary', filtered)

    def test_bibtex_preserves_case_and_escapes_metadata(self):
        row = fixture()['sources'][0]
        bib = export_citations([row])
        self.assertIn('@techreport{source-source,', bib)
        self.assertIn('title = {{What the Data Say in WHO Reports}}', bib)
        self.assertIn('author = {Doe, A. and Ross, J.}', bib)
        self.assertIn(r'doi = {10.0000/a\_b}', bib)
        self.assertIn('year = {2025}', bib)
        self.assertIn('date = {2025-07-12}', bib)
        self.assertIn('institution = {An Agency}', bib)
        self.assertIn('@techreport{source-source,', export_citations([{'title': 'Other', 'id': 'other'}, row]))
        self.assertNotIn('year =', export_citations([{'title': 'Undated'}]))
        self.assertEqual(format_citation({'title': 'Undated'}), 'Undated')

    def test_ris_field_boundaries_and_multiple_authors(self):
        row = fixture()['sources'][0]
        row['title'] = 'A title\nER  -'
        ris = export_citations([row], format='ris')
        self.assertIn('TY  - RPRT\nTI  - A title ER -\n', ris)
        self.assertIn('\nAU  - Doe, A.\nAU  - Ross, J.\n', ris)
        self.assertIn('\nDA  - 2025/07/12/\n', ris)
        self.assertEqual(ris.count('\nER  -\n'), 1)
        with self.assertRaises(ValueError):
            export_citations([row], 'unknown')

    def test_map_parallel_edges_selection_and_no_binding_growth(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'Native Tk is unavailable: {exc}')
        self.addCleanup(root.destroy)
        root.withdraw()
        view = EvidenceMap(root, fixture())
        view.pack(fill='both', expand=True)
        root.update_idletasks()
        initial = len(view.canvas._tclCommands or ())
        for turn in range(35):
            view._select(f'edge{turn % 3}')
        self.assertEqual(len(view.canvas._tclCommands or ()), initial)
        self.assertIn('Evidence detail 1.', view.detail.get('1.0', 'end'))
        for i in range(3):
            ident = f'edge{i}'
            item = view.canvas.find_withtag(view.selection_items[ident])[0]
            points = view.canvas.coords(item)
            self.assertEqual(view._target(SimpleNamespace(x=points[2], y=points[3])), ident)
        view.filter.current(1)
        view._refilter()
        self.assertIsNone(view.selected)
        self.assertEqual(set(view.selection_items), {'claim', 'source', 'edge0'})
        view.pick.current(2)
        view._pick()
        self.assertIn('What the Data Say in WHO Reports', view.detail.get('1.0', 'end'))


if __name__ == '__main__':
    unittest.main()

