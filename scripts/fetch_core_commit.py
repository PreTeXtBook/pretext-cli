import argparse
from pathlib import Path
from urllib.request import urlopen
import json
from datetime import datetime
import fileinput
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

    if fetch:
        # Import only now, so that fetch_core reads the updated CORE_COMMIT. This also
        # keeps the script free of third-party dependencies when the fetch is skipped.
        import fetch_core

        fetch_core.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Set CORE_COMMIT to the latest core commit, then fetch that core."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="only update CORE_COMMIT; do not run fetch_core.py",
    )
    main(fetch=not parser.parse_args().skip_fetch)
