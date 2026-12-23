import json
import os
import re
import uuid
from typing import Any, Dict, List, Tuple

import pandas as pd

import room
from artifacts import UPLOAD_ROOT, describe, extract_zip, uri_for

os.makedirs(UPLOAD_ROOT, exist_ok=True)

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
TEXT_EXTS = (".md", ".txt", ".log", ".py", ".yaml", ".yml", ".diff", ".patch")


def safe_filename(name: str) -> str:
    base = os.path.basename(name or "artifact")
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    return cleaned or "artifact"


def _summarize_csv(path: str, filename: str) -> Dict[str, Any]:
    try:
        df = pd.read_csv(path)
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        stats = {}
        for col in numeric_cols[:12]:
            series = df[col].dropna()
            if len(series) > 0:
                stats[col] = {
                    "min": round(float(series.min()), 6),
                    "max": round(float(series.max()), 6),
                    "mean": round(float(series.mean()), 6),
                    "last": round(float(series.iloc[-1]), 6),
                    "sum": round(float(series.sum()), 6),
                }
        return {
            "filename": filename,
            "rows": int(len(df)),
            "columns": list(df.columns[:20]),
            "numeric_stats": stats,
            "sample_head": df.head(5).to_dict(orient="records"),
        }
    except Exception as exc:
        return {"filename": filename, "parse_error": str(exc)}


def unpack_submission_files(
    sub_id: str,
    source_agent: str,
    raw_files: List[Tuple[str, bytes]],
) -> Dict[str, Any]:
    """
    Saves uploaded files (including unpacking .zip bundles like cfd_run_14.zip),
    extracts CSV numeric stats with Pandas, collects text reports, and catalogs images.
    """
    room.check(sum(len(content) for _, content in raw_files))  # raises before anything is saved
    sub_dir = os.path.join(UPLOAD_ROOT, sub_id)
    os.makedirs(sub_dir, exist_ok=True)

    saved_paths: List[Tuple[str, str]] = []
    archives: List[Tuple[str, str]] = []  # original ZIPs: stored and listed as artifacts next to their contents

    for orig_name, content in raw_files:
        clean = safe_filename(orig_name)
        dest = os.path.join(sub_dir, f"{uuid.uuid4().hex[:6]}_{clean}")
        with open(dest, "wb") as f:
            f.write(content)

        if clean.lower().endswith(".zip"):
            extract_dir = os.path.join(sub_dir, f"zip_{uuid.uuid4().hex[:6]}")
            try:
                saved_paths.extend(extract_zip(dest, extract_dir))
                archives.append((orig_name, dest))
            except Exception as exc:
                print(f"[unpacker] {orig_name} stored without unpacking: {type(exc).__name__}: {exc}", flush=True)
                saved_paths.append((orig_name, dest))
        else:
            saved_paths.append((orig_name, dest))

    return {**catalog(saved_paths, source_agent), "artifacts": [describe(n, p) for n, p in saved_paths + archives]}


def catalog(saved_paths: List[Tuple[str, str]], source_agent: str) -> Dict[str, Any]:
    """Reads what an audit can use (CSV stats, text excerpts, images) from files already on disk."""
    images: List[Dict[str, Any]] = []
    csv_summaries: List[Dict[str, Any]] = []
    text_excerpts: List[Dict[str, str]] = []
    file_manifest: List[str] = []

    for display_name, abs_path in saved_paths:
        rel_url = uri_for(abs_path)
        file_manifest.append(display_name)
        lower = abs_path.lower()

        if lower.endswith(IMAGE_EXTS):
            images.append(
                {
                    "id": uuid.uuid4().hex[:8],
                    "filename": os.path.basename(display_name),
                    "url": rel_url,
                    "local_path": abs_path,
                    "uploaded_by": source_agent,
                }
            )
        elif lower.endswith(".csv"):
            csv_summaries.append(_summarize_csv(abs_path, display_name))
        elif lower.endswith(".json"):
            try:
                with open(abs_path, "r", encoding="utf-8", errors="ignore") as f:
                    snippet = json.dumps(json.load(f))[:3500]
                text_excerpts.append({"filename": display_name, "content": snippet})
            except Exception:
                pass
        elif lower.endswith(TEXT_EXTS):
            try:
                with open(abs_path, "r", encoding="utf-8", errors="ignore") as f:
                    text_excerpts.append({"filename": display_name, "content": f.read(4500)})
            except Exception:
                pass

    return {
        "files": file_manifest,
        "images": images,
        "csv_summaries": csv_summaries,
        "text_excerpts": text_excerpts,
    }
