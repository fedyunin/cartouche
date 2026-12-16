"""Find a Python that can import QGIS, for the tests that load our output in QGIS."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parent / "qgis"


def _qgis_python() -> tuple[list[str], dict[str, str]] | None:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONWARNINGS="ignore")
    exe = os.environ.get("CARTOUCHE_QGIS_PYTHON")
    if exe:
        return [exe], env
    if sys.platform == "darwin":
        apps = sorted(Path("/Applications").glob("QGIS*.app"))
        for app in reversed(apps):
            res = app / "Contents" / "Resources"
            exe = next(iter(sorted((app / "Contents" / "MacOS").glob("python3.*"))), None)
            if exe and res.is_dir():
                lib = next(iter(sorted(res.glob("python3.*"))), None)
                if lib is None:
                    continue
                env |= {
                    "PYTHONHOME": str(res),
                    "PYTHONPATH": os.pathsep.join(
                        [
                            str(lib),
                            str(lib / "lib-dynload"),
                            str(lib / "site-packages"),
                            str(res / "python"),
                        ]
                    ),
                    "QGIS_PREFIX_PATH": str(app / "Contents" / "MacOS"),
                    "PROJ_DATA": str(res / "qgis" / "proj"),
                    "GDAL_DATA": str(res / "qgis" / "gdal"),
                }
                return [str(exe)], env
    exe = shutil.which("python3")
    if exe and subprocess.run([exe, "-c", "import qgis.core"], capture_output=True).returncode == 0:
        return [exe], env
    return None


QGIS = _qgis_python()


def run_qgis(script: str, paths: list[Path]) -> dict:
    """Run ``tests/qgis/<script>`` with QGIS's Python on ``paths``; returns its JSON."""
    assert QGIS is not None
    cmd, env = QGIS
    run = subprocess.run(
        [*cmd, str(SCRIPTS / script), *map(str, paths)],
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])
