"""Import the supplied archive into the local data directory and seed SQLite."""
import argparse
import json
from zipfile import ZipFile

from app.catalogue import DATA, seed

FILES = ("README.md", "restaurants.json", "restaurants.csv", "dishes.json", "dishes.csv", "intents.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    args = parser.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.archive) as archive:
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
    print("Imported 120 restaurants and 3,000 dishes.")


if __name__ == "__main__":
    main()
