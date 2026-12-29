"""`python -m datenstrecke` and the short name `ds` are the program `datenstrecke`."""

import os
import sys

from datenstrecke.program import program_find


def main() -> None:
    os.execv(program_find(), ["datenstrecke", *sys.argv[1:]])


if __name__ == "__main__":
    main()
