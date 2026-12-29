"""Download the official files. Existing files are kept; use --refresh to replace them."""
import argparse
from pathlib import Path
import urllib.request

RAW = Path(__file__).parent.parent / "data" / "raw"
SAMPLES = "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SISAGUA/vigilancia_parametros_basicos_{}_csv.zip"
SUPPLIERS = "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SISAGUA/controle_mensal_parametros_basicos_{}_csv.zip"
TOWNS = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"


def fetch(url, path, refresh=False):
    if path.exists() and not refresh:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=600) as answer, open(part, "wb") as out:
        while block := answer.read(1 << 20):
            out.write(block)
        expected = answer.headers.get("Content-Length")
    if expected and part.stat().st_size != int(expected):
        raise OSError(f"{url}: got {part.stat().st_size} of {expected} bytes")
    part.replace(path)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("first", type=int)
    args.add_argument("last", type=int)
    args.add_argument("--refresh", action="store_true")
    args = args.parse_args()
    fetch(TOWNS, RAW / "ibge.json", args.refresh)
    for year in range(args.first, args.last + 1):
        fetch(SAMPLES.format(year), RAW / f"vigilancia_{year}.zip", args.refresh)
        if year >= 2023:
            fetch(SUPPLIERS.format(year), RAW / f"controle_{year}.zip", args.refresh)
        print("ready", year)
