# How it works inside

Python 3.9+, standard library only. Run the tests with `python3 -m unittest`.

| File | Job |
| --- | --- |
| `stlsync/rules.py` | Reads G-code, detects the printer, compares names |
| `stlsync/library.py` | Moves files into the library |
| `stlsync/octoprint.py` | Uploads and keeps track of what was sent |
| `stlsync/cli.py` | Settings and commands |

## Detecting the printer

If the G-code has a `printer_model` setting, only that is compared with each printer's `identify` words. Otherwise the comments at the start and end of the file are, skipping lines that name a model file. Exactly one printer must match.

## Pairing

The G-code name must equal the model name, ignoring case, spaces, dashes and underscores, once OrcaSlicer's default `_{filament}_{print time}` ending is removed. A name that only starts the same is not a match. If several models share the name, `max_z_height` is compared with the STL's height. The object name inside the G-code is only shown as a hint.

## Uploading

A file is waiting if it has no marker in `.stlsync/uploaded/<printer>/`. Markers are empty files named after the SHA-1 of the G-code, so two computers can create the same one without a sync conflict. Before sending, the name, size and hash are compared with OctoPrint's list. OctoPrint 2.0.3 didn't report a hash in our test, so there only the name and size count. A different file with the same name is reported and never replaced.
