#!/usr/bin/env python3
"""Build combined JSON data for the model comparison site."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

STATS_PATH = ROOT / "stats.csv"
PROMPTS_PATH = ROOT / "prompts_with_uid.csv"
REFERENCES_DIR = ROOT / "assets" / "prompt-references"

IMAGE_EXTS = [
    ".jpeg",
    ".jpg",
    ".png",
    ".webp",
]
REF_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def parse_number(raw: Optional[str]):
    if raw is None:
        return None
    value = raw.strip()
    if not value or value == "-":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_int(raw: Optional[str]):
    value = parse_number(raw)
    if value is None:
        return None
    return int(value)


def normalize(name: str) -> str:
    return "".join(ch.lower() for ch in name if ch.isalnum())


def slugify(name: str) -> str:
    return name.replace("/", "_")


def load_prompts() -> Dict[str, Dict[str, object]]:
    prompts: Dict[str, Dict[str, object]] = {}
    if not PROMPTS_PATH.exists():
        return prompts
    with PROMPTS_PATH.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            uid = row.get("UID", "").strip()
            if not uid:
                continue
            prompt_text = row.get("Prompt", "").strip()
            references: List[str] = []
            if REFERENCES_DIR.exists():
                direct_folder = REFERENCES_DIR / uid
                if direct_folder.is_dir():
                    for ref_file in sorted(direct_folder.iterdir()):
                        if ref_file.suffix.lower() in REF_EXTS:
                            references.append(ref_file.relative_to(ROOT).as_posix())
                else:
                    for ref_file in sorted(REFERENCES_DIR.glob(f"{uid}*")):
                        if ref_file.is_file() and ref_file.suffix.lower() in REF_EXTS:
                            references.append(ref_file.relative_to(ROOT).as_posix())
            prompts[uid] = {
                "uid": uid,
                "prompt": prompt_text,
                "references": references,
            }
    return prompts


def load_stats():
    stats_by_slug: Dict[str, Dict[str, object]] = {}
    stats_by_norm: Dict[str, Dict[str, object]] = {}
    if not STATS_PATH.exists():
        return stats_by_slug, stats_by_norm
    with STATS_PATH.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            name = row.get("Name", "").strip()
            if not name:
                continue
            slug = slugify(name)
            record = {
                "name": name,
                "slug": slug,
                "costPerImage": parse_number(row.get(" Cost Per Image (1024x1024) (USD)"))
                if " Cost Per Image (1024x1024) (USD)" in row
                else parse_number(row.get("Cost Per Image (1024x1024) (USD)")),
                "costPerMegapixel": parse_number(row.get("Cost Per Megapixel (USD)")),
                "p90Latency": parse_number(row.get("p90 Latency (s)")),
                "elo": parse_int(row.get(" Artificial Analysis ELO"))
                if " Artificial Analysis ELO" in row
                else parse_int(row.get("Artificial Analysis ELO")),
                "link": (row.get(" Link") or row.get("Link") or "").strip() or None,
            }
            stats_by_slug[slug] = record
            stats_by_norm[normalize(name)] = record
    return stats_by_slug, stats_by_norm


def find_image_path(folder: Path, uid: str) -> Optional[str]:
    for ext in IMAGE_EXTS:
        candidate = folder / f"{uid}{ext}"
        if candidate.exists():
            return candidate.relative_to(ROOT).as_posix()
    return None


def build_models(prompts: Dict[str, Dict[str, object]]):
    stats_by_slug, stats_by_norm = load_stats()
    models = []
    for directory in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        if not directory.is_dir():
            continue
        comments_path = directory / "comments.csv"
        if not comments_path.exists():
            continue
        slug = directory.name
        stats_record = stats_by_slug.get(slug)
        if not stats_record:
            normal_key = normalize(slug.replace("_", "/"))
            stats_record = stats_by_norm.get(normal_key)
        display_name = (
            stats_record["name"]
            if stats_record and stats_record.get("name")
            else slug.replace("_", "/")
        )

        images = []
        total_score = 0.0
        with comments_path.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                uid = row.get("UID", "").strip()
                if not uid:
                    continue
                comment = row.get("Comment", "").strip()
                try:
                    score = float(row.get("Point", 0))
                except ValueError:
                    score = 0.0
                image_path = find_image_path(directory, uid)
                prompt_entry = prompts.get(uid, {})
                images.append(
                    {
                        "uid": uid,
                        "path": image_path,
                        "comment": comment,
                        "score": score,
                        "prompt": prompt_entry.get("prompt"),
                    }
                )
                total_score += score
        count = len(images)
        average = total_score / count if count else 0.0
        model_entry = {
            "name": display_name,
            "slug": slug,
            "stats": stats_record,
            "t2iVibeEval": {
                "total": total_score,
                "average": round(average, 3) if count else None,
                "count": count,
            },
            "images": images,
        }
        models.append(model_entry)
    return models


def build_payload():
    prompts = load_prompts()
    models = build_models(prompts)
    payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "models": models,
        "prompts": list(prompts.values()),
    }
    output_path = DATA_DIR / "site-data.json"
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {output_path.relative_to(ROOT)}")


if __name__ == "__main__":
    build_payload()
