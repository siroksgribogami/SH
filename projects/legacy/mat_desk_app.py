import sys

from main import main


if __name__ == "__main__":
    sys.exit(main(["--secondary", *sys.argv[1:]]))
