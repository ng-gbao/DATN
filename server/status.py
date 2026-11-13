"""Read the local consumer snapshot; never exposes credentials or telemetry."""

import json
import os
import time
from pathlib import Path


def main():
    path = Path(os.environ.get("READY_PATH", "/state/ready")).with_name("status.json")
    status = json.loads(path.read_text())
    status["snapshot_age_seconds"] = round(time.time() - status["observed_at"], 2)
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
