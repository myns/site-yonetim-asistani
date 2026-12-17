"""Terminalden deneme:  python demo.py "asansör hala bozuk" S0001 [--model bulut] [--mod cok]"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from asistan.servis import cevapla, onayla  # noqa: E402


def yazdir(sonuc: dict) -> None:
    print("\n".join(f"  {i:>2}. {adim}" for i, adim in enumerate(sonuc["adimlar"], 1)))
    print(f"\nKarar: {sonuc['davranis']}\n\n{sonuc['yanit']}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Tek bir talebi asistandan geçirir")
    parser.add_argument("talep")
    parser.add_argument("kullanici_no", help="S0001-S0004 sakin, C0001-C0003 çalışan")
    parser.add_argument("--model", default="yerel", choices=["yerel", "bulut"])
    parser.add_argument("--mod", default="tek", choices=["tek", "cok", "oto"])
    args = parser.parse_args()

    sonuc = cevapla(args.talep, args.kullanici_no, args.model, args.mod)
    yazdir(sonuc)
    if sonuc["davranis"] == "netlestir":
        sonuc = cevapla(input("Cevabınız: "), args.kullanici_no, args.model, args.mod, sonuc["oturum_id"])
        yazdir(sonuc)
    if sonuc["onay_bekliyor"]:
        onay = input("Yönetici onayı (e/h): ").strip().lower() == "e"
        yazdir(onayla(sonuc["oturum_id"], onay, "Terminal"))


if __name__ == "__main__":
    main()
