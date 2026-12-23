# Research Desk

**[Download Windows x64 .exe](https://github.com/itsHaseebAkbar/research-desk/releases/latest/download/Research-Desk.exe)** · [Release notes and checksums](https://github.com/itsHaseebAkbar/research-desk/releases)

**Research Desk is a local-first research workspace for Windows.** Organize sources and citations, map how evidence relates to claims, annotate references, and turn a research board into a report. It runs as an independent Windows desktop app, without an online account.

## What it does

| Area | Workflow |
| --- | --- |
| Sources | Track authors, publication date, publisher, DOI, type, URL, and notes. Search and reuse sources across boards or export citations as BibTeX or RIS. |
| Evidence map | Link claims and sources with **Supports**, **Challenges**, or **Adds context**, then filter and inspect those links. You assign the relationships; the app does not verify claims for you. |
| Notes | Attach a note to a source and add a page, section, or timestamp. Research Desk does not alter the underlying document. |
| Reports | Write a narrative, choose which sections to include, preview it, and export a Markdown file. |

## Download for Windows

Get **Research-Desk.exe** from [GitHub Releases](https://github.com/itsHaseebAkbar/research-desk/releases), save it to a writable folder, and double-click it. The packaged Windows x64 executable includes Python and Tcl/Tk; no separate installation, terminal, or editor is needed. The release page lists available downloads and checksums.

If an executable release is not yet listed, use the source instructions below.

## Development from source

Clone or download the repository. In its folder, run Python 3.11 or newer with Tcl/Tk (the release build uses Python 3.13):

```powershell
py -3 -m tkinter
py -3 app.pyw
```

No additional Python packages are needed to run from source. The `research_desk/` package contains the native interface, evidence map, and local persistence. The separate capture and workspace I/O helpers keep the shared file protocol interoperable without bundling another application.

## Try a sample board

Create a board named **Repair cafe pilot**. Add a claim, “More repairs were completed during the pilot,” and a source named **Sample repair log**, with a note that the log covers three weekends. Link it as **Supports**. Add **Sample observer notes** as **Adds context** and annotate what the notes say about volunteers. Check the connections in **Map**, then open **Report** and export a Markdown summary. These are fictional examples; the app starts empty.

## Storage and optional sharing

The downloadable executable keeps data in `Research Desk Data/writing-studio/research.json` beside the executable. If its folder is not writable, it uses `%LOCALAPPDATA%/Research Desk/writing-studio/research.json` instead. A source checkout continues to use `storage/writing-studio/research.json`. These paths are outside packaged resources and are not part of Git. The legacy `writing-studio` data namespace is retained for optional cross-app compatibility. Back up your workspace before moving it.

For optional local sharing with compatible standalone copies of Quick Capture and Writing Studio, start each app with the same explicit storage root:

```powershell
Research-Desk.exe --workspace "C:\path\to\shared-storage"
```

For source development, use the same argument after `py -3 app.pyw`. All three apps use the `writing-studio` subdirectory under that root. Writing Studio's workspace backup includes Research Desk boards when they share a root. Keep the apps on compatible versions when sharing an existing workspace.

## Tests and contributions

```powershell
py -3 -B -m unittest discover -s tests -v
```

Tests use disposable local data; native UI tests require a Windows desktop with Tk. When opening an issue, include your Python version, Windows version, steps to reproduce, and expected versus observed behavior. Use fictional research data in examples and redact private names, URLs, and file paths. For a proposed change, include a test or reproducible check.

## License and credit

Original concept: **Haseeb Akbar**. The app's original code and documentation are available under the [MIT License](LICENSE). Retain the copyright and permission notice in copies or substantial portions. A link back to the original project is appreciated, not required. Bundled fonts retain their own terms; see [assets/fonts](assets/fonts) for the notices.


### Rebuild the executable (developers only)

Use a dedicated Windows x64 Python 3.13 environment with Tk. Run:

```powershell
py -3.13 -m pip install --require-hashes --only-binary=:all: -r requirements-build.txt
py -3.13 -B build_windows.py
```

The build produces `dist/Research-Desk.exe`, a SHA-256 file and third-party notices. The tag-triggered release workflow tests the source and the exact executable before publishing. The executable is unsigned; check the publisher, release checksum and your security software before opening.
