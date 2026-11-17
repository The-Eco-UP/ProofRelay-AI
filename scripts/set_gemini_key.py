"""Safely reset app/.env from the template and set a fresh Gemini API key."""

from __future__ import annotations

from getpass import getpass
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / "app" / ".env"
TEMPLATE_PATH = ROOT / ".env.example"


def main() -> int:
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "app/.env"],
        cwd=ROOT,
        check=False,
    )
    if ignored.returncode != 0:
        print("STOP: Git does not confirm app/.env is ignored. No key was requested or saved.")
        return 2

    if not TEMPLATE_PATH.exists():
        print("STOP: .env.example is missing.")
        return 2

    print("This will replace app/.env with the clean template and insert your NEW Gemini key.")
    print("Paste the key at the hidden prompt. Nothing will appear while typing/pasting.")
    key = getpass("New GOOGLE_API_KEY: ").strip()
    if not key or "\n" in key or "\r" in key:
        print("No valid single-line key received. Nothing was saved.")
        return 2

    lines = TEMPLATE_PATH.read_text(encoding="utf-8").splitlines()
    output: list[str] = []
    found = False
    for line in lines:
        if line.startswith("GOOGLE_API_KEY="):
            output.append("GOOGLE_API_KEY=" + key)
            found = True
        else:
            output.append(line)

    if not found:
        output.insert(0, "GOOGLE_API_KEY=" + key)

    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENV_PATH.write_text("\n".join(output) + "\n", encoding="utf-8")
    ENV_PATH.chmod(0o600)

    print("Saved. app/.env was rebuilt from the clean template.")
    print("Git confirms app/.env is ignored; file permissions are owner-only.")
    print("The key value was not displayed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
