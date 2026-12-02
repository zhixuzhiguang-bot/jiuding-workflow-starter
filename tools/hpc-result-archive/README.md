# Local indexed archive and restore

Python 3.10+; standard library only. This release adaptation preserves byte-level files, an SQLite source-path index, manifest and SHA256 proof. Packing reads each stored member back before committing a new archive directory. Source files remain in place.

```sh
python doctor.py
python archive.py --source /path/to/source-directory --archive-root /path/to/new-archive
python restore.py --archive-root /path/to/new-archive --source /original/absolute/file --output /path/to/new-output
python test_archive.py
```

The archive destination must be new and outside the source directory. Stop writes to the source while packing. The source tree contains regular files and directories; symlink inputs are rejected. Restore verifies the complete archive before writing one member and preserves an existing output.

`archive_index.sqlite3` maps the exact original absolute path to `chunk/member/bytes`; `SHA_VERIFIED.json` holds package hashes, and `chunks/*.manifest.json` includes per-file hashes. `restore.py` also reads the existing three-column archive index format and optional `TIER_VERIFIED.json` relocation records.

The production-specific remote SSH supervisor, transfer/deletion policies and storage account integration require site operations configuration and are excluded from this portable edition. Local archive creation and recovery are runnable from this package.
