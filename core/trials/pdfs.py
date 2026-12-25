"""Make PDFs from Word files with LibreOffice, for the trials. Skipped where it is not installed."""

import shutil
import subprocess
from pathlib import Path

OFFICE = shutil.which("soffice")


def to_pdf(files: list[Path], folder: Path, home: Path) -> None:
    subprocess.run(
        [OFFICE, f"-env:UserInstallation={home.as_uri()}", "--headless", "--convert-to", "pdf", "--outdir", str(folder), *map(str, files)],
        check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=300,
    )  # fmt: skip
