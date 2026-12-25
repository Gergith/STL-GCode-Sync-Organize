<div align="center">

# STL & G-code Sync and Organize

**Keeps your STLs and G-code paired, sorted by printer, and sent to the right OctoPrint.**

[Install](#install) · [Set up](#set-up) · [What's new](CHANGELOG.md) · [Report a problem](https://github.com/Gergith/STL-GCode-Sync-Organize/issues)

</div>

Which STL did this G-code come from? And which printer was it sliced for?

This tool picks new files out of your Downloads folder, puts each G-code file next to its model, and uploads it to the OctoPrint of the printer it was sliced for. You keep using your own slicers, and you start every print yourself.

![Models side by side with their G-code for each printer](docs/images/models.png)

Your files stay in ordinary folders:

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
- **Shows it side by side.** See each model in 3D, with its G-code for every printer next to it.
- **Doesn't guess.** Unclear files wait in the Inbox with the reason, and you choose where they go.
- **Right files, right printer.** Each OctoPrint gets only its own printer's G-code, in its main folder.
- **Nothing has to stay on.** If an OctoPrint is off, its files wait until it is back.
- **Careful with your files.** It never deletes or overwrites a file, and it never starts a print.

The app is a page in your browser, but it runs only on your own computer. This is an early version, so it doesn't start with your computer yet and has no icon of its own.

## Install

You need [Python](https://www.python.org/downloads/) 3.9 or newer. There is nothing else to install.

1. [Download the code](https://github.com/Gergith/STL-GCode-Sync-Organize/archive/refs/heads/main.zip) and unzip it.
2. Open a terminal in the unzipped folder.
3. Run `python3 -m stlsync` on a Mac, or `py -m stlsync` on Windows. The app opens in your browser.

Keep the terminal window open while you use it.

## Set up

1. The app opens on **Settings** the first time. Check the folders, add your OctoPrint addresses and API keys, and save.
2. Press **Preview** to see what would move. Nothing is touched yet.
3. If it looks right, press **Sort now**.
4. Turn on **Sort and upload automatically** when you trust it.

| Setting | What it is |
| --- | --- |
| Library folder | The folder everything is sorted into |
| Take new files from | Folders to pick up from. Add the folder your slicer exports to, if it isn't Downloads |
| OctoPrint address | For example `http://octopi.local` |
| API key | A key from OctoPrint's settings, under Application Keys. Leave it empty to skip uploading |
| Words that identify it | Words that show G-code is for this printer |

![Choosing where an unclear file goes](docs/images/inbox.png)

### Bring in the files you already have

In the terminal, `python3 -m stlsync import FOLDER` copies a folder of existing files into the library and leaves the originals alone. Add `--dry-run` to see the result first. G-code you import is uploaded too.

### Keep two computers in sync

Use [Syncthing](https://syncthing.net) to share the whole `3D Prints` folder between them, and run this tool on both. The computers sync whenever both are on. Syncthing copies deletions too, so turn on its file versioning.

## Questions

**Will it move everything in my Downloads folder?**
Only 3D models (`.stl`, `.3mf`, `.obj`, `.step`) and G-code. Zip files are left alone, so unzip them first.

**Why is my file in the Inbox?**
The Inbox shows the reason under each file. Choose the model and printer there, and press **File it**.

**Can I rename or rearrange the model folders?**
Yes. Models are found by file name anywhere under `Models`. Keep the G-code inside a folder named after its printer.

**I deleted a file in OctoPrint. Will it come back?**
No. Each file is only sent once, unless you press **Send again**.

**Can I use it without the browser?**
Yes. `python3 -m stlsync --help` lists the commands. `watch` does the same work in the terminal. Use either the app or `watch`, not both at once.

**Is my API key safe?**
It is stored as plain text in your settings file, outside the library, so it isn't synced. The page never shows a saved key. Don't share that file.

## What has been tested

The app, sorting and uploading were tested with made-up files on OctoPrint 1.11.8 and 2.0.3. MakerBot Desktop G-code hasn't been tried yet, so how it is recognised is a best guess. See the [testing chart](docs/testing.md).

## More

- [What's new](CHANGELOG.md)
- [How it works inside](docs/development.md)

Something wrong, or an idea? [Open an issue](https://github.com/Gergith/STL-GCode-Sync-Organize/issues).

This project is written with the help of AI and checked with automatic tests and trial runs against OctoPrint.

## License

[AGPLv3](LICENSE). This project is not affiliated with OctoPrint, OrcaSlicer, Anycubic, MakerBot or Syncthing. Their names belong to their owners.
