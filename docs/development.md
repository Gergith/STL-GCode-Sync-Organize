# How it works inside

Python 3.9+, standard library only. Run the tests with `python3 -m unittest`.

| File | Job |
| --- | --- |
| `stlsync/rules.py` | Reads G-code, detects the printer, compares names |
| `stlsync/library.py` | Moves files into the library |
| `stlsync/octoprint.py` | Uploads and keeps track of what was sent |
| `stlsync/engine.py` | One round of sorting and uploading |
| `stlsync/config.py` | Reads, checks and saves the settings |
| `stlsync/web.py` | The app's web server |
| `stlsync/page.html` | The page itself, with no outside libraries |
| `stlsync/cli.py` | Commands |

## Detecting the printer

If the G-code has a `printer_model` setting, only that is compared with each printer's `identify` words. Otherwise the comments at the start and end of the file are, skipping lines that name a model file. Exactly one printer must match.

## Pairing

The G-code name must equal the model name, ignoring case, spaces, dashes and underscores, once OrcaSlicer's default `_{filament}_{print time}` ending is removed. A name that only starts the same is not a match. If several models share the name, `max_z_height` is compared with the STL's height. The object name inside the G-code is only shown as a hint.

## Uploading

A file is waiting if it has no marker in `.stlsync/uploaded/<printer>/`. Markers are empty files named after the SHA-1 of the G-code, so two computers can create the same one without a sync conflict. Before sending, the name, size and hash are compared with OctoPrint's list. OctoPrint 2.0.3 didn't report a hash in our test, so there only the name and size count. A different file with the same name is reported and never replaced.

## The app

It listens on `127.0.0.1` only. Requests for any other host name are refused, and every action needs a token that only the page has, so other websites can't use it. File names are always added as text, never as HTML. `Server` and `App` don't depend on the browser, so a desktop window can be put around the same page later.

## Screenshots

They come from demo data and two local OctoPrints:

1. `python3 docs/screenshots/demo.py FOLDER URL1 KEY1 URL2 KEY2` makes a pretend home folder.
2. Start the app with `HOME` set to that folder and `--no-browser`.
3. `node docs/screenshots/take.js http://127.0.0.1:8737 VERSION "OctoPrint VERSIONS"` takes the pictures. It needs Playwright.

A test fails if the changelog, testing chart or screenshots are behind the version.

## Releases

Add the new version at the top of `CHANGELOG.md` and push it to `main`. `.github/workflows/release.yml` then publishes a release with that part of the changelog as its notes.
