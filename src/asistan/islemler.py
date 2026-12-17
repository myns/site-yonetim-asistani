"""Alan klasöründeki fonksiyonların asistana tanıtıldığı yer.

@model_gorur  -> modelin çağırabileceği okuma aracı; modele giden açıklama fonksiyonun kendi docstring'idir
@onayla_calisir -> yazma işlemi; model yalnızca önerebilir, yönetici onaylarsa akış kodu çalıştırır

İkisinde de ilk parametre kullanici_no'dur: oturumdan gelir, model görmez ve değiştiremez.
"""

import inspect
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class OkumaAraci:
    konu: str
    islev: Callable
    aciklama: str


@dataclass(frozen=True)
class YazmaIslemi:
    konu: str
    islev: Callable      # (kullanici_no, kayit_no, onaylayan) -> ne yapıldığı
    on_izleme: Callable  # (kullanici_no, kayit_no) -> yöneticiye gösterilecek ayrıntı; yapılamıyorsa ValueError
    ne_zaman: str        # modele: hangi durumda, nasıl önerilir


OKUMA: dict[str, OkumaAraci] = {}
YAZMA: dict[str, YazmaIslemi] = {}


def model_gorur(konu: str):
    def kaydet(islev: Callable) -> Callable:
        OKUMA[islev.__name__] = OkumaAraci(konu, islev, " ".join((inspect.getdoc(islev) or "").split()))
        return islev
    return kaydet


def onayla_calisir(ad: str, konu: str, on_izleme: Callable, ne_zaman: str):
    def kaydet(islev: Callable) -> Callable:
        YAZMA[ad] = YazmaIslemi(konu, islev, on_izleme, ne_zaman)
        return islev
    return kaydet
