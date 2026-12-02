"""Command line: python cli.py contacts.csv"""

import sys

from importer import import_rows

STORE = []


def main(argv):
    added = import_rows(argv[0], STORE)
    print(f"Imported {added} rows")


if __name__ == "__main__":
    main(sys.argv[1:])
