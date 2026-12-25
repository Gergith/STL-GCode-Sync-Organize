"""One round of sorting and uploading."""
from .library import Sorter
from .octoprint import Uploader


def one_pass(cfg, dry_run=False, log=print):
    sorter = Sorter(cfg["library"], cfg["printers"], dry_run, log)
    for folder in [sorter.inbox, *cfg["pickup_folders"]]:
        if folder.is_dir():
            sorter.sort_folder(folder)
    uploader = Uploader(cfg["library"], cfg["printers"], log)
    status = {} if dry_run else uploader.run()
    return sorter.waiting, status, sorter, uploader
