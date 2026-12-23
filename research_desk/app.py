"""Research Desk: local boards for claims, evidence, and open questions."""
from copy import deepcopy
from pathlib import Path
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4
import webbrowser

from research_desk.captures import capture_lock, load_captures
from research_desk.ui import AppInfo, button, caption, hover_rows, popup_menu
from research_desk.theme import BG, BODY, FIELD, INK, INPUT_BORDER, MUTED, SELECT, SURFACE
from .store import RELATIONS, load_boards, new_board, save_board, source_origin_id
from .visuals import EvidenceMap, export_citations, format_citation, research_report


SECTIONS = {'claims': 'Claims', 'sources': 'Sources', 'questions': 'Questions',
            'evidence': 'Evidence', 'map': 'Map', 'notes': 'Notes', 'report': 'Report'}
SINGULAR = {'claims': 'claim', 'sources': 'source', 'questions': 'question',
            'evidence': 'evidence', 'notes': 'note'}
SOURCE_TYPES = ('Article', 'Book', 'Report', 'Web page', 'Dataset', 'Video', 'Other')
REPORT_PARTS = ('claims', 'sources', 'questions', 'evidence', 'notes')


def board_markdown(board):
    """Compatibility entry point for a complete board export."""
    return research_report(board)


class ResearchDesk(tk.Frame):
    def __init__(self, parent, ctx):
        super().__init__(parent, bg=BG)
        self.ctx = ctx
        self.library = ctx.data.with_name('writing-studio')
        self.board_id = None
        self.in_trash = False
        self.section = 'claims'
        self.boards = {}
        self.details = {}
        self.query = tk.StringVar(self)
        self.source_query = tk.StringVar(self)
        self.source_type = tk.StringVar(self, 'All types')
        self.query.trace_add('write', lambda *_: self._filter())
        self.render()

    def show_status(self):
        if not self.board_id:
            self._reload_list()
        self._status('Research Desk / local only')

    def _status(self, text, error=False):
        self.ctx.status(text, error)

    def _error(self, exc):
        self._status(str(exc), True)
        messagebox.showerror('Research Desk', str(exc), parent=self)

    @staticmethod
    def _text(parent, height=4, readonly=False):
        text = tk.Text(parent, height=height, bg=FIELD, fg=INK, wrap='word', font=(BODY, 10),
                       padx=7, pady=5, borderwidth=0, insertbackground=INK,
                       selectbackground=SELECT, selectforeground=INK, highlightthickness=1,
                       highlightbackground=INPUT_BORDER, highlightcolor=INK, takefocus=True)
        if readonly:
            text.configure(state='disabled')
        for event, backwards in (('<Tab>', False), ('<Shift-Tab>', True), ('<ISO_Left_Tab>', True)):
            def focus(e, backwards=backwards):
                target = e.widget.tk_focusPrev() if backwards else e.widget.tk_focusNext()
                if target is not None:
                    target.focus_set()
                return 'break'
            text.bind(event, focus)
        return text

    @staticmethod
    def _fill_preview(widget, text):
        widget.configure(state='normal')
        widget.delete('1.0', 'end')
        widget.insert('1.0', text)
        widget.configure(state='disabled')

    @staticmethod
    def _table(parent, cols, *, multiple=False):
        area = tk.Frame(parent, bg=BG)
        area.pack(fill='both', expand=True)
        table = ttk.Treeview(area, columns=[col[0] for col in cols], show='headings',
                             style='Desk.Treeview', height=5,
                             selectmode='extended' if multiple else 'browse', takefocus=True)
        for key, heading, width in cols:
            table.heading(key, text=heading, anchor='w')
            table.column(key, width=width, minwidth=80, stretch=True, anchor='w')
        bar = ttk.Scrollbar(area, orient='vertical', command=table.yview)
        bar.pack(side='right', fill='y')
        table.configure(yscrollcommand=bar.set)
        table.pack(side='left', fill='both', expand=True)
        hover_rows(table)
        return table

    @staticmethod
    def _chosen(table):
        return next(iter(table.selection()), None)

    def render(self, selected=None):
        for widget in self.winfo_children():
            widget.destroy()
        self.board_table = None
        outer = tk.Frame(self, bg=BG, padx=25, pady=17)
        outer.pack(fill='both', expand=True)
        if self.board_id:
            try:
                board = self._get_board()
            except (OSError, ValueError) as exc:
                self.board_id = None
                self._error(exc)
            else:
                self._board_view(outer, board, selected)
                return
        self._board_list(outer, selected)

    def _board_list(self, outer, selected):
        bar = tk.Frame(outer, bg=BG)
        bar.pack(fill='x')
        caption(bar, 'Research Desk' if not self.in_trash else 'Research Desk Trash',
                26, INK, bold=True).pack(side='left')
        button(bar, 'Back to boards' if self.in_trash else 'View Trash',
               self.toggle_trash, text_only=True).pack(side='right')
        if not self.in_trash:
            button(bar, 'New board', self.new, primary=True, text_only=True).pack(side='right', padx=7)
            button(bar, 'Source library', self.browse_library, text_only=True).pack(side='right')

        filters = tk.Frame(outer, bg=BG)
        filters.pack(fill='x', pady=(7, 8))
        caption(filters, 'Search boards', 10, INK).pack(side='left', padx=(0, 8))
        search = ttk.Entry(filters, textvariable=self.query, width=30)
        search.pack(side='left', fill='x', expand=True)
        actions = tk.Frame(outer, bg=BG)
        actions.pack(side='bottom', fill='x', pady=(8, 2))
        self.board_preview = self._preview_area(outer, height=3)
        table = self.board_table = self._table(
            outer, [('title', 'Board', 280), ('claims', 'Claims', 85), ('sources', 'Sources', 85),
                    ('questions', 'Open questions', 120)])
        self.board_actions = []
        defs = [('Restore', self.restore_board)] if self.in_trash else [
            ('Open board', self.open_board), ('Edit info', self.edit_board), ('Move to Trash', self.trash_board)]
        for label, command in defs:
            control = button(actions, label, command, text_only=True)
            control.pack(side='left', padx=(0, 6))
            self.board_actions.append(control)
        table.bind('<<TreeviewSelect>>', self._preview_board)
        if not self.in_trash:
            table.bind('<Double-Button-1>', lambda e: self.open_board() if table.identify_row(e.y) else None)
            table.bind('<Return>', lambda _: self.open_board())
        self._reload_list(selected)
        (table if selected else search).focus_set()

    def _reload_list(self, selected=None):
        try:
            self.boards = {board['id']: board for board in load_boards(self.library)
                           if board.get('deleted', False) == self.in_trash}
        except (OSError, ValueError) as exc:
            self.boards = {}
            self._filter()
            self._fill_preview(self.board_preview, str(exc))
            self._status(str(exc), True)
            return
        self._filter(selected)

    def _filter(self, selected=None):
        table = getattr(self, 'board_table', None)
        if table is None or not table.winfo_exists():
            return
        key = selected or self._chosen(table)
        words = self.query.get().casefold().split()
        table.delete(*table.get_children())
        for board in reversed(tuple(self.boards.values())):
            haystack = (board['title'] + ' ' + board['description']).casefold()
            if all(word in haystack for word in words):
                table.insert('', 'end', iid=board['id'], values=(board['title'], len(board['claims']),
                                                                len(board['sources']), len(board['questions'])))
        if key and table.exists(key):
            table.selection_set(key)
            table.focus(key)
            table.see(key)
        elif table.get_children():
            table.focus(table.get_children()[0])
        self._preview_board()

    def _preview_board(self, _event=None):
        key = self._chosen(self.board_table)
        board = self.boards.get(key)
        if board:
            text = board['description'] or 'No description yet.'
        elif not self.board_table.get_children():
            text = ('No boards match your search.' if self.query.get().strip()
                    else 'Trash is empty.' if self.in_trash else 'Create a board to start organizing your research.')
        else:
            text = 'Select a board to read its description.'
        self._fill_preview(self.board_preview, text)
        for control in self.board_actions:
            control.configure(state='normal' if board else 'disabled')

    def _get_board(self, key=None, *, allow_deleted=False):
        target = key or self.board_id
        board = next((row for row in load_boards(self.library) if row['id'] == target), None)
        if board is None or (board.get('deleted', False) and not allow_deleted):
            raise ValueError('This board is no longer available. Return to the board list to refresh.')
        return board

    def _save(self, board, message, expected=None):
        save_board(self.library, board, expected=expected)
        self._status(message)

    def new(self):
        saved = None

        def commit(result):
            nonlocal saved
            candidate = new_board(result['title'])
            candidate['description'] = result['description']
            self._save(candidate, 'Research board saved locally.')
            saved = candidate

        self._dialog('New board', [('title', 'Title', '', None),
                                   ('description', 'Description', '', 'text')], commit)
        if saved is None:
            return
        self.board_id = saved['id']
        self.source_query.set('')
        self.source_type.set('All types')
        self.section = 'claims'
        self.render()

    def open_board(self):
        key = self._chosen(self.board_table)
        if key and not self.in_trash:
            self.board_id = key
            self.source_query.set('')
            self.source_type.set('All types')
            self.section = 'claims'
            self.render()

    def board_list(self):
        selected = self.board_id
        self.board_id = None
        self.render(selected)

    def edit_board(self):
        key = self.board_id or self._chosen(self.board_table)
        if not key:
            return
        try:
            original = self._get_board(key)
            def commit(result):
                self._save(dict(original, **result), 'Board information saved.', original)

            if self._dialog('Edit board information', [
                    ('title', 'Title', original['title'], None),
                    ('description', 'Description', original['description'], 'text')], commit) is None:
                return
        except (OSError, ValueError) as exc:
            self._error(exc)
            return
        self.render(key)

    def toggle_trash(self):
        self.in_trash = not self.in_trash
        self.query.set('')
        self.render()

    def trash_board(self):
        self._move_board(True)

    def restore_board(self):
        self._move_board(False)

    def _move_board(self, deleted):
        key = self.board_id or self._chosen(self.board_table)
        if not key:
            return
        try:
            original = self._get_board(key, allow_deleted=not deleted)
            if deleted and not messagebox.askyesno(
                    'Move board to Trash', 'Move "' + original['title'] + '" to Trash? You can restore it later.',
                    parent=self, default=messagebox.NO):
                return
            self._save(dict(original, deleted=deleted),
                       'Board moved to Trash.' if deleted else 'Board restored.', original)
        except (OSError, ValueError) as exc:
            self._error(exc)
            return
        self.board_id = None
        self.render()

    def _board_view(self, outer, board, selected):
        nav = tk.Frame(outer, bg=BG)
        nav.pack(fill='x', pady=(0, 6))
        button(nav, 'Boards', self.board_list, text_only=True).pack(side='left')
        for label, action in [('Move to Trash', self.trash_board), ('Edit info', self.edit_board)]:
            button(nav, label, action, text_only=True).pack(side='right', padx=(5, 0))
        heading = ' '.join(board['title'].split())
        caption(outer, heading[:115], 22, INK, bold=True, anchor='w').pack(fill='x')
        if board['description'].strip():
            caption(outer, ' '.join(board['description'].split())[:160], 10, MUTED, anchor='w').pack(fill='x')
        notebook = ttk.Notebook(outer, takefocus=True)
        notebook.pack(fill='both', expand=True, pady=(7, 0))
        notebook.enable_traversal()
        self.tab = notebook
        self.tab_tables = {}
        self.tab_frames = {}
        self.tab_loaded = set()
        self._board_snapshot = board
        for key, name in SECTIONS.items():
            tab = tk.Frame(notebook, bg=BG, pady=7, padx=5)
            self.tab_frames[key] = tab
            notebook.add(tab, text=name)
        notebook.select(list(SECTIONS).index(self.section))
        self._populate_tab(self.section, selected)
        notebook.bind('<<NotebookTabChanged>>', self._section_changed)
        self.tab_tables.get(self.section, notebook).focus_set()

    def _populate_tab(self, key, selected=None):
        if key in self.tab_loaded:
            return
        tab, board = self.tab_frames[key], self._board_snapshot
        if key == 'map':
            EvidenceMap(tab, board).pack(fill='both', expand=True)
        elif key == 'report':
            self._report_view(tab, board)
        else:
            self._section_view(tab, board, key, selected)
        self.tab_loaded.add(key)

    def _section_changed(self, event=None):
        if event is not None and event.widget is not self.tab:
            return
        if self.tab.select():
            self.section = list(SECTIONS)[self.tab.index(self.tab.select())]
            self._populate_tab(self.section)

    def _section_view(self, tab, board, key, selected):
        bar = tk.Frame(tab, bg=BG)
        bar.pack(fill='x', pady=(0, 7))
        button(bar, 'Add', lambda: self.add_item(key), primary=True, text_only=True).pack(side='left', padx=(0, 6))
        edit = button(bar, 'Edit', lambda: self.edit_item(key), text_only=True)
        remove = button(bar, 'Remove', lambda: self.remove_item(key), text_only=True)
        controls = [edit, remove]
        for control in controls:
            control.pack(side='left', padx=(0, 6))

        if key == 'sources':
            add_from = ttk.Menubutton(bar, text='Add from')
            menu = popup_menu(add_from)
            menu.add_command(label='Source library…', command=lambda: self.browse_library(reuse=True))
            menu.add_command(label='Quick Capture…', command=self.import_captures)
            add_from.configure(menu=menu)
            add_from.pack(side='left', padx=(0, 6))
            source_actions = ttk.Menubutton(bar, text='Citation')
            actions = popup_menu(source_actions)
            source_actions.configure(menu=actions)
            source_actions.pack(side='left')
            search = tk.Frame(tab, bg=BG)
            search.pack(fill='x', pady=(0, 6))
            caption(search, 'Find sources', 10, MUTED).pack(side='left', padx=(0, 6))
            query = ttk.Entry(search, textvariable=self.source_query)
            query.pack(side='left', fill='x', expand=True)
            types = tuple(sorted(set(SOURCE_TYPES) | {r.get('type', '').strip() for r in board['sources']} - {''}))
            type_filter = ttk.Combobox(search, state='readonly', textvariable=self.source_type,
                                       values=('All types', 'Unspecified', *types), width=14)
            if self.source_type.get() not in type_filter['values']:
                self.source_type.set('All types')
            type_filter.pack(side='left', padx=(6, 0))
            cols = [('title', 'Title', 270), ('authors', 'Authors', 155),
                    ('date', 'Date', 85), ('type', 'Type', 85)]
        elif key == 'evidence':
            cols = [('relation', 'Relation', 125), ('claim', 'Claim', 250), ('source', 'Source', 195)]
        elif key == 'notes':
            cols = [('title', 'Title', 240), ('source', 'Source', 195), ('location', 'Location', 120)]
        else:
            cols = [('text', SINGULAR[key].capitalize(), 540)]
        preview = self._preview_area(tab, height=4)
        table = self.tab_tables[key] = self._table(tab, cols)
        records = {row['id']: row for row in board.get(key, [])}
        claims = {row['id']: row['text'] for row in board['claims']}
        source_rows = {row['id']: row for row in board['sources']}
        sources = {k: row['title'] for k, row in source_rows.items()}

        def describe(_event=None):
            row = records.get(self._chosen(table))
            for control in controls:
                control.configure(state='normal' if row else 'disabled')
            if key == 'sources':
                for i in (0, 1):
                    actions.entryconfigure(i, state='normal' if row and (i == 0 or row.get('url')) else 'disabled')
            if not row:
                text = ('Select an item to read its details.' if table.get_children() else
                        'No sources match these filters.' if key == 'sources' and records else
                        'Add a claim and a source, then link them here.' if key == 'evidence' else
                        'Add a source or import one from the library or Quick Capture.' if key == 'sources' else
                        'Add a note with an optional source and page, section, or timestamp.' if key == 'notes' else
                        'Nothing here yet. Use Add to get started.')
            elif key == 'sources':
                text = '\n\n'.join(value for value in (format_citation(row), row.get('notes')) if value)
            elif key == 'evidence':
                text = ('Claim: ' + claims[row['claimId']] + '\nRelation: ' + row['relation']
                        + '\nSource: ' + sources[row['sourceId']] + ('\n\n' + row['notes'] if row['notes'] else ''))
            elif key == 'notes':
                source = sources.get(row.get('sourceId'), '')
                anchor = ' · '.join(filter(None, (source, row.get('location', ''))))
                text = '\n\n'.join(filter(None, (row['title'], anchor, row['text'])))
            else:
                text = row['text']
            self._fill_preview(preview, text)

        def refresh(keep=None):
            current = keep or self._chosen(table)
            if table.get_children():
                table.delete(*table.get_children())
            for row in records.values():
                if key == 'sources':
                    fields = ('title', 'authors', 'date', 'type', 'url', 'doi', 'publisher', 'notes')
                    if not self._matches(row, self.source_query.get(), fields) or not self._matches_type(row):
                        continue
                    values = row['title'], row.get('authors', ''), row.get('date', ''), row.get('type', '')
                elif key == 'evidence':
                    values = row['relation'], claims[row['claimId']], sources[row['sourceId']]
                elif key == 'notes':
                    values = row['title'], sources.get(row.get('sourceId'), ''), row.get('location', '')
                else:
                    values = (row['text'],)
                table.insert('', 'end', iid=row['id'], values=tuple(' '.join(v.split()) for v in values))
            if current and table.exists(current):
                table.selection_set(current)
                table.focus(current)
                table.see(current)
            elif table.get_children():
                table.focus(table.get_children()[0])
            describe()

        if key == 'sources':
            actions.add_command(label='Copy citation', command=lambda: self._copy_citation(records.get(self._chosen(table))))
            actions.add_command(label='Open source link', command=lambda: self._open_source(records.get(self._chosen(table))))
            actions.add_separator()
            for fmt, label in (('bibtex', 'Export BibTeX…'), ('ris', 'Export RIS…')):
                actions.add_command(label=label, state='normal' if records else 'disabled',
                                    command=lambda f=fmt: self._export_citations(board, f))
            trace_id = self.source_query.trace_add('write', lambda *_: refresh())
            tab.bind('<Destroy>', lambda event: self.source_query.trace_remove('write', trace_id)
                     if event.widget is tab else None, add='+')
            type_filter.bind('<<ComboboxSelected>>', lambda _: refresh())
        if key == 'notes':
            open_source = button(bar, 'Open source link',
                                 lambda: self._open_source(source_rows.get(
                                     records.get(self._chosen(table), {}).get('sourceId'))), text_only=True)
            open_source.pack(side='left')
            def describe_note(event=None):
                describe(event)
                source = source_rows.get(records.get(self._chosen(table), {}).get('sourceId'), {})
                open_source.configure(state='normal' if source.get('url') else 'disabled')
            table.bind('<<TreeviewSelect>>', describe_note)
        else:
            table.bind('<<TreeviewSelect>>', describe)
        refresh(selected)
        if key == 'notes':
            describe_note()
        table.bind('<Return>', lambda _: self.edit_item(key))
        table.bind('<Double-Button-1>', lambda e: self.edit_item(key) if table.identify_row(e.y) else None)

    @staticmethod
    def _matches(row, query, fields):
        value = ' '.join(row.get(field, '') for field in fields).casefold()
        return all(word in value for word in query.casefold().split())

    def _matches_type(self, row):
        selected = self.source_type.get()
        source_type = row.get('type', '').strip()
        return selected == 'All types' or selected == (source_type or 'Unspecified')

    def _preview_area(self, parent, *, height=4, expand=False):
        frame = tk.Frame(parent, bg=BG)
        frame.pack(side='bottom', fill='both' if expand else 'x', expand=expand, pady=(6, 0))
        preview = self._text(frame, height=height, readonly=True)
        scrollbar = ttk.Scrollbar(frame, orient='vertical', command=preview.yview)
        preview.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        preview.pack(side='left', fill='both', expand=True)
        return preview

    def _copy_citation(self, row):
        if row:
            self.clipboard_clear()
            self.clipboard_append(format_citation(row))
            self._status('Citation copied.')

    def _open_source(self, row):
        if row and row.get('url'):
            try:
                if not webbrowser.open(row['url']):
                    self._status('No browser opened the source link.', True)
            except (OSError, webbrowser.Error) as exc:
                self._error(exc)

    def _report_view(self, tab, board):
        bar = tk.Frame(tab, bg=BG)
        bar.pack(fill='x')
        button(bar, 'Edit narrative', self._edit_report, primary=True, text_only=True).pack(side='left', padx=(0, 6))
        button(bar, 'Export Markdown', self.export_board, text_only=True).pack(side='left')
        self.report_sections = getattr(self, 'report_sections', {})
        flags = {key: tk.BooleanVar(tab, self.report_sections.get(board['id'], {}).get(key, True))
                 for key in REPORT_PARTS}
        parts = tk.Frame(tab, bg=BG)
        parts.pack(fill='x', pady=(7, 0))
        label = caption(parts, 'Include:', 10, MUTED)
        label.pack(side='left', padx=(0, 6))
        preview = self._preview_area(tab, height=9, expand=True)
        def refresh():
            selected = {key: flag.get() for key, flag in flags.items()}
            self.report_sections[board['id']] = selected
            self._fill_preview(preview, research_report(board, include={key for key in selected if selected[key]}))
        for key, flag in flags.items():
            ttk.Checkbutton(parts, text=SECTIONS[key], variable=flag, command=refresh).pack(side='left', padx=(0, 5))
        refresh()

    def _edit_report(self):
        try:
            original = self._get_board()
            def commit(result):
                self._save(dict(original, **result), 'Report narrative saved locally.', original)
            if self._dialog('Edit report narrative', [('report', 'Narrative', original.get('report', ''), 'longtext')],
                            commit) is not None:
                self.render()
        except (OSError, ValueError) as exc:
            self._error(exc)

    def _item_fields(self, board, key, row):
        if key == 'sources':
            return [('title', 'Title', row.get('title', ''), None),
                    ('url', 'Link (optional)', row.get('url', ''), None),
                    ('authors', 'Authors (; between names)', row.get('authors', ''), None),
                    ('date', 'Date or year', row.get('date', ''), None),
                    ('publisher', 'Publisher or journal', row.get('publisher', ''), None),
                    ('doi', 'DOI', row.get('doi', ''), None),
                    ('type', 'Source type', row.get('type', ''), 'source-type'),
                    ('notes', 'Source notes', row.get('notes', ''), 'text')]
        if key == 'notes':
            sources = [('', 'No source')] + [(item['id'], f'{i}. ' + ' '.join(item['title'].split())[:100])
                                              for i, item in enumerate(board['sources'], 1)]
            return [('title', 'Title', row.get('title', ''), None),
                    ('sourceId', 'Source (optional)', row.get('sourceId', ''), sources),
                    ('location', 'Page, section, timestamp, or other location', row.get('location', ''), None),
                    ('text', 'Note or annotation', row.get('text', ''), 'longtext')]
        if key == 'evidence':
            if not board['claims'] or not board['sources']:
                raise ValueError('Add at least one claim and one source before linking evidence.')
            def options(rows, field):
                return [(item['id'], f'{i}. ' + ' '.join(item[field].split())[:110])
                        for i, item in enumerate(rows, 1)]
            return [('claimId', 'Claim', row.get('claimId', ''), options(board['claims'], 'text')),
                    ('sourceId', 'Source', row.get('sourceId', ''), options(board['sources'], 'title')),
                    ('relation', 'Relation', row.get('relation', RELATIONS[0]), [(x, x) for x in RELATIONS]),
                    ('notes', 'Notes (optional)', row.get('notes', ''), 'text')]
        return [('text', SINGULAR[key].capitalize(), row.get('text', ''), 'text')]

    def add_item(self, key=None):
        self._edit_item(key or self.section, edit=False)

    def edit_item(self, key=None):
        self._edit_item(key or self.section, edit=True)

    def _edit_item(self, key, edit):
        ident = self._chosen(self.tab_tables[key]) if edit else str(uuid4())
        if not ident:
            return
        try:
            original = self._get_board()
            row = next((item for item in original.get(key, []) if item['id'] == ident), None)
            if edit and row is None:
                raise ValueError('This item changed or was removed. Reopen the board to refresh.')

            def commit(result):
                board = deepcopy(original)
                if edit:
                    next(item for item in board[key] if item['id'] == ident).update(result)
                else:
                    board.setdefault(key, []).append(dict(id=ident, **result))
                self._save(board, 'Research board saved locally.', original)

            if self._dialog(('Edit ' if edit else 'Add ') + SINGULAR[key],
                            self._item_fields(original, key, row or {}), commit) is None:
                return
        except (OSError, ValueError) as exc:
            self._error(exc)
            return
        self.section = key
        if key == 'sources':
            self.source_query.set('')
            self.source_type.set('All types')
        self.render(ident)

    def remove_item(self, key=None):
        key = key or self.section
        ident = self._chosen(self.tab_tables[key])
        if not ident:
            return
        try:
            original = self._get_board()
            board = deepcopy(original)
            linked = [row['id'] for row in board['evidence']
                      if (key == 'claims' and row['claimId'] == ident) or
                         (key == 'sources' and row['sourceId'] == ident)]
            notes = [row for row in board.get('notes', []) if key == 'sources' and row.get('sourceId') == ident]
            warning = f' This also removes {len(linked)} evidence link(s) on this board.' if linked else ''
            if notes:
                warning += f' {len(notes)} linked note(s) will be kept without their source link.'
            if not messagebox.askyesno('Remove item', 'Remove this ' + SINGULAR[key] + '?' + warning,
                                       parent=self, default=messagebox.NO):
                return
            board[key] = [row for row in board[key] if row['id'] != ident]
            if linked:
                board['evidence'] = [row for row in board['evidence'] if row['id'] not in linked]
            for note in notes:
                note.pop('sourceId', None)
            self._save(board, 'Research item removed.', original)
        except (OSError, ValueError) as exc:
            self._error(exc)
            return
        self.section = key
        self.render()

    def import_captures(self):
        try:
            original = self._get_board()
            board = deepcopy(original)
            used = {row['captureId'].casefold() for row in board['sources'] if row.get('captureId')}
            choices = [row for row in load_captures(self.library)
                       if not row.get('deleted', False) and row['id'].casefold() not in used]
            if not choices:
                messagebox.showinfo('Import Quick Capture', 'No unlinked active captures to import.', parent=self)
                return
            ids = self._capture_picker(choices)
            if not ids:
                return
            with capture_lock(self.library):
                latest = {row['id']: row for row in load_captures(self.library) if not row.get('deleted', False)}
                if any(ident not in latest for ident in ids):
                    raise ValueError('A selected capture moved to Trash or is no longer available. Select again.')
                added = [dict(id=str(uuid4()), captureId=ident,
                              **{field: latest[ident][field] for field in ('title', 'url', 'notes')}) for ident in ids]
                board['sources'].extend(added)
                self._save(board, f'Imported {len(added)} capture(s) as sources.', original)
        except (OSError, ValueError) as exc:
            self._error(exc)
            return
        self.section = 'sources'
        self.source_query.set('')
        self.source_type.set('All types')
        self.render(added[0]['id'])

    @staticmethod
    def _source_keys(row):
        doi = row.get('doi', '').strip()
        url = row.get('url', '').strip()
        capture = row.get('captureId', '')
        if doi.lower().startswith(('https://doi.org/', 'http://doi.org/')):
            doi = doi.split('/', 3)[-1]
        elif doi.lower().startswith('doi:'):
            doi = doi[4:].strip()
        keys = {('origin', source_origin_id(row).casefold())}
        if doi:
            keys.add(('doi', doi.casefold()))
        if url:
            from urllib.parse import urlsplit
            parsed = urlsplit(url)
            keys.add(('url', (parsed.scheme, parsed.netloc.casefold(), parsed.path, parsed.query)))
            if parsed.hostname in ('doi.org', 'dx.doi.org'):
                keys.add(('doi', parsed.path.lstrip('/').casefold()))
        if capture:
            keys.add(('capture', capture.casefold()))
        if not (doi or url or capture):
            keys.add(('text', tuple(' '.join(row.get(field, '').casefold().split())
                                    for field in ('title', 'authors', 'date', 'publisher'))))
        return keys

    def browse_library(self, reuse=False):
        try:
            original = self._get_board() if reuse else None
            choices = self._catalog(load_boards(self.library), original)
            if reuse and not choices:
                messagebox.showinfo('Source library', 'No sources from other active boards to reuse.', parent=self)
                return
            ids = self._library_dialog(choices, reuse)
            if not ids or original is None:
                return
            board = deepcopy(original)
            with capture_lock(self.library):
                latest = self._catalog(load_boards(self.library), original)
                active = {row['id'].casefold() for row in load_captures(self.library) if not row.get('deleted')}
                used = set().union(*(self._source_keys(row) for row in board['sources']))
                copied = []
                for ident in ids:
                    before = choices[ident][1]
                    result = latest.get(ident)
                    if result is None or result[1] != before:
                        raise ValueError('A selected source changed or is no longer available. Select it again.')
                    source = result[1]
                    capture = source.get('captureId')
                    if capture and capture.casefold() not in active:
                        raise ValueError('A selected source came from an unavailable Quick Capture.')
                    keys = self._source_keys(source)
                    if not keys.isdisjoint(used):
                        continue
                    copied.append(dict(deepcopy(source), id=str(uuid4()),
                                       originSourceId=source_origin_id(source)))
                    used.update(keys)
                if not copied:
                    self._status('No new sources to copy.')
                    return
                board['sources'].extend(copied)
                self._save(board, f'Copied {len(copied)} source(s) to this board.', original)
            self.section = 'sources'
            self.source_query.set('')
            self.source_type.set('All types')
            self.render(copied[0]['id'])
        except (OSError, ValueError) as exc:
            self._error(exc)

    def _catalog(self, boards, original=None):
        used = set().union(*(self._source_keys(row) for row in original['sources'])) if original else set()
        return {row['id']: (board, row) for board in boards if not board.get('deleted')
                and (not original or board['id'] != original['id'])
                for row in board['sources'] if self._source_keys(row).isdisjoint(used)}

    def _library_dialog(self, choices, reuse):
        dialog, body = self._window('Source library')
        dialog.geometry('680x480')
        caption(body, 'Copy source details to this board. Original records stay unchanged.' if reuse else
                'Search and cite sources saved on active boards.', 10, MUTED, SURFACE).pack(anchor='w')
        query = tk.StringVar(dialog)
        search = ttk.Entry(body, textvariable=query)
        search.pack(fill='x', pady=(7, 7))
        bar = tk.Frame(body, bg=SURFACE)
        bar.pack(side='bottom', fill='x', pady=(7, 0))
        preview = self._preview_area(body, height=4)
        table = self._table(body, [('title', 'Title', 260), ('board', 'Board', 150),
                                   ('author', 'Authors', 120), ('date', 'Date', 82)], multiple=reuse)
        result = ()
        def select(_event=None):
            nonlocal result
            ident = self._chosen(table)
            if not ident:
                return
            if reuse:
                result = table.selection()
                dialog.destroy()
            else:
                self._copy_citation(choices[ident][1])
        commit = button(bar, 'Copy to board' if reuse else 'Copy citation', select, primary=True, text_only=True)
        commit.pack(side='left', padx=(0, 6))
        button(bar, 'Close', dialog.destroy, text_only=True).pack(side='left')
        def describe(_event=None):
            ident = self._chosen(table)
            commit.configure(state='normal' if ident else 'disabled')
            self._fill_preview(preview, format_citation(choices[ident][1]) if ident else
                               'Select a source.' if table.get_children() else 'No matching sources.')
        def filter_rows(*_):
            keep = table.selection()
            if table.get_children():
                table.delete(*table.get_children())
            for ident, (board, row) in choices.items():
                if self._matches(dict(row, board=board['title']), query.get(),
                                 ('title', 'authors', 'date', 'publisher', 'type', 'doi', 'url', 'board')):
                    table.insert('', 'end', iid=ident,
                                 values=(row['title'], board['title'], row.get('authors', ''), row.get('date', '')))
            hits = tuple(ident for ident in keep if table.exists(ident))
            if hits:
                table.selection_set(hits)
                table.focus(hits[0])
            elif table.get_children():
                table.focus(table.get_children()[0])
            describe()
        table.bind('<<TreeviewSelect>>', describe)
        table.bind('<Return>', select)
        table.bind('<Double-Button-1>', lambda event: select() if table.identify_row(event.y) else None)
        query.trace_add('write', filter_rows)
        filter_rows()
        dialog.grab_set()
        search.focus_set()
        self.wait_window(dialog)
        return result

    def _export(self, board, data, suffix, label):
        filename = re.sub(r'[^A-Za-z0-9._ -]', '_', board['title']).strip(' .') or 'research-board'
        target = filedialog.asksaveasfilename(parent=self, title='Export ' + label,
                                             initialfile=filename[:100] + suffix,
                                             defaultextension=suffix, filetypes=[(label, '*' + suffix)])
        if target:
            with Path(target).open('x', encoding='utf-8', newline='\n') as file:
                file.write(data)
            self._status(label + ' exported.')

    def _export_citations(self, board, fmt):
        try:
            board = self._get_board(board['id'])
            if not board['sources']:
                raise ValueError('Add at least one source before exporting citations.')
            suffix, label = ('.bib', 'BibTeX') if fmt == 'bibtex' else ('.ris', 'RIS')
            self._export(board, export_citations(board['sources'], format=fmt), suffix, label)
        except FileExistsError:
            self._error('That file already exists. Choose a different name to preserve it.')
        except (OSError, ValueError) as exc:
            self._error(exc)

    def export_board(self):
        try:
            board = self._get_board()
            if board != getattr(self, '_board_snapshot', board):
                self.render()
                self._status('Board changed. The report preview is refreshed; export again.')
                return
            selected = getattr(self, 'report_sections', {}).get(board['id'], {})
            include = {key for key in REPORT_PARTS if selected.get(key, True)}
            self._export(board, research_report(board, include=include), '.md', 'Markdown report')
        except FileExistsError:
            self._error('That file already exists. Choose a different name to preserve it.')
        except (OSError, ValueError) as exc:
            self._error(exc)

    def _window(self, title):
        dialog = tk.Toplevel(self)
        dialog.title(title)
        dialog.configure(bg=SURFACE)
        dialog.transient(self.winfo_toplevel())
        dialog.minsize(420, 160)
        body = tk.Frame(dialog, bg=SURFACE, padx=16, pady=13)
        body.pack(fill='both', expand=True)
        caption(body, title, 18, INK, SURFACE, bold=True).pack(anchor='w', pady=(0, 5))
        dialog.bind('<Escape>', lambda _: dialog.destroy())
        return dialog, body

    def _dialog(self, title, fields, commit):
        dialog, body = self._window(title)
        form_area = tk.Frame(body, bg=SURFACE)
        form_area.pack(fill='both', expand=True)
        canvas = tk.Canvas(form_area, bg=SURFACE, borderwidth=0, highlightthickness=0,
                           width=450, height=180, takefocus=False)
        scrollbar = ttk.Scrollbar(form_area, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        form = tk.Frame(canvas, bg=SURFACE)
        form_window = canvas.create_window(0, 0, window=form, anchor='nw')
        canvas.bind('<Configure>', lambda event: canvas.itemconfigure(form_window, width=event.width))
        form.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        form.columnconfigure((0, 1), weight=1, uniform='fields')

        def scroll_form(event):
            canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
            return 'break'

        def reveal_cell(cell):
            top, height = cell.winfo_y(), canvas.winfo_height()
            total = form.winfo_height()
            if total <= height:
                return
            offset = canvas.canvasy(0)
            bottom = top + cell.winfo_height()
            if top < offset:
                canvas.yview_moveto(top / total)
            elif bottom > offset + height:
                canvas.yview_moveto(max(top, bottom - height) / total)

        canvas.bind('<MouseWheel>', scroll_form)
        form.bind('<MouseWheel>', scroll_form)
        # Pair smaller source fields; keep titles, links, and text editors full-width.
        grid = {'title': (0, 0, 2), 'url': (1, 0, 2), 'authors': (2, 0, 1),
                'date': (2, 1, 1), 'publisher': (3, 0, 1), 'doi': (3, 1, 1),
                'type': (4, 0, 1), 'notes': (5, 0, 2)} if any(
                    key == 'authors' for key, *_ in fields) else {}
        setters = {}
        focus = None
        result = None
        for i, (key, label, initial, kind) in enumerate(fields):
            row, column, span = grid.get(key, (i, 0, 2))
            cell = tk.Frame(form, bg=SURFACE)
            cell.grid(row=row, column=column, columnspan=span, sticky='ew',
                      padx=(0, 7) if span == 1 and not column else 0)
            field_label = caption(cell, label, 10, INK, SURFACE)
            field_label.pack(anchor='w', pady=(6, 2))
            field_label.bind('<MouseWheel>', scroll_form)
            cell.bind('<MouseWheel>', scroll_form)
            if kind in ('text', 'longtext'):
                control = self._text(cell, height=7 if kind == 'longtext' else 3)
                control.insert('1.0', initial)
                setters[key] = lambda c=control: c.get('1.0', 'end-1c').strip()
            elif kind == 'source-type':
                control = ttk.Combobox(cell, values=SOURCE_TYPES)
                control.set(initial)
                setters[key] = lambda c=control: c.get().strip()
            elif kind is not None:
                control = ttk.Combobox(cell, state='readonly', values=[shown for _, shown in kind])
                choice = next((i for i, (value, _) in enumerate(kind) if value == initial), 0)
                control.current(choice)
                setters[key] = lambda c=control, k=kind: k[c.current()][0]
            else:
                control = ttk.Entry(cell)
                control.insert(0, initial)
                setters[key] = lambda c=control: c.get().strip()
            control.pack(fill='x')
            control.bind('<FocusIn>', lambda _, c=cell: reveal_cell(c), add='+')
            if kind not in ('text', 'longtext'):
                control.bind('<MouseWheel>', scroll_form, add='+')
            if focus is None:
                focus = control
        warning = caption(body, '', 9, bg=SURFACE, anchor='w', fg=INK, justify='left', wraplength=385)
        warning.pack(fill='x', pady=(4, 0))

        def submit(_event=None):
            nonlocal result
            values = {k: read() for k, read in setters.items()}
            if ('title' in values and not values['title']) or ('text' in values and not values['text']):
                warning.configure(text='Enter the required title or text before saving.')
                focus.focus_set()
                return
            try:
                commit(values)
            except (OSError, ValueError) as exc:
                warning.configure(text=str(exc))
                self._status(str(exc), True)
                return
            result = values
            dialog.destroy()

        bar = tk.Frame(body, bg=SURFACE)
        bar.pack(fill='x', pady=(7, 0))
        button(bar, 'Save', submit, primary=True, text_only=True).pack(side='left', padx=(0, 6))
        button(bar, 'Cancel', dialog.destroy, text_only=True).pack(side='left')
        dialog.bind('<Control-Return>', submit)
        dialog.update_idletasks()
        chrome = max(170, dialog.winfo_reqheight() - canvas.winfo_reqheight() + 42)
        host_height = self.winfo_toplevel().winfo_height()
        usable = max(130, min(dialog.winfo_screenheight() - 100, host_height - 22) - chrome)
        canvas.configure(height=min(form.winfo_reqheight() + 1, usable))
        dialog.grab_set()
        if focus:
            focus.focus_set()
        self.wait_window(dialog)
        return result

    def _capture_picker(self, rows):
        dialog, body = self._window('Import Quick Capture')
        dialog.geometry('600x410')
        caption(body, 'Select one or more captures to add as sources.', 10, MUTED, SURFACE).pack(anchor='w')
        table = self._table(body, [('title', 'Title', 225), ('url', 'Link', 235)], multiple=True)
        for row in reversed(rows):
            table.insert('', 'end', iid=row['id'], values=(row['title'], row['url']))
        result = ()

        def select(_event=None):
            nonlocal result
            result = table.selection()
            if result:
                dialog.destroy()

        bar = tk.Frame(body, bg=SURFACE)
        bar.pack(fill='x', pady=(7, 0))
        commit = button(bar, 'Import selected', select, primary=True, text_only=True)
        commit.pack(side='left', padx=(0, 6))
        commit.configure(state='disabled')
        button(bar, 'Cancel', dialog.destroy, text_only=True).pack(side='left')
        table.bind('<<TreeviewSelect>>', lambda _: commit.configure(state='normal' if table.selection() else 'disabled'))
        table.bind('<Return>', select)
        table.focus(table.get_children()[0])
        dialog.grab_set()
        table.focus_set()
        self.wait_window(dialog)
        return result


APP = AppInfo('research-desk', 'Research Desk', 'Connect claims, sources, evidence, and open questions.',
              'RD', ResearchDesk, 'search')
