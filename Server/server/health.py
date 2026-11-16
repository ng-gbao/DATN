import os
import sys
import time
from pathlib import Path


def main():
    try:
        age = (
            time.time()
            - Path(os.environ.get("READY_PATH", "/state/ready")).stat().st_mtime
        )
        sys.exit(0 if 0 <= age < 30 else 1)
    except OSError:
        sys.exit(1)


if __name__ == "__main__":
    main()
