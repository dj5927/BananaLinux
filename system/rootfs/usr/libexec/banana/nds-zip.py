#!/usr/bin/env python3
"""Read an NDS member by its ZIP entry, never as a host filesystem path."""
import shutil
import sys
import zlib
from pathlib import Path
from zipfile import BadZipFile, ZipFile

ROM_TYPES = ('.nds', '.dsi', '.cia')


def member(archive):
    return next((item for item in archive.infolist()
                 if not item.is_dir() and item.filename.lower().endswith(ROM_TYPES)), None)


def main(args):
    mode, source, *output = args
    try:
        with ZipFile(source) as archive:
            rom = member(archive)
            if rom is None:
                return 1
            if mode == 'kind' and rom.filename.lower().endswith(('.dsi', '.cia')):
                print('dsi')
                return 0
            # ZipInfo preserves the original filename-byte mapping. Old Korean
            # ZIP entries need not be representable on FAT/exFAT/NTFS.
            with archive.open(rom) as contents:
                if mode == 'kind':
                    print('dsi' if contents.read(19)[18:19] == b'\x03' else 'ds')
                else:
                    with Path(output[0]).open('xb') as dst:
                        shutil.copyfileobj(contents, dst, 1024 * 1024)
                        if dst.tell() != rom.file_size:
                            raise BadZipFile('incomplete ROM')
        return 0
    except (OSError, BadZipFile, EOFError, RuntimeError, NotImplementedError, ValueError, zlib.error) as exc:
        print(f'nds-zip: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4) or (sys.argv[1], len(sys.argv)) not in (('kind', 3), ('extract', 4)):
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
