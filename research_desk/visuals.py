"""Local evidence visualization and citation/report outputs for Research Desk."""
from collections import defaultdict
import re
import tkinter as tk
from tkinter import ttk

from research_desk.ui import caption
from research_desk.theme import BG, BORDER, BODY, FIELD, INK, INPUT_BORDER, MUTED, SELECT, SURFACE
from .store import RELATIONS


STYLES = {
    'Supports': ('#50C5B9', ()),
    'Challenges': ('#F2B6A4', (7, 4)),
    'Adds context': ('#A6B9E8', (2, 4)),
}
_SECTION_LABELS = {
    'claims': 'Claims', 'evidence': 'Evidence', 'questions': 'Open questions',
    'notes': 'Research notes and annotations', 'sources': 'Sources',
}
_TYPES = {
    'article': ('article', 'JOUR'), 'journal article': ('article', 'JOUR'),
    'journal': ('article', 'JOUR'), 'book': ('book', 'BOOK'),
    'report': ('techreport', 'RPRT'), 'dataset': ('misc', 'DATA'),
    'data set': ('misc', 'DATA'), 'web page': ('misc', 'ELEC'),
    'webpage': ('misc', 'ELEC'), 'website': ('misc', 'ELEC'),
    'thesis': ('misc', 'THES'), 'conference paper': ('inproceedings', 'CPAPER'),
}


def _clean(value):
    # Keep exports on one line per field and exclude nonprinting controls.
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in value).split())


def _md(value):
    text = re.sub(r'([\\<>&#*_{}\[\]!~|])', r'\\\1', _clean(value)).replace(chr(96), '\\' + chr(96))
    return re.sub(r'^([+-](?=\s)|\d{1,9}[.)](?=\s))',
                  lambda match: match[0][:-1] + '\\' + match[0][-1], text)


def _paragraphs(value):
    return '\n\n'.join(_md(p) for p in re.split(r'\n\s*\n', value.strip()) if p.strip())


def _authors(source):
    return [part for raw in source.get('authors', '').split(';') if (part := _clean(raw))]


def _short(value, length=95):
    cleaned = _clean(value)
    return cleaned if len(cleaned) <= length else cleaned[:length - 1].rstrip() + '…'


def format_citation(source, *, include_url=True):
    """Readable bibliography entry. Don't fill gaps with invented dates, types or authors."""
    authors = '; '.join(_authors(source))
    date = _clean(source.get('date', ''))
    title = _clean(source.get('title', ''))
    publisher = _clean(source.get('publisher', ''))
    doi = _clean(source.get('doi', ''))
    url = _clean(source.get('url', ''))
    parts = [authors, '(' + date + ')' if date else '', title, publisher,
             'DOI: ' + doi if doi else '', url if include_url else '']
    return ' · '.join(part for part in parts if part)


def _latex(value):
    replacements = {
        '\\': r'\textbackslash{}', '{': r'\{', '}': r'\}', '%': r'\%',
        '#': r'\#', '&': r'\&', '_': r'\_', '$': r'\$',
        '^': r'\textasciicircum{}', '~': r'\textasciitilde{}',
    }
    return ''.join(replacements.get(char, char) for char in value)


def export_citations(sources, format='bibtex'):
    """Export a safe subset of BibTeX or RIS from the metadata the user entered."""
    if format not in ('bibtex', 'ris'):
        raise ValueError('Choose BibTeX or RIS.')
    out = []
    for i, row in enumerate(sources, start=1):
        authors = _authors(row)
        title, date, publisher, doi, url, kind = (
            _clean(row.get(key, '')) for key in ('title', 'date', 'publisher', 'doi', 'url', 'type')
        )
        bibkind, riskind = _TYPES.get(kind.casefold(), ('misc', 'GEN'))
        match = re.match(r'([0-9]{4})(?=$|[-/])', date)
        year = match[1] if match else ''
        if format == 'bibtex':
            key = re.sub(r'[^A-Za-z0-9_-]', '', row.get('id', ''))[:60]
            fields = [('author', ' and '.join(authors)),
                      ('year', year), ('date', date if date != year else ''),
                      ({'article': 'journal', 'techreport': 'institution'}.get(bibkind, 'publisher'), publisher),
                      ('doi', doi), ('url', url)]
            reference = f'source-{key}' if key else f'source-ref-{i}'
            lines = [f'@{bibkind}{{{reference},']
            if title:
                lines.append('  title = {{' + _latex(title) + '}},')
            lines.extend(f'  {field} = {{{_latex(value)}}},' for field, value in fields if value)
            lines.append('}')
        else:
            iso = re.fullmatch(r'([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?', date)
            issued = ('/'.join(part or '' for part in iso.groups()) + '/') if iso else date
            fields = [('TI', title)] + [('AU', author) for author in authors]
            fields += [('PY', year), ('DA', issued if date != year else ''),
                       ('JO' if riskind == 'JOUR' else 'PB', publisher),
                       ('DO', doi), ('UR', url)]
            lines = ['TY  - ' + riskind] + [f'{field}  - {value}' for field, value in fields if value]
            lines.append('ER  -')
        out.append('\n'.join(lines))
    return '\n\n'.join(out) + ('\n' if out else '')


def research_report(board, *, include=None, narrative=None):
    """Create a readable Markdown report with stable source numbers within the board."""
    enabled = set(_SECTION_LABELS if include is None else include)
    sources = {row['id']: row for row in board.get('sources', ())}
    claims = {row['id']: row for row in board.get('claims', ())}
    ref = {ident: f'S{i}' for i, ident in enumerate(sources, start=1)}
    claim_ref = {ident: f'C{i}' for i, ident in enumerate(claims, start=1)}
    evidence_by_claim = defaultdict(list)
    for evidence in board.get('evidence', ()):
        evidence_by_claim[evidence['claimId']].append(evidence)
    lines = ['# ' + _md(board['title'])]
    if description := _paragraphs(board.get('description', '')):
        lines.append(description)
    if draft := _paragraphs(board.get('report', '') if narrative is None else narrative):
        lines.extend(('## Research summary', draft))
    for key, heading in _SECTION_LABELS.items():
        if key not in enabled:
            continue
        lines.append('## ' + heading)
        section = []
        for row in board.get(key, ()):
            if key == 'claims':
                links = evidence_by_claim[row['id']]
                section.append(f"- **{claim_ref[row['id']]}** {_md(row['text'])}" +
                               ('' if links else ' _(no evidence linked)_'))
            elif key == 'evidence':
                claim = claims[row['claimId']]
                source = sources[row['sourceId']]
                section.append(f"- **{claim_ref[claim['id']]} · {ref[source['id']]} · "
                               f"{_md(row['relation'])}**: {_md(claim['text'])} / {_md(source['title'])}"
                               + (f" · {_md(row['notes'])}" if row.get('notes') else ''))
            elif key == 'questions':
                section.append('- ' + _md(row['text']))
            elif key == 'notes':
                source = sources.get(row.get('sourceId'))
                anchor = f" · {ref[source['id']]} {_md(source['title'])}" if source else ''
                if row.get('location'):
                    anchor += ' · ' + _md(row['location'])
                section.append(f"- **{_md(row['title'])}**{anchor}: {_md(row['text'])}")
            else:
                url = _clean(row.get('url', ''))
                link = (f'<{url}>' if re.fullmatch(r'https?://[^<>\s]+', url, re.I) else _md(url))
                section.append(f"- **{ref[row['id']]}** {_md(format_citation(row, include_url=False))}"
                               + (f' · {link}' if link else '')
                               + (f" · {_md(row['notes'])}" if row.get('notes') else ''))
        lines.append('\n'.join(section) if section else 'None recorded.')
    return '\n\n'.join(lines) + '\n'


class EvidenceMap(tk.Frame):
    """A bipartite claim/source map with keyboard selection and a readable detail pane."""

    def __init__(self, parent, board):
        super().__init__(parent, bg=BG)
        self.claims = {row['id']: row for row in board.get('claims', ())}
        self.sources = {row['id']: row for row in board.get('sources', ())}
        self.evidence = {row['id']: row for row in board.get('evidence', ())}
        self.links = defaultdict(list)
        for ident, row in self.evidence.items():
            self.links[row['claimId']].append(ident)
            self.links[row['sourceId']].append(ident)
        self.selected = None
        self.selection_items = {}
        self._targets = {}
        self._draw_after = None
        self._last_geometry = None

        controls = tk.Frame(self, bg=BG)
        controls.pack(fill='x', pady=(0, 7))
        caption(controls, 'Relationship', 9, INK).pack(side='left', padx=(0, 6))
        self.filter = ttk.Combobox(controls, state='readonly', width=14,
                                   values=('All relationships', *RELATIONS))
        self.filter.current(0)
        self.filter.pack(side='left')
        self.filter.bind('<<ComboboxSelected>>', self._refilter)
        caption(controls, 'Inspect', 9, INK).pack(side='left', padx=(14, 6))
        self.pick = ttk.Combobox(controls, state='readonly', width=22)
        self.pick.pack(side='left', fill='x', expand=True)
        self.pick.bind('<<ComboboxSelected>>', lambda _event: self._pick())
        legend = tk.Frame(self, bg=BG)
        legend.pack(fill='x', pady=(0, 6))
        for symbol, (relation, (color, _)) in zip(('━━', '╍╍', '···'), STYLES.items()):
            caption(legend, symbol + ' ' + relation, 9, color).pack(side='left', padx=(0, 13))

        detail_box = tk.Frame(self, bg=BG)
        detail_box.pack(side='bottom', fill='x', pady=(6, 0))
        self.detail = tk.Text(detail_box, height=3, width=1, wrap='word', bg=FIELD, fg=INK,
                              font=(BODY, 10), padx=8, pady=6, borderwidth=0, takefocus=True,
                              selectbackground=SELECT, selectforeground=INK, highlightthickness=1,
                              highlightbackground=INPUT_BORDER, highlightcolor=INK, state='disabled')
        detail_bar = ttk.Scrollbar(detail_box, orient='vertical', command=self.detail.yview)
        detail_bar.pack(side='right', fill='y')
        self.detail.configure(yscrollcommand=detail_bar.set)
        self.detail.pack(side='left', fill='x', expand=True)
        self.detail.bind('<Tab>', lambda _e: self._focus_detail(False))
        self.detail.bind('<Shift-Tab>', lambda _e: self._focus_detail(True))

        box = tk.Frame(self, bg=BG)
        box.pack(fill='both', expand=True)
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(box, bg=SURFACE, height=195, width=550,
                                highlightthickness=1, highlightbackground=BORDER, takefocus=False)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        ybar = ttk.Scrollbar(box, orient='vertical', command=self.canvas.yview)
        ybar.grid(row=0, column=1, sticky='ns')
        xbar = ttk.Scrollbar(box, orient='horizontal', command=self.canvas.xview)
        xbar.grid(row=1, column=0, sticky='ew')
        self.canvas.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        self.canvas.bind('<Configure>', self._resize)
        self.canvas.bind('<Button-1>', self._canvas_select)
        self.canvas.bind('<Motion>', self._canvas_cursor)
        self.canvas.bind('<Leave>', lambda _event: self.canvas.configure(cursor=''))
        self.canvas.bind('<MouseWheel>', self._wheel)
        self.canvas.bind('<Button-4>', lambda _e: self.canvas.yview_scroll(-1, 'units'))
        self.canvas.bind('<Button-5>', lambda _e: self.canvas.yview_scroll(1, 'units'))

        self._refilter()

    def _focus_detail(self, backwards):
        target = self.detail.tk_focusPrev() if backwards else self.detail.tk_focusNext()
        if target:
            target.focus_set()
        return 'break'

    def _wheel(self, event):
        if event.delta:
            step = max(1, abs(event.delta) // 120)
            self.canvas.yview_scroll(-step if event.delta > 0 else step, 'units')
        return 'break'

    def _edges(self):
        relation = self.filter.get()
        return {ident: row for ident, row in self.evidence.items()
                if relation == 'All relationships' or row['relation'] == relation}

    def _refilter(self, _event=None):
        choices = [(None, 'None')]
        choices += [(ident, f"C{i} · {_short(row['text'], 48)}")
                    for i, (ident, row) in enumerate(self.claims.items(), start=1)]
        choices += [(ident, f"S{i} · {_short(row['title'], 48)}")
                    for i, (ident, row) in enumerate(self.sources.items(), start=1)]
        choices += [(ident, f"E{i} · {row['relation']} · {_short(self.sources[row['sourceId']]['title'], 32)}")
                    for i, (ident, row) in enumerate(self._edges().items(), start=1)]
        self._items = [ident for ident, _ in choices]
        self.pick.configure(values=[label for _, label in choices])
        if self.selected not in self._items:
            self.selected = None
        self._select(self.selected, redraw=True)

    def _pick(self):
        index = self.pick.current()
        if index >= 0:
            self._select(self._items[index], reveal=True)

    def _select(self, ident, *, redraw=False, reveal=False):
        old = self.selected
        self.selected = ident
        self.pick.current(self._items.index(ident))
        if redraw or old != ident:
            y = self.canvas.yview()[0]
            x = self.canvas.xview()[0]
            self._draw()
            self.canvas.yview_moveto(y)
            self.canvas.xview_moveto(x)
        self._describe(ident)
        if reveal and ident in self.selection_items:
            bounds = self.canvas.bbox(self.selection_items[ident])
            region = self.canvas.cget('scrollregion').split()
            if bounds and len(region) == 4:
                full_width, full_height = float(region[2]), float(region[3])
                for first, last, full, view, move in (
                        (bounds[0], bounds[2], full_width, self.canvas.xview, self.canvas.xview_moveto),
                        (bounds[1], bounds[3], full_height, self.canvas.yview, self.canvas.yview_moveto)):
                    start, end = view()
                    if first < start * full or last > end * full:
                        move(max(0, ((first + last) / 2 - (end - start) * full / 2) / full))

    def _describe(self, ident):
        if ident in self.claims:
            title = 'Claim\n' + self.claims[ident]['text']
        elif ident in self.sources:
            row = self.sources[ident]
            title = 'Source\n' + format_citation(row) + ('\n' + row['notes'] if row.get('notes') else '')
        elif ident in self.evidence:
            row = self.evidence[ident]
            title = (row['relation'] + '\nClaim: ' + self.claims[row['claimId']]['text']
                     + '\nSource: ' + self.sources[row['sourceId']]['title']
                     + ('\n' + row['notes'] if row.get('notes') else ''))
        else:
            title = (f'{len(self.claims)} claims · {len(self.sources)} sources · '
                     f'{len(self._edges())} visible connections\n'
                     'Select a node or line, or use Inspect.')
        if ident in self.claims or ident in self.sources:
            tally = {relation: 0 for relation in RELATIONS}
            for edge in self.links[ident]:
                tally[self.evidence[edge]['relation']] += 1
            title += '\n' + ' · '.join(f'{count} {relation.lower()}' for relation, count in tally.items() if count)
            if not self.links[ident]:
                title += 'No evidence linked.'
        self.detail.configure(state='normal')
        self.detail.delete('1.0', 'end')
        self.detail.insert('1.0', title)
        self.detail.configure(state='disabled')

    def _resize(self, event):
        new = (event.width, event.height)
        if new != self._last_geometry and self._draw_after is None:
            self._draw_after = self.after_idle(self._redraw_resized)

    def _redraw_resized(self):
        self._draw_after = None
        self._draw()

    def destroy(self):
        if self._draw_after is not None:
            self.after_cancel(self._draw_after)
            self._draw_after = None
        super().destroy()

    def _target(self, event):
        # Use hit testing, rather than rebuilding Tcl callback registrations after each redraw.
        items = self.canvas.find_overlapping(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y),
                                             self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        for item in reversed(items):
            for tag in self.canvas.gettags(item):
                if tag in self._targets:
                    return self._targets[tag]
        return None

    def _canvas_select(self, event):
        if (ident := self._target(event)) is not None:
            self._select(ident)

    def _canvas_cursor(self, event):
        self.canvas.configure(cursor='hand2' if self._target(event) else '')

    def _draw(self):
        canvas = self.canvas
        view_width, view_height = canvas.winfo_width(), canvas.winfo_height()
        self._last_geometry = (view_width, view_height)
        width = max(530, view_width - 2)
        max_rows = max(len(self.claims), len(self.sources), 1)
        height = max(view_height - 2, 63 + max_rows * 52)
        canvas.delete('all')
        canvas.configure(scrollregion=(0, 0, width, height))
        self.selection_items = {}
        self._targets = {}
        node_w = min(315, (width - 130) // 2)
        left_x, right_x = 16, width - 16 - node_w
        canvas.create_text(left_x, 17, anchor='w', text='Claims', fill=INK, font=(BODY, 10, 'bold'))
        canvas.create_text(right_x, 17, anchor='w', text='Sources', fill=INK, font=(BODY, 10, 'bold'))

        edges = self._edges()
        connected = defaultdict(list)
        relevant = {self.selected}
        if self.selected in edges:
            relevant.update((edges[self.selected]['claimId'], edges[self.selected]['sourceId']))
        for ident, row in edges.items():
            connected[row['claimId']].append(ident)
            connected[row['sourceId']].append(ident)
            if self.selected in (row['claimId'], row['sourceId']):
                relevant.add(ident)
                relevant.update((row['claimId'], row['sourceId']))
        positions = {ident: 56 + 52 * i for column in (self.claims, self.sources)
                     for i, ident in enumerate(column)}
        anchor_y = {(ident, edge_id): positions[ident] +
                    (0 if len(group) == 1 else -13 + 26 * position / (len(group) - 1))
                    for ident, group in connected.items()
                    for position, edge_id in enumerate(group)}
        distance = right_x - (left_x + node_w)
        for i, (ident, row) in enumerate(edges.items()):
            x1, x2 = left_x + node_w, right_x
            y1 = anchor_y[(row['claimId'], ident)]
            y2 = anchor_y[(row['sourceId'], ident)]
            color, dash = STYLES[row['relation']]
            tag = f'connector{i}'
            self.selection_items[ident] = tag
            canvas.create_line(x1, y1, x1 + distance * .43, y1,
                               x2 - distance * .43, y2, x2, y2, smooth=True,
                               splinesteps=18, dash=dash, fill=color if (
                                   self.selected is None or ident in relevant) else INPUT_BORDER,
                               width=4 if ident == self.selected else 2,
                               activewidth=5, activefill=color, tags=(tag,))
            self._targets[tag] = ident
        if self.selected in edges:
            canvas.tag_raise(self.selection_items[self.selected])
        for group, x, prefix, key in ((self.claims, left_x, 'C', 'text'),
                                      (self.sources, right_x, 'S', 'title')):
            for i, (ident, row) in enumerate(group.items(), start=1):
                y = positions[ident]
                tag = f'node{prefix}{i}'
                self.selection_items[ident] = tag
                canvas.create_rectangle(x, y - 19, x + node_w, y + 19,
                                        fill=SELECT if ident in relevant else FIELD,
                                        outline=INK if ident == self.selected else BORDER, tags=(tag,))
                canvas.create_text(x + 9, y, text=f'{prefix}{i} · {_short(row[key], min(62, (node_w - 18) // 4))}',
                                   anchor='w', width=node_w - 18,
                                   fill=INK if self.selected is None or ident in relevant else MUTED,
                                   font=(BODY, 8), tags=(tag,))
                self._targets[tag] = ident
            if not group:
                canvas.create_text(x, 50, anchor='w', text='None yet', fill=MUTED, font=(BODY, 9))

