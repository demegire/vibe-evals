#!/usr/bin/env python3
import os
from pathlib import Path
from PIL import Image

GRID = 4
TILE_SIZE = 1024               # each source image expected 1024x1024
FULL_SIZE = GRID * TILE_SIZE   # 4096
BG_COLOR = (0, 0, 0)           # black for empty cells

VALID_EXTS = {".jpg", ".jpeg", ".png"}

def find_immediate_subdirs(root: Path):
    return [p for p in root.iterdir() if p.is_dir()]

def list_jpegs(directory: Path):
    files = [p for p in directory.iterdir() if p.suffix in VALID_EXTS and p.is_file()]
    files.sort()
    return files

def load_tile(path: Path):
    img = Image.open(path)
    # Ensure RGB and exact tile size; if image isn't 1024x1024, resize with cover+center-crop
    if img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    if (w, h) != (TILE_SIZE, TILE_SIZE):
        # Scale to fill, then center-crop to 1024x1024 to be safe
        scale = max(TILE_SIZE / w, TILE_SIZE / h)
        new_w, new_h = int(w * scale), int(h * scale)
        img = img.resize((new_w, new_h), Image.LANCZOS)
        left = (new_w - TILE_SIZE) // 2
        top = (new_h - TILE_SIZE) // 2
        img = img.crop((left, top, left + TILE_SIZE, top + TILE_SIZE))
    return img

def make_grid(images):
    canvas = Image.new("RGB", (FULL_SIZE, FULL_SIZE), BG_COLOR)
    for idx in range(GRID * GRID):
        row, col = divmod(idx, GRID)
        x = col * TILE_SIZE
        y = row * TILE_SIZE
        if idx < len(images):
            tile = images[idx]
        else:
            tile = Image.new("RGB", (TILE_SIZE, TILE_SIZE), BG_COLOR)
        canvas.paste(tile, (x, y))
    return canvas

def process_folder(folder: Path):
    jpeg_paths = list_jpegs(folder)
    if not jpeg_paths:
        print(f"[skip] No JPEGs found in {folder}")
        return

    # Load up to 16 tiles
    tiles = [load_tile(p) for p in jpeg_paths[:GRID * GRID]]

    grid = make_grid(tiles)

    # Save 4k
    out_4k = folder / f"{folder.name}_square_4k.jpeg"
    grid.save(out_4k, format="JPEG", quality=95, optimize=True)

    # Save downsized 1024x1024
    small = grid.resize((1024, 1024), Image.LANCZOS)
    out_1k = folder / f"{folder.name}_square_1024.jpeg"
    small.save(out_1k, format="JPEG", quality=90, optimize=True)

    print(f"[ok] {folder.name}: wrote {out_4k.name} and {out_1k.name}")

def main():
    root = Path.cwd()
    for subdir in find_immediate_subdirs(root):
        process_folder(subdir)

if __name__ == "__main__":
    main()
