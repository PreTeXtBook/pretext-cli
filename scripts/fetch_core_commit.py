import argparse
from pathlib import Path
from urllib.request import urlopen
import json
from datetime import datetime
import fileinput
import re
from typing import Any, Dict


def commit_data(repo: str) -> Dict[str, Any]:
    """
    Returns a dictionary containing the date and commit sha from the most recent commit to `repo`
    """
    lastcommit = {}
    url = f"https://api.github.com/repos/pretextbook/{repo}/commits"
    response = urlopen(url)
    data = json.loads(response.read())
    lastcommit["date"] = datetime.strptime(
        data[0]["commit"]["committer"]["date"], "%Y-%m-%dT%H:%M:%SZ"
    )
    lastcommit["sha"] = data[0]["sha"]
    return lastcommit


def pin_latest_runestone() -> None:
    """
    Sets RUNESTONE_VERSION to the latest release of Runestone Services
    """
    # Runestone's CDN refuses requests from urllib, so ask GitHub instead.
    url = "https://api.github.com/repos/RunestoneInteractive/rs/releases/latest"
    version = json.loads(urlopen(url).read())["tag_name"]
    # This is about to be written into a Python file, so accept only a version.
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)+", version):
        raise RuntimeError(f"Unexpected Runestone Services version: {version!r}")
    init_path = Path(__file__).parent.parent / "pretext/__init__.py"
    contents, count = re.subn(
        r"^RUNESTONE_VERSION = .*$",
        lambda _: f'RUNESTONE_VERSION = "{version}"',
        init_path.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    if count != 1:
        raise RuntimeError(f"Expected one RUNESTONE_VERSION in {init_path}.")
    init_path.write_text(contents, encoding="utf-8")
    print(f"Set RUNESTONE_VERSION to {version}.")


def main(fetch: bool = True) -> None:
    last_core_commit = commit_data("pretext")

    # Update core commit:
    for line in fileinput.input(
        Path(__file__).parent.parent / "pretext/__init__.py", inplace=True
    ):
        if "CORE_COMMIT" in line:
            print(
                line.replace(
                    line, f"CORE_COMMIT = \"{last_core_commit['sha']}\"".rstrip()
                )
            )
        else:
            print(line.rstrip())
    print(f"Set CORE_COMMIT to {last_core_commit['sha']}.")

    pin_latest_runestone()

    if fetch:
        # Import only now, so that fetch_core reads the updated versions. This also
        # keeps the script free of third-party dependencies when the fetch is skipped.
        import fetch_core

        fetch_core.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Set CORE_COMMIT to the latest core commit and RUNESTONE_VERSION to the latest release of Runestone Services, then fetch both."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="only update CORE_COMMIT and RUNESTONE_VERSION; do not run fetch_core.py",
    )
    main(fetch=not parser.parse_args().skip_fetch)
