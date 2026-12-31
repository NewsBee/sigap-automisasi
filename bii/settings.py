"""Konfigurasi lokal privat dan lokasi data yang dapat dipisah dari kode."""
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get('BII_DATA_DIR', BASE)).resolve()
PRIVATE = Path(os.environ.get('BII_PRIVATE_DIR', BASE)).resolve()
LOCAL = PRIVATE / 'bii.local.json'
OPTIONS = json.loads(LOCAL.read_text(encoding='utf-8-sig')) if LOCAL.is_file() else {}


def join_root():
    if 'BII_DATA_DIR' in os.environ:
        # Jangan tafsirkan jalur drive Windows dari konfigurasi lama sebagai jalur Linux.
        return DATA / 'Gabungan'
    return (BASE / OPTIONS.get('join_root','Gabungan')).resolve()


def secret(name):
    value = Path(os.environ[name]).read_text(encoding='utf-8').strip()
    if not value:
        raise ValueError('Berkas rahasia kosong untuk '+name)
    return value
