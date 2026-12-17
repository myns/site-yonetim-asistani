"""Arıza kayıtları, giden mesajlar, site günlüğü ve yönetici kuyruğu (SQLite).

Dosya ilk açılışta veri/*.json içindeki örnek kayıtlarla dolar. Silinirse örnek haline döner.
Testler DEPO_YOLU ile geçici bir dosya kullanır.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
ACIK_DURUMLAR = ("acik", "atandi", "parca_bekliyor")

SEMA = """
CREATE TABLE IF NOT EXISTS arizalar (
    kayit_no TEXT PRIMARY KEY, yer TEXT, tur TEXT, aciklama TEXT, acilis TEXT, oncelik TEXT,
    hedef_tarih TEXT, durum TEXT, gorevli_no TEXT, gorevli_notu TEXT, onaylayan TEXT);
CREATE TABLE IF NOT EXISTS bildirenler (kayit_no TEXT, kullanici_no TEXT, PRIMARY KEY (kayit_no, kullanici_no));
CREATE TABLE IF NOT EXISTS on_kayitlar (
    on_no TEXT PRIMARY KEY, kullanici_no TEXT, yer TEXT, tur TEXT, aciklama TEXT, oncelik TEXT,
    hedef_tarih TEXT, gorevli_no TEXT, kullanildi INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS mesajlar (zaman TEXT, alici_no TEXT, kayit_no TEXT, metin TEXT);
CREATE TABLE IF NOT EXISTS gunluk (zaman TEXT, kullanici_no TEXT, tur TEXT, metin TEXT);
CREATE TABLE IF NOT EXISTS yonetici_kuyrugu (zaman TEXT, kullanici_no TEXT, acil INTEGER, ozet TEXT, neden TEXT);
"""


def veri_oku(dosya: str) -> list[dict]:
    return json.loads((KLASOR / "veri" / dosya).read_text(encoding="utf-8"))


def depo_yolu() -> Path:
    return Path(os.getenv("DEPO_YOLU") or KLASOR.parent / "logs" / "site.sqlite")


@contextmanager
def baglan():
    """Tek işlemlik bağlantı: blok hatasız biterse kaydeder, hata olursa geri alır."""
    yol = depo_yolu()
    yol.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(yol)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.executescript(SEMA)
            if not db.execute("SELECT 1 FROM arizalar LIMIT 1").fetchone():
                _ornekleri_yukle(db)
            yield db
    finally:
        db.close()


def _ornekleri_yukle(db: sqlite3.Connection) -> None:
    for k in veri_oku("arizalar.json"):
        db.execute("INSERT OR IGNORE INTO arizalar VALUES (?,?,?,?,?,?,?,?,?,?,'')",
                   [k[a] for a in ("kayit_no", "yer", "tur", "aciklama", "acilis", "oncelik", "hedef_tarih", "durum",
                                   "gorevli_no", "gorevli_notu")])
        db.execute("INSERT OR IGNORE INTO bildirenler VALUES (?,?)", (k["kayit_no"], k["kullanici_no"]))


def simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


def mesaj_yaz(db: sqlite3.Connection, alici_no: str, kayit_no: str, metin: str) -> None:
    """Gönderilecek mesajı kuyruğa koyar. Gerçek kurulumda bu tabloyu SMS ya da WhatsApp servisi okur."""
    db.execute("INSERT INTO mesajlar VALUES (?,?,?,?)", (simdi(), alici_no, kayit_no, metin))


def gunluge_yaz(kullanici_no: str, tur: str, metin: str) -> None:
    with baglan() as db:
        db.execute("INSERT INTO gunluk VALUES (?,?,?,?)", (simdi(), kullanici_no, tur, metin))


def yoneticiye_yaz(kullanici_no: str, ozet: str, neden: str, acil: bool = False) -> None:
    with baglan() as db:
        db.execute("INSERT INTO yonetici_kuyrugu VALUES (?,?,?,?,?)", (simdi(), kullanici_no, int(acil), ozet, neden))


def tablo_oku(ad: str) -> list[dict]:
    """Arayüzdeki yönetici paneli için bir tablonun satırları, yeniden eskiye."""
    if ad not in ("arizalar", "mesajlar", "gunluk", "yonetici_kuyrugu"):
        raise ValueError(f"bilinmeyen tablo: {ad}")
    with baglan() as db:
        return [dict(s) for s in db.execute(f"SELECT * FROM {ad} ORDER BY rowid DESC")]
