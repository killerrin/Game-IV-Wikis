# Game IV Wiki Archives

This is the source export for the EotW, FotV, and Home wikis. It uses the three wiki dumps from `localhost.sql.zip` and the local MediaWiki uploads.

| Folder | Database | Current page sources | Matching uploads |
| --- | --- | ---: | ---: |
| `archive/eotiv` | `killerri_eotW` | 1,007 | 281 |
| `archive/fotv` | `killerri_fotv` | 45 | 6 |
| `archive/home` | `killerri_mediawiki_home` | 27 | 5 |

Each wiki includes a `pages.json` manifest with titles, namespace IDs, categories, redirect flags, and revision timestamps. Page source files use their stable MediaWiki page IDs as filenames. The `.wiki` files contain the original wikitext. The Home wiki also has a CSS page preserved as a `.txt` file. `uploads.json` maps original filenames to their archived paths. The exporter checks upload sizes and verifies SHA-1 against the database when a hash is available.

The export contains current page revisions across the stored namespaces, including templates and redirects. Keep the original SQL ZIP separately for revision history and database recovery. The SMF forum and the wiki template database are outside this export.

## Build and preview locally

Use Python 3.11 or later. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-preview.txt
.\.venv\Scripts\python.exe convert_wikis.py
.\.venv\Scripts\python.exe -m mkdocs build --strict
.\.venv\Scripts\python.exe -m mkdocs serve
```

Open [the local archive](http://127.0.0.1:8000/). The navigation links to all three wiki indexes, their archived main pages, and the conversion summary. MkDocs binds to loopback by default for this project. Press Ctrl+C to stop the preview. After changing the source export or converter, stop the preview, rerun the conversion, and restart the server.

Generated Markdown and copies of the uploads are in `.wiki-preview/docs/`, the static build is in `.wiki-preview/site/`, and the detailed findings are in `.wiki-preview/report.json`. The virtual environment and generated files are ignored by Git. The converter reads the export from `archive/` and reuses stable MediaWiki page IDs for generated paths. Once the dependencies are installed, conversion and preview work offline.

Run `.\.venv\Scripts\python.exe -m unittest discover -s tests` to regenerate the Markdown and check representative archive content.

## Publish with GitHub Pages

In the repository settings, select **Pages → Build and deployment → Source → GitHub Actions**. Publishing from a private personal repository requires GitHub Pro, and the resulting Pages site is public.

Once the workflow is on the default branch, open **Actions → Publish wiki archive → Run workflow** and select that branch. The workflow uses the Pages URL to build links for the project path, runs a strict MkDocs build, and deploys only `.wiki-preview/site/`. The deployment logs link to the site. Repeat the manual run to publish later changes.

## Conversion coverage

- The preview uses the latest exported revisions of Main, File, Help, and Category pages and nonempty discussions. Category membership comes from the manifests, including categories that had members but no stored page.
- Links resolve within their source wiki by default. Links through the three old wiki domains resolve locally when the destination is known. Redirect and superseded titles resolve to the current destination and are omitted from the generated pages, indexes, and search. The conversion report inventories those aliases. Old MediaWiki URL routes would need routing rules if the archive is hosted later.
- Discussions are listed on the wiki index and linked to their articles or files where available. The generated EotW Main Page discussion redacts one direct contact detail. Contributor names and timestamps are preserved.
- Infoboxes retain headings, fields, images, and nested links. The converter handles the EotW calendar, age, and empire templates observed in the export. It also converts the Home tables, basic wiki formatting, and galleries. MediaWiki template styling and the old site CSS are outside the rendering scope.
- Unresolved wiki targets, section links, unavailable images, and conversion fallbacks are listed by source page in the JSON report. Its counts can include repeated targets on different pages. The report tracks links to the excluded template wiki and SMF forum. External URLs are retained where applicable and their destinations were not checked.

User profiles, Project, MediaWiki, and Template pages remain outside the generated site and search. The conversion report inventories them and the omitted discussion placeholders by ID and source path. The raw export retains the original discussion text. Share the generated site directory as the public archive when hosting is approved.

See [the archive triage](TRIAGE.md) for the reviewed link repairs and the remaining recovery priorities.

## Reproduce the extraction

To reproduce the export with Python, point the script at the extracted SQL files, the farm folder with `environments/`, and a new output folder.

```powershell
python .\extract_wikis.py 'C:\path\to\wiki-dumps' 'D:\Programming\wiki' '.\archive-new'
```
