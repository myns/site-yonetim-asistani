"""Alan klasöründeki Python dosyalarını yükler. Yüklenince içlerindeki araçlar ve işlemler islemler.py'ye kaydolur;
çekirdek kod arıza ya da aidat kavramını bilmez, yalnızca kayıtlı olanları kullanır."""

import sys
from importlib import import_module

from asistan.alan import ALAN
from asistan.islemler import OKUMA, YAZMA

if str(ALAN["klasor"]) not in sys.path:
    sys.path.insert(0, str(ALAN["klasor"]))

depo = import_module("depo")
mesaj_kurallari = import_module("mesaj_kurallari")
import_module(ALAN["islem_dosyasi"])

__all__ = ["OKUMA", "YAZMA", "depo", "mesaj_kurallari"]
