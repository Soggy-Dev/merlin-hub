import base64
import mimetypes
import os
import subprocess
import sys
import tempfile
from typing import Tuple

BLOCKED_TOKENS = ["os.system", "subprocess", "shutil.rmtree", "open(", "__import__", "socket", "requests", "urllib"]


def image_to_data_url(local_path: str) -> str:
    """Reads a local image file and returns a data:image/...;base64,... URL for multimodal models."""
    mime, _ = mimetypes.guess_type(local_path)
    mime = mime or "image/png"
    with open(local_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime};base64,{b64}"


def run_verification_python(code: str, timeout_sec: int = 10) -> Tuple[bool, str]:
    """
    Executes M.E.R.L.I.N.'s pure-Python verification script in a locked-down subprocess.
    Recomputes numbers from Round Table reports and CSVs rather than trusting prose.
    """
    if not code or not code.strip():
        return True, "No verification script needed."

    for token in BLOCKED_TOKENS:
        if token in code:
            return False, f"Blocked unsafe operation in verification sandbox: {token}"

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tmp:
        tmp.write(code)
        tmp_path = tmp.name

    try:
        proc = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        output = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode != 0:
            return False, f"Exit {proc.returncode}: {err or output}"
        return True, output or "(Verification script completed with no stdout)"
    except subprocess.TimeoutExpired:
        return False, f"Verification timed out after {timeout_sec}s."
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
