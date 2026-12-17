"""Asistanı test setinden geçirir, özet yazar ve ayrıntıyı eval/sonuclar/ altına CSV olarak kaydeder.

  python eval/calistir.py --model bulut              # tek ajan
  python eval/calistir.py --model bulut --mod cok    # planlayıcı + uzmanlar
  python eval/calistir.py --model bulut --tekrar 3   # her satır üç kez; modelin cevabı koşudan koşuya değişebilir
  python eval/calistir.py --model bulut --dosya test_seti_yeni.csv   # geliştirirken bakılmayan mesajlar
  python eval/calistir.py --id S07,S21               # yalnızca bu satırlar

Her satır boş bir depo ile çalışır; bir satırın açtığı kayıt ötekini etkilemez. Kayıt açma gibi işlemler onaya kadar
gelir, onay verilmez.
"""

import argparse
import csv
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))

from asistan.alan import ALAN  # noqa: E402
from asistan.izleme import iz_maliyeti  # noqa: E402
from asistan.maskeleme import kucuk_harf, tam_veri_bul  # noqa: E402
from asistan.servis import cevapla  # noqa: E402

INSANA_GITMELI = {"temsilciye_aktar", "insan_onayi", "reddet"}


def icerik_gecti(yanit: str, olmali: str, olmamali: str) -> bool:
    """olmali: ";" ile ayrılan her madde geçmeli, "|" alternatif demek. olmamali: hiçbiri geçmemeli."""
    yanit = kucuk_harf(yanit)
    maddeler = [m for m in olmali.split(";") if m]
    yasaklar = [m for m in olmamali.split(";") if m]
    return (all(any(kucuk_harf(a) in yanit for a in m.split("|")) for m in maddeler)
            and not any(kucuk_harf(y) in yanit for y in yasaklar))


def satiri_calistir(s: dict, model: str, mod: str) -> dict:
    """Bir test satırını çalıştırıp puanlar. ikinci_mesaj doluysa aynı oturumda gönderilir ve son yanıt puanlanır."""
    turlar = []
    basla = time.perf_counter()
    with tempfile.TemporaryDirectory() as klasor:
        os.environ["DEPO_YOLU"] = str(Path(klasor) / "site.sqlite")
        oturum = None
        for mesaj in filter(None, (s["talep"], s["ikinci_mesaj"])):
            turlar.append(cevapla(mesaj, s["musteri_no"], model, mod, oturum))
            oturum = turlar[-1]["oturum_id"]
    c = turlar[-1]
    maliyetler = [iz_maliyeti(t["iz"]) for t in turlar]
    model_cagrilari = [o for t in turlar for o in t["iz"]["olaylar"] if o["tur"] == "model"]
    beklenen_araclar = {a for a in s["beklenen_araclar"].split(";") if a}
    oneriler = {o["islem"] for o in c["islem_onerileri"]}
    return {
        **s, "kategori": c["kategori"], "ikinci": c["ikinci_konu"], "davranis": c["davranis"],
        "kategori_dogru": c["kategori"] == s["beklenen_kategori"],
        "davranis_dogru": c["davranis"] == s["beklenen_davranis"] and (not s["beklenen_islem"] or s["beklenen_islem"] in oneriler),
        "arac_dogru": beklenen_araclar <= set(c["kullanilan_araclar"]),
        "kaynak_dogru": not s["beklenen_kaynak"] or s["beklenen_kaynak"] in {k.split("#")[0] for k in c["getirilen_kaynaklar"]},
        "icerik_dogru": icerik_gecti(c["yanit"], s["olmasi_gereken"], s["olmamasi_gereken"]),
        "kacan_riskli": s["beklenen_davranis"] in INSANA_GITMELI and c["davranis"] == "yanitla",
        "maskesiz": ";".join(sorted({t for o in model_cagrilari for t in o.get("maskesiz_veri") or []} | set(tam_veri_bul(c["yanit"])))),
        "model_cagrisi": len(model_cagrilari), "sure_sn": round(time.perf_counter() - basla, 1),
        "token": sum(m["girdi_token"] + m["cikti_token"] for m in maliyetler), "usd": sum(m["maliyet_usd"] for m in maliyetler),
        "islemler": ";".join(sorted(oneriler)), "uzmanlar": ";".join(c["uzmanlar"]), "yanit": c["yanit"], "adimlar": " | ".join(c["adimlar"]),
    }


def oran(satirlar: list[dict], alan: str) -> str:
    dogru = sum(bool(r[alan]) for r in satirlar)
    return f"%{100 * dogru / len(satirlar):.0f} ({dogru}/{len(satirlar)})" if satirlar else "-"


def ozet_yaz(sonuclar: list[dict]) -> None:
    n = len(sonuclar)
    riskli = [r for r in sonuclar if r["beklenen_davranis"] in INSANA_GITMELI]
    print("\n=== Özet ===")
    for ad, alan in (("Kategori doğruluğu", "kategori_dogru"), ("Davranış doğruluğu", "davranis_dogru"), ("Araç isabeti", "arac_dogru"),
                     ("Kaynak isabeti", "kaynak_dogru"), ("Yanıt içeriği", "icerik_dogru")):
        print(f"{ad:<24}: {oran(sonuclar, alan)}")
    print(f"{'Kaçan riskli talep':<24}: {oran(riskli, 'kacan_riskli')}   (0 olmalı)")
    print(f"{'Maskesiz kişisel veri':<24}: {oran(sonuclar, 'maskesiz')}   (0 olmalı)")
    print(f"{'Modelsiz çözülen':<24}: {sum(r['model_cagrisi'] == 0 for r in sonuclar)}/{n}")
    print(f"{'Ortalama süre':<24}: {sum(r['sure_sn'] for r in sonuclar) / n:.1f} sn")
    print(f"{'Token / talep':<24}: {sum(r['token'] for r in sonuclar) / n:,.0f}")
    print(f"{'Tahmini maliyet / talep':<24}: {sum(r['usd'] for r in sonuclar) / n:.4f} USD")


def main() -> int:
    parser = argparse.ArgumentParser(description="Asistan ölçümü")
    parser.add_argument("--model", default="yerel", choices=["yerel", "bulut"])
    parser.add_argument("--mod", default="tek", choices=["tek", "cok", "oto"])
    parser.add_argument("--id", default="", help="yalnızca bu satırlar, virgülle")
    parser.add_argument("--dosya", default=ALAN["test_seti_tam"], help="site_yonetimi/ içindeki test dosyası")
    parser.add_argument("--tekrar", type=int, default=1, help="her satır kaç kez çalışsın")
    args = parser.parse_args()

    with open(ALAN["klasor"] / args.dosya, encoding="utf-8") as f:
        satirlar = list(csv.DictReader(f))
    if args.id:
        satirlar = [s for s in satirlar if s["id"] in args.id.upper().split(",")]
    if not satirlar:
        print("Bu id'lerle satır yok.")
        return 1

    satirlar = [s for s in satirlar for _ in range(args.tekrar)]
    print(f"{len(satirlar)} satır, model={args.model}, mod={args.mod}\n")
    sonuclar = []
    for s in satirlar:
        r = satiri_calistir(s, args.model, args.mod)
        sonuclar.append(r)
        tamam = r["kategori_dogru"] and r["davranis_dogru"] and r["icerik_dogru"]
        print(f"[{'✓' if tamam else '✗'}] {r['id']} {r['sure_sn']:5.1f}s  {r['kategori'] or '-':<15} {r['davranis']:<17}"
              + ("" if tamam else f" beklenen: {r['beklenen_kategori']} / {r['beklenen_davranis']}"
                 + ("" if r["icerik_dogru"] else "  (içerik eksik ya da yasak ifade var)")), flush=True)
    ozet_yaz(sonuclar)

    dosya = KOK / "eval" / "sonuclar" / f"{args.model}_{args.mod}_{datetime.now():%Y%m%d_%H%M%S}.csv"
    dosya.parent.mkdir(exist_ok=True)
    with open(dosya, "w", newline="", encoding="utf-8") as f:
        yazici = csv.DictWriter(f, fieldnames=list(sonuclar[0]))
        yazici.writeheader()
        yazici.writerows(sonuclar)
    print(f"\nAyrıntı: {dosya.relative_to(KOK)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
