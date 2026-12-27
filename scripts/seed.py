"""Import the supplied archive (or download from official dataset URL) and seed SQLite."""
import argparse
import json
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from app.catalogue import DATA, seed

DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
FILES = ("README.md", "restaurants.json", "restaurants.csv", "dishes.json", "dishes.csv", "intents.json")


def import_archive(archive_path: Path):
    DATA.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive_path) as archive:
        for name in FILES:
            raw = archive.read("twiggy_genie_v1/" + name)
            (DATA / name).write_bytes(raw)
    restaurants = json.loads((DATA / "restaurants.json").read_text(encoding="utf-8-sig"))
    dishes = json.loads((DATA / "dishes.json").read_text(encoding="utf-8-sig"))
    assert len(restaurants) == 120 and len(dishes) == 3000
    assert len({r["id"] for r in restaurants}) == 120
    assert len({d["id"] for d in dishes}) == 3000
    assert {d["restaurant_id"] for d in dishes} <= {r["id"] for r in restaurants}
    seed()


def ensure_seeded():
    """Ensure dataset JSONs and SQLite DB exist (downloading official archive if missing)."""
    if not (DATA / "restaurants.json").exists() or not (DATA / "dishes.json").exists():
        DATA.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            with urlopen(DATASET_URL, timeout=60) as resp:
                tmp_path.write_bytes(resp.read())
            import_archive(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    else:
        seed()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", nargs="?", help="Path to local twiggy_genie_v1.zip")
    parser.add_argument("--download", action="store_true", help="Download official dataset archive if not provided")
    args = parser.parse_args()
    if args.archive:
        import_archive(Path(args.archive))
    elif args.download:
        ensure_seeded()
    else:
        ensure_seeded()
    print("Imported 120 restaurants and 3,000 dishes.")


if __name__ == "__main__":
    main()
