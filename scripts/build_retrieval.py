"""Download the pinned local model on request and build the persistent dish index."""
import argparse
import shutil
from pathlib import Path
from urllib.request import Request, urlopen

from app.catalogue import DATA
from app.embedding import MODEL_ID, MODEL_REVISION


def download_model(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for remote, local in (("onnx/model.onnx", "model.onnx"), ("tokenizer.json", "tokenizer.json")):
        destination = directory / local
        if destination.exists():
            print(f"Using existing {local}")
            continue
        url = f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/{remote}?download=true"
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            with urlopen(Request(url, headers={"User-Agent": "TwiggyGenie-local-index/1.0"}), timeout=120) as response:
                with temporary.open("wb") as output:
                    shutil.copyfileobj(response, output, length=1024 * 1024)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
        print(f"Downloaded {local}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", help="Download missing pinned model files from Hugging Face")
    parser.add_argument("--force", action="store_true", help="Rebuild even if the index fingerprint matches")
    parser.add_argument("--directory", type=Path, default=DATA / "retrieval")
    args = parser.parse_args()
    if args.download:
        download_model(args.directory / "model")
    from app.retrieval import build_index

    print(build_index(args.directory, force=args.force))


if __name__ == "__main__":
    main()
