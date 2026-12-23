# Research Desk

**Research Desk is a local-first research workspace for Windows.** Organize sources and citations, map how evidence relates to claims, annotate references, and turn a research board into a report. It runs as a standalone Python/Tk desktop app; H OS and an online account are not required.

## What it does

| Area | Workflow |
| --- | --- |
| Sources | Track authors, publication date, publisher, DOI, type, URL, and notes. Search and reuse sources across boards or export citations as BibTeX or RIS. |
| Evidence map | Link claims and sources with **Supports**, **Challenges**, or **Adds context**, then filter and inspect those links. You assign the relationships; the app does not verify claims for you. |
| Notes | Attach a note to a source and add a page, section, or timestamp. Research Desk does not alter the underlying document. |
| Reports | Write a narrative, choose which sections to include, preview it, and export a Markdown file. |

## Quick start

1. Clone or download this repository and open PowerShell in its folder.
2. Use Python 3.11 or newer for Windows with Tcl/Tk support. Check it with `py -3 -m tkinter`; a small demo window should open.
3. Start Research Desk:

   ```powershell
   py -3 app.pyw
   ```

   If your Python install does not include `py`, use `python app.pyw` instead. There are no Python packages to install. The portable runtime is not included in this repository; `Research Desk.cmd` is a shortcut for local copies that already have `runtime/python/pythonw.exe`.

## Try a sample board

Create a board named **Repair cafe pilot**. Add a claim, “More repairs were completed during the pilot,” and a source named **Sample repair log**, with a note that the log covers three weekends. Link it as **Supports**. Add **Sample observer notes** as **Adds context** and annotate what the notes say about volunteers. Check the connections in **Map**, then open **Report** and export a Markdown summary. These are fictional examples; the app starts empty.

## Storage and optional sharing

Boards stay in `storage/writing-studio/research.json` next to the app by default. This folder is excluded from Git, and Research Desk does not automatically read H OS data. Use a separate folder for experiments and back up your workspace before moving it.

For optional local sharing with compatible standalone copies of Quick Capture and Writing Studio, start each app with the same explicit storage root:

```powershell
py -3 app.pyw --workspace "C:\path\to\shared-storage"
```

All three apps use the `writing-studio` subdirectory under that root. Writing Studio's workspace backup includes Research Desk boards when they share a root. Keep the apps on compatible versions when sharing an existing workspace.

## Tests and contributions

```powershell
py -3 -B -m unittest discover -s tests -v
```

Tests use disposable local data; native UI tests require a Windows desktop with Tk. When opening an issue, include your Python version, Windows version, steps to reproduce, and expected versus observed behavior. Use fictional research data in examples and redact private names, URLs, and file paths. For a proposed change, include a test or reproducible check.

## License and credit

Original concept: **Haseeb Akbar**. The app's original code and documentation are available under the [MIT License](LICENSE). Retain the copyright and permission notice in copies or substantial portions. A link back to the original project is appreciated, not required. Bundled fonts retain their own terms; see [assets/fonts](assets/fonts) for the notices.

