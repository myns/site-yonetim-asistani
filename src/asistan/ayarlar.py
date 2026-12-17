"""Ayarlar .env'den okunur; model adı, adres ve anahtar kodda yazmaz."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJE_KOKU = Path(__file__).resolve().parents[2]
load_dotenv(PROJE_KOKU / ".env")


def ayar(ad: str) -> str:
    deger = os.getenv(ad, "").strip()
    if not deger:
        raise RuntimeError(f"{ad} tanımlı değil. .env dosyasını kontrol edin (.env.example'a bakın).")
    return deger


def model_getir(tur: str = "yerel"):
    """"yerel" -> Ollama (ücretsiz, veri makineden çıkmaz), "bulut" -> .env'deki BULUT_MODEL."""
    if tur == "yerel":
        from langchain_ollama import ChatOllama

        # num_ctx: Ollama'nın varsayılan 4096 token'lık penceresi taslak istemine yetmiyor, istem sessizce kesiliyor
        return ChatOllama(model=ayar("OLLAMA_MODEL"), base_url=ayar("OLLAMA_URL"), temperature=0, reasoning=False,
                          num_ctx=int(os.getenv("OLLAMA_NUM_CTX") or 8192))
    if tur == "bulut":
        from langchain_anthropic import ChatAnthropic

        ayar("ANTHROPIC_API_KEY")  # yoksa erken ve anlaşılır hata
        return ChatAnthropic(model=ayar("BULUT_MODEL"), max_tokens=4096)
    raise ValueError(f"Bilinmeyen model türü: {tur!r} ('yerel' ya da 'bulut')")


def cikti_yontemi(model_turu: str) -> str:
    """Yapılandırılmış çıktı: bulut modelde şemayı API zorlar, Ollama'da araç çağrısı daha güvenilir çalışıyor."""
    return "function_calling" if model_turu == "yerel" else "json_schema"


def embedding_getir():
    from langchain_ollama import OllamaEmbeddings

    return OllamaEmbeddings(model=ayar("EMBED_MODEL"), base_url=ayar("OLLAMA_URL"))
