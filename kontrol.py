"""Kurulum tamam mı?  python kontrol.py
Model çağırmaz. Eksik bir şey varsa ne yapılacağını yazar."""

import json
import os
import sys
import urllib.request
from pathlib import Path

KOK = Path(__file__).parent
sys.path.insert(0, str(KOK / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def ollama_modelleri(adres: str) -> list[str] | None:
    """Ollama'da kurulu modeller; ulaşılamıyorsa None."""
    try:
        with urllib.request.urlopen(f"{adres}/api/tags", timeout=5) as yanit:
            return [m["name"] for m in json.load(yanit)["models"]]
    except OSError:
        return None


def main() -> int:
    if not (KOK / ".env").exists():
        print("✗ .env yok. .env.example dosyasını .env adıyla kopyalayın.")
        return 1
    try:
        from asistan.alan import ALAN
        from asistan.rag.arama import IndeksYok, indeksi_yukle
    except ModuleNotFoundError as e:
        print(f"✗ Paket eksik: {e.name}. Çalıştırın: pip install -r requirements.txt")
        return 1

    kurulu = ollama_modelleri(os.getenv("OLLAMA_URL", ""))
    embedding, yerel = os.getenv("EMBED_MODEL", ""), os.getenv("OLLAMA_MODEL", "")

    def var_mi(model: str) -> bool:
        return any(m == model or m.startswith(f"{model}:") for m in kurulu or [])

    try:
        indeks = f"{len(indeksi_yukle()[1])} parça"
    except IndeksYok:
        indeks = ""

    # (ad, tamam mı, zorunlu mu, yapılacak)
    satirlar = [
        (f"Alan: {ALAN['ad']}", True, True, ""),
        ("Ollama çalışıyor", kurulu is not None, True, "Ollama'yı başlatın (OLLAMA_URL doğru mu?)"),
        (f"Embedding modeli: {embedding}", var_mi(embedding), True, f"ollama pull {embedding}"),
        (f"Kural indeksi {indeks}".strip(), bool(indeks), True, "PYTHONPATH=src python -m asistan.rag.indeksle"),
        ("Bulut model anahtarı", bool(os.getenv("ANTHROPIC_API_KEY", "").strip()), False, "bulut model için .env içine yazın"),
        (f"Yerel model: {yerel}", var_mi(yerel), False, f"yerel model için: ollama pull {yerel}"),
    ]
    for ad, tamam, zorunlu, yapilacak in satirlar:
        print(f"{'✓' if tamam else '✗' if zorunlu else '-'} {ad}" + ("" if tamam else f"  ->  {yapilacak}"))
    model_var = any(tamam for _, tamam, zorunlu, _ in satirlar if not zorunlu)
    if not model_var:
        print("\nBulut anahtarı ya da yerel modelden en az biri gerekli.")
    hazir = model_var and all(tamam for _, tamam, zorunlu, _ in satirlar if zorunlu)
    print("\nHazır: streamlit run app.py" if hazir else "\nEksikleri tamamlayıp tekrar çalıştırın.")
    return 0 if hazir else 1


if __name__ == "__main__":
    sys.exit(main())
