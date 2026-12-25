<div align="center">

# STL & G-code Sync and Organize

**Keeps your STLs and G-code paired, sorted by printer, and sent to the right OctoPrint.**

[Install](#install) · [Set up](#set-up) · [What's new](CHANGELOG.md) · [Report a problem](https://github.com/Gergith/STL-GCode-Sync-Organize/issues)

</div>

Which STL did this G-code come from? And which printer was it sliced for?

This tool picks new files out of your Downloads folder, puts each G-code file next to its model, and uploads it to the OctoPrint of the printer it was sliced for. You keep using your own slicers, and you start every print yourself.

```
3D Prints/
  Inbox/              anything it isn't sure about
  Models/
    Phone Stand/
      Phone Stand.stl
      Vyper/          Phone Stand_PLA_1h2m.gcode
      Replicator 2/   Phone Stand.gcode
```

- **Pairs files for you.** G-code goes in its model's folder, in a subfolder for its printer.
- **Knows the printer.** It reads the notes your slicer leaves in the G-code, so you don't have to rename anything.
- **Doesn't guess.** Unclear files wait in `Inbox`, with the reason shown. They are paired later if the model turns up.
- **Right files, right printer.** Each OctoPrint gets only its own printer's G-code, in its main folder.
- **Nothing has to stay on.** If an OctoPrint is off, its files wait until it is back.
- **Careful with your files.** It never deletes or overwrites a file, and it never starts a print.

This is an early version that runs in a terminal. It has no window of its own yet and doesn't start with your computer.

## Install

You need Python 3.9 or newer. There is nothing else to install.

1. [Download the code](https://github.com/Gergith/STL-GCode-Sync-Organize/archive/refs/heads/main.zip) and unzip it.
2. Open a terminal in the unzipped folder.
3. Run `python3 -m stlsync init` on a Mac, or `py -m stlsync init` on Windows. This creates your settings file and shows where it is.

On Windows, use `py` wherever this page says `python3`.

## Set up

1. Create a folder called `3D Prints` in your home folder.
2. Open the settings file, `.stlsync/config.json` in your home folder, and fill in the options below.
3. Run `python3 -m stlsync check` to test the folders and OctoPrint connections.
4. Run `python3 -m stlsync run --dry-run` to see what would move, without moving anything.
5. Run `python3 -m stlsync watch` and leave it open. It checks for new files every 30 seconds.

| Setting | What it is |
| --- | --- |
| `library` | The folder everything is sorted into |
| `pickup_folders` | Folders to take new files from. Add the folder your slicer exports to, if it isn't Downloads |
| `check_every_seconds` | How often `watch` looks for new files |
| `printers` | One entry per printer. The name is also the subfolder name |
| `identify` | Words that show G-code is for this printer |
| `url` | The OctoPrint address, for example `http://octopi.local` |
| `api_key` | A key from OctoPrint's settings, under Application Keys. Leave it empty to skip uploading |

### Bring in the files you already have

`python3 -m stlsync import FOLDER` copies a folder of existing files into the library and leaves the originals alone. Add `--dry-run` to see the result first. G-code you import is uploaded too.

### Keep two computers in sync

Use [Syncthing](https://syncthing.net) to share the whole `3D Prints` folder between them, and run this tool on both. The computers sync whenever both are on. Syncthing copies deletions too, so turn on its file versioning.

## Questions

**Will it move everything in my Downloads folder?**
Only 3D models (`.stl`, `.3mf`, `.obj`, `.step`) and G-code. Zip files are left alone, so unzip them first.

**Why is my file in the Inbox?**
`run` and `watch` show the reason. Rename the G-code to match its model, or move it into the right printer folder yourself.

**Can I rename or rearrange the model folders?**
Yes. Models are found by file name anywhere under `Models`. Keep the G-code inside a folder named after its printer.

**I deleted a file in OctoPrint. Will it come back?**
No. Each file is only sent once.

**Is my API key safe?**
It is stored as plain text in your settings file, outside the library, so it isn't synced. Don't share that file.

## What has been tested

Sorting and uploading were tested with made-up files on OctoPrint 1.11.8 and 2.0.3. MakerBot Desktop G-code hasn't been tried yet, so how it is recognised is a best guess. See the [testing chart](docs/testing.md).

## More

- [What's new](CHANGELOG.md)
- [How it works inside](docs/development.md)

Something wrong, or an idea? [Open an issue](https://github.com/Gergith/STL-GCode-Sync-Organize/issues).

This project is written with the help of AI and checked with automatic tests and trial runs against OctoPrint.

## License

[AGPLv3](LICENSE). This project is not affiliated with OctoPrint, OrcaSlicer, Anycubic, MakerBot or Syncthing. Their names belong to their owners.
