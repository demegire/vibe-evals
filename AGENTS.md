# Repository Guidelines

## Project Structure & Module Organization
The root holds two orchestration scripts: `test.py` generates fresh images through the FAL client and `squares.py` assembles 4x4 contact sheets from each provider folder. Generated assets live in provider-named directories such as `fal-ai_*`, `bria_text-to-image_3.2`, `local-wan-2.2`, and `chatgpt`; keep new outputs inside their provider folder so the grid builder continues to autodetect them. Prompt sources (`prompts_with_uid.csv`) and summary metrics (`stats.csv`) stay at the top level; stage any ad-hoc working copy as `extra.csv` so `test.py` can resolve it.

## Build, Test, and Development Commands
Run `python -m venv .venv` followed by `.venv\Scripts\activate` to isolate dependencies. Install runtime libraries with `python -m pip install pandas Pillow requests fal_client`. Trigger a generation sweep using `python test.py`, which iterates the UID/prompt table for every model listed inside the script. Regenerate contact sheets whenever new imagery lands with `python squares.py`; the script walks immediate subfolders and writes both 4K and 1024px composites.

## Coding Style & Naming Conventions
Stick to Python 3.11+ and four-space indentation; keep modules import-light and prefer top-level functions over classes. Use snake_case for files, folders, and variables (`generate_and_save`, `fal-ai_flux-pro_v1.1-ultra`). Follow the existing pattern of composable helper functions and add docstrings when side effects are non-obvious. Paths are handled with `pathlib.Path`; mirror that when you expand file IO.

## Testing Guidelines
Before sweeping the full prompt list, test new logic against a trimmed CSV copy to avoid expensive API calls. Validate any new folder with `python squares.py` and inspect the emitted `_square_4k.jpeg` and `_square_1024.jpeg` assets for layout regressions. Capture timing and failure stats in `stats.csv` when possible; prefer lightweight assertions or smoke checks over large fixtures until a dedicated test suite emerges.

## Commit & Pull Request Guidelines
Keep commits focused and message them in the imperative mood, e.g. `Add fallback image guard`. Reference the affected model folders or prompt sources in the body when context helps future triage. Pull requests should outline the dataset touched, list commands run (`python test.py`, `python squares.py`), and attach sample outputs or links to regenerated assets.
