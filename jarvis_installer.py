"""Install approved optional packages into the Python environment running Jarvis."""

import subprocess
import sys
import re
import os


APPROVED_PACKAGES = (
    "av",
    "edge-tts",
    "faster-whisper",
    "mammoth",
    "mediapipe",
    "numpy",
    "opencv-python",
    "pyautogui",
    "py-tgcalls[telethon]",
    "pypdf",
    "python-docx",
    "sounddevice",
)


def validate_package_name(package):
    package = str(package).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}(?:\[[A-Za-z0-9,._-]{1,100}\])?", package):
        raise ValueError("Enter a PyPI package name, optionally with extras; command options and URLs aren't accepted.")
    return package


def install_package(package, timeout=300):
    """Install one explicitly requested PyPI package without invoking a shell."""
    package = validate_package_name(package)

    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", package],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout or "pip returned an error").strip()
        raise RuntimeError(f"Installing {package} failed: {detail[-1000:]}")
    return result.stdout.strip()


def parse_requirements(path, max_packages=100):
    """Read a simple requirements.txt, rejecting pip options and remote/VCS references."""
    if not os.path.isfile(path) or os.path.getsize(path) > 1_000_000:
        raise ValueError("Choose a requirements.txt file smaller than 1 MB.")
    packages = []
    with open(path, encoding="utf-8-sig") as source:
        for line_number, raw in enumerate(source, 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if line.startswith(("-", ".", "/")) or "://" in line or " @ " in line:
                raise ValueError(f"Unsupported pip option, local path, or URL on line {line_number}.")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}(?:\[[A-Za-z0-9,._-]{1,100}\])?(?:\s*(?:==|~=|>=|<=|!=|>|<)\s*[A-Za-z0-9.*+_-]+(?:\s*,\s*(?:==|~=|>=|<=|!=|>|<)\s*[A-Za-z0-9.*+_-]+)*)?", line):
                raise ValueError(f"Unsupported requirement syntax on line {line_number}: {line[:100]}")
            packages.append(line)
            if len(packages) > max_packages:
                raise ValueError(f"Requirements file exceeds {max_packages} packages.")
    if not packages:
        raise ValueError("No package requirements were found in that file.")
    return packages


def install_requirements(path, timeout=900):
    packages = parse_requirements(path)
    result = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                             "--no-input", *packages], capture_output=True, text=True,
                            timeout=timeout, check=False)
    if result.returncode:
        detail = (result.stderr or result.stdout or "pip returned an error").strip()
        raise RuntimeError(f"Installing requirements failed: {detail[-1200:]}")
    return result.stdout.strip(), packages
