"""Pictures for a model that can see them. Code that a model wrote is never run: checks.py works out its formulas instead."""
import base64
import mimetypes


def image_to_data_url(local_path: str) -> str:
    """Reads a local image file and returns a data:image/...;base64,... URL for multimodal models."""
    mime, _ = mimetypes.guess_type(local_path)
    mime = mime or "image/png"
    with open(local_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime};base64,{b64}"
