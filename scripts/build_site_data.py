#!/usr/bin/env python3
"""Build combined JSON data for the model comparison site with multi-mode support."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
PROMPTS_DIR = ROOT / "prompts"
STATS_DIR = ROOT / "model_stats"
REFERENCES_DIR = ROOT / "assets" / "prompt-references"
DATA_DIR.mkdir(parents=True, exist_ok=True)

IMAGE_EXTS = {".jpeg", ".jpg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".mpg", ".mpeg", ".mkv", ".webm"}

MODE_WORD_MAP = {
    "t": "Text",
    "i": "Image",
    "v": "Video",
    "a": "Audio",
    "s": "Speech",
}


@dataclass(frozen=True)
class ModeConfig:
    slug: str
    data_dir: Path
    prompts_path: Path
    prompt_explanations_path: Path
    stats_path: Path


@dataclass
class StatsHeader:
    key: str
    label: str
    value_type: str  # currency | duration | integer | number | link | text


def discover_modes() -> List[ModeConfig]:
    configs: List[ModeConfig] = []
    for directory in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        if not directory.is_dir() or not directory.name.endswith("_data"):
            continue
        mode_slug = directory.name[:-5]
        configs.append(
            ModeConfig(
                slug=mode_slug,
                data_dir=directory,
                prompts_path=PROMPTS_DIR / f"{mode_slug}_prompts.csv",
                prompt_explanations_path=PROMPTS_DIR / f"{mode_slug}_prompt_explanations.csv",
                stats_path=STATS_DIR / f"{mode_slug}_stats.csv",
            )
        )
    return configs


def parse_number(raw: Optional[str]) -> Optional[float]:
    if raw is None:
        return None
    value = raw.strip()
    if not value or value == "-":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def normalize(value: str) -> str:
    return "".join(ch.lower() for ch in value if ch.isalnum())


def slugify(name: str) -> str:
    return name.replace("/", "_")


def sanitize_header(label: str) -> str:
    cleaned = re.sub(r"\s+", "_", label.strip())
    cleaned = re.sub(r"[^\w]+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned.strip("_").lower()


def infer_header_type(label: str) -> str:
    lowered = label.strip().lower()
    if lowered == "link":
        return "link"
    if "cost" in lowered or "price" in lowered:
        return "currency"
    if "latency" in lowered or lowered.endswith("(s)") or "seconds" in lowered:
        return "duration"
    if "elo" in lowered:
        return "integer"
    return "number"


def explode_mode_word(mode: str) -> str:
    """Convert a compact slug such as t2i into a descriptive label Text2Image."""
    if not mode:
        return mode
    pieces: List[str] = []
    buffer = ""
    for char in mode:
        if char == "2":
            if buffer:
                pieces.append(_word_from_token(buffer))
                buffer = ""
            pieces.append("2")
            continue
        buffer += char
    if buffer:
        pieces.append(_word_from_token(buffer))
    # Squash sequences such as ["Text", "2", "Image"]
    return "".join(pieces)


def explode_mode_title(mode: str) -> str:
    label = explode_mode_word(mode)
    return label.replace("2", "-to-")


def _word_from_token(token: str) -> str:
    letters = []
    for char in token:
        letters.append(MODE_WORD_MAP.get(char.lower(), char.upper()))
    return "".join(letters)


def load_prompt_explanations(path: Path) -> Dict[str, str]:
    explanations: Dict[str, str] = {}
    if not path.exists():
        return explanations
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            uid = (row.get("UID") or "").strip()
            if not uid:
                continue
            explanation = (row.get("Prompt") or row.get("Explanation") or "").strip()
            if explanation:
                explanations[uid] = explanation
    return explanations


def load_prompts(
    mode: str,
    prompts_path: Path,
    explanations: Dict[str, str],
) -> Tuple[Dict[str, Dict[str, object]], List[Dict[str, object]]]:
    prompts: Dict[str, Dict[str, object]] = {}
    ordered: List[Dict[str, object]] = []
    if not prompts_path.exists():
        return prompts, ordered

    reference_root_candidates: Iterable[Path]
    mode_specific_dir = REFERENCES_DIR / mode
    if mode_specific_dir.exists():
        reference_root_candidates = [mode_specific_dir]
    else:
        reference_root_candidates = [REFERENCES_DIR]

    with prompts_path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            uid = (row.get("UID") or "").strip()
            if not uid:
                continue
            prompt_text = (row.get("Prompt") or "").strip()
            references: List[str] = []
            for base_dir in reference_root_candidates:
                direct_folder = base_dir / uid
                if direct_folder.is_dir():
                    for ref_file in sorted(direct_folder.iterdir()):
                        if ref_file.suffix.lower() in IMAGE_EXTS:
                            references.append(ref_file.relative_to(ROOT).as_posix())
                    break
            else:
                for base_dir in reference_root_candidates:
                    for ref_file in sorted(base_dir.glob(f"{uid}*")):
                        if ref_file.is_file() and ref_file.suffix.lower() in IMAGE_EXTS:
                            references.append(ref_file.relative_to(ROOT).as_posix())
                    if references:
                        break
            prompt_entry = {
                "uid": uid,
                "prompt": prompt_text,
                "explanation": explanations.get(uid, ""),
                "references": references,
            }
            prompts[uid] = prompt_entry
            ordered.append(prompt_entry)
    return prompts, ordered


def load_stats(
    path: Path,
) -> Tuple[Dict[str, Dict[str, object]], Dict[str, Dict[str, object]], List[StatsHeader]]:
    stats_by_slug: Dict[str, Dict[str, object]] = {}
    stats_by_norm: Dict[str, Dict[str, object]] = {}
    headers: List[StatsHeader] = []
    if not path.exists():
        return stats_by_slug, stats_by_norm, headers

    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames or []
        header_cache: Dict[str, StatsHeader] = {}
        for row in reader:
            name = (row.get("Name") or "").strip()
            if not name:
                continue
            slug = slugify(name)
            record: Dict[str, object] = {
                "name": name,
                "slug": slug,
            }
            for field in fieldnames:
                if not field:
                    continue
                trimmed = field.strip()
                lower = trimmed.lower()
                if lower == "name":
                    continue
                value = row.get(field)
                if lower == "link":
                    record["link"] = (value or "").strip() or None
                    header_key = "link"
                    header_type = "link"
                else:
                    header_key = sanitize_header(trimmed)
                    parsed_value = parse_number(value)
                    record[header_key] = parsed_value
                    header_type = infer_header_type(trimmed)
                if header_key not in header_cache:
                    header_cache[header_key] = StatsHeader(
                        key=header_key,
                        label=trimmed,
                        value_type=header_type,
                    )
            stats_by_slug[slug] = record
            stats_by_norm[normalize(name)] = record

        headers = list(header_cache.values())
    return stats_by_slug, stats_by_norm, headers


def detect_media_type(source: Optional[str]) -> str:
    if not source:
        return "unknown"
    ext = Path(source.split("?")[0]).suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    return "unknown"


def find_local_asset(folder: Path, uid: str) -> Optional[str]:
    for ext in IMAGE_EXTS | VIDEO_EXTS:
        candidate = folder / f"{uid}{ext}"
        if candidate.exists():
            return candidate.relative_to(ROOT).as_posix()
    return None


def build_models(
    mode: str,
    data_dir: Path,
    prompts_by_uid: Dict[str, Dict[str, object]],
    stats_by_slug: Dict[str, Dict[str, object]],
    stats_by_norm: Dict[str, Dict[str, object]],
) -> List[Dict[str, object]]:
    models: List[Dict[str, object]] = []
    for directory in sorted(data_dir.iterdir(), key=lambda p: p.name.lower()):
        if not directory.is_dir():
            continue
        comments_path = directory / "comments.csv"
        if not comments_path.exists():
            continue
        slug = directory.name
        stats_record = stats_by_slug.get(slug)
        if not stats_record:
            normalized_key = normalize(slug.replace("_", "/"))
            stats_record = stats_by_norm.get(normalized_key)
        display_name = (
            stats_record.get("name") if stats_record and stats_record.get("name") else slug.replace("_", "/")
        )

        generations: List[Dict[str, object]] = []
        total_score = 0.0
        with comments_path.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                uid = (row.get("UID") or "").strip()
                if not uid:
                    continue
                comment = (row.get("Comment") or "").strip()
                score = parse_number(row.get("Point")) or 0.0
                link = (row.get("Link") or "").strip() or None
                local_asset = find_local_asset(directory, uid)
                media_source = local_asset or link
                media_type = detect_media_type(media_source)
                prompt_entry = prompts_by_uid.get(uid, {})
                generations.append(
                    {
                        "uid": uid,
                        "mediaType": media_type,
                        "mediaUrl": media_source,
                        "mediaPath": local_asset,
                        "link": link,
                        "comment": comment,
                        "score": score,
                        "prompt": prompt_entry.get("prompt"),
                    }
                )
                total_score += score

        count = len(generations)
        average = total_score / count if count else None

        model_entry = {
            "name": display_name,
            "slug": slug,
            "mode": mode,
            "stats": stats_record or {"name": display_name, "slug": slug},
            "benchmarks": {
                "vibe": {
                    "slug": "vibe",
                    "name": "Vibe Eval",
                    "total": total_score,
                    "average": average,
                    "count": count,
                }
            },
            "generations": generations,
        }
        models.append(model_entry)
    return models


def build_mode_payload(config: ModeConfig) -> Optional[Dict[str, object]]:
    explanations = load_prompt_explanations(config.prompt_explanations_path)
    prompts_by_uid, prompt_list = load_prompts(config.slug, config.prompts_path, explanations)
    stats_by_slug, stats_by_norm, stats_headers = load_stats(config.stats_path)
    models = build_models(config.slug, config.data_dir, prompts_by_uid, stats_by_slug, stats_by_norm)
    if not models and not prompt_list:
        # Skip empty modes
        return None
    label = explode_mode_word(config.slug)
    return {
        "slug": config.slug,
        "label": label,
        "title": explode_mode_title(config.slug),
        "benchmark": {
            "slug": "vibe",
            "name": f"{label} Vibe Eval",
        },
        "statsHeaders": [header.__dict__ for header in stats_headers],
        "prompts": prompt_list,
        "models": models,
    }


def build_payload() -> Dict[str, object]:
    modes_payload: Dict[str, Dict[str, object]] = {}
    for config in discover_modes():
        mode_payload = build_mode_payload(config)
        if mode_payload:
            modes_payload[config.slug] = mode_payload

    payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "modes": modes_payload,
    }
    return payload


def main() -> None:
    payload = build_payload()
    output_path = DATA_DIR / "site-data.json"
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {output_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
