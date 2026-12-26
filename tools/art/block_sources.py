"""CC0 source textures of the block atlas (see docs/art/zasoby-zewnetrzne.md). Plain Python: fetches what is missing.

python tools/art/block_sources.py FOLDER
"""

import io
import os
import sys
import urllib.request
import zipfile

AGENT = "asset-reference-fetcher/1.0"
AMBIENTCG = ("Wood049", "Wood062", "Metal046A", "Rust003", "PaintedMetal012")
POLYHAVEN = ("poly_wool_herringbone", "rough_linen")
HDRI = "kloofendal_48d_partly_cloudy_puresky"  # preview renders only
MAPS = {"Color": "color", "NormalGL": "normal", "Roughness": "rough"}
PH_MAPS = {"diff": "color", "nor_gl": "normal", "rough": "rough"}


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def fetch(folder):
    os.makedirs(folder, exist_ok=True)

    def missing(name):
        return not os.path.exists(os.path.join(folder, name))

    def put(name, data):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)

    for asset in AMBIENTCG:
        if not any(missing(f"{asset}_{m}.jpg") for m in MAPS.values()):
            continue
        with zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={asset}_1K-JPG.zip"))) as archive:
            for member in archive.namelist():
                for suffix, short in MAPS.items():
                    if member.endswith(f"_{suffix}.jpg"):
                        put(f"{asset}_{short}.jpg", archive.read(member))
    for asset in POLYHAVEN:
        for suffix, short in PH_MAPS.items():
            if missing(f"{asset}_{short}.jpg"):
                put(f"{asset}_{short}.jpg", get(f"https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{asset}/{asset}_{suffix}_1k.jpg"))
    if missing(f"{HDRI}_1k.hdr"):
        put(f"{HDRI}_1k.hdr", get(f"https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/{HDRI}_1k.hdr"))


if __name__ == "__main__":
    fetch(sys.argv[1])
    print("SOURCES OK")
