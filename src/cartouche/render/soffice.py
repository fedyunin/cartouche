"""Locate and run LibreOffice (soffice) in headless mode."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ENV_VAR = "CARTOUCHE_SOFFICE"


def _candidates() -> list[Path]:
    if sys.platform == "win32":
        roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)")]
        return [Path(r) / "LibreOffice" / "program" / "soffice.exe" for r in roots if r]
    if sys.platform == "darwin":
        return [
            Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
            Path.home() / "Applications/LibreOffice.app/Contents/MacOS/soffice",
        ]
    return [
        Path("/usr/bin/soffice"),
        Path("/usr/local/bin/soffice"),
        Path("/opt/libreoffice/program/soffice"),
        Path("/snap/bin/libreoffice"),
    ]


def find_soffice(explicit: str | os.PathLike[str] | None = None) -> Path | None:
    """Find soffice: explicit path, $CARTOUCHE_SOFFICE, PATH, then standard install locations."""
    for value in (explicit, os.environ.get(ENV_VAR)):
        if value:
            p = Path(value)
            return p if p.is_file() else None
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return next((p for p in _candidates() if p.is_file()), None)


def to_pdf(src: Path, outdir: Path, soffice: Path, timeout: float = 300) -> Path:
    """Convert a document to PDF with an isolated LibreOffice profile; return the PDF path."""
    outdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cartouche-lo-") as profile:
        cmd = [
            str(soffice),
            f"-env:UserInstallation={Path(profile).as_uri()}",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(outdir),
            str(src),
        ]
        subprocess.run(cmd, check=True, capture_output=True, timeout=timeout)
    pdf = outdir / (src.stem + ".pdf")
    if not pdf.is_file():
        raise RuntimeError(f"LibreOffice did not produce {pdf}")
    return pdf
