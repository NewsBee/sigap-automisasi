"""Satu harga aktif per item pekerjaan, dengan perubahan lokal terpisah."""
import json
import re
import secrets
import threading
from collections import defaultdict
from decimal import Decimal
from tempfile import NamedTemporaryFile
from pathlib import Path

import koreksi
from dokumen import BASE, clean, raw_num
from persiapan import number

from bii.settings import PRIVATE
FILE = PRIVATE / 'master_harga_lokal.json'
LOCK = threading.Lock()
DATABASE = None
PERSIAPAN = 'PEKERJAAN PERSIAPAN'
PURPOSES = {'Pengadaan Pipa Dan Accessories': 'Pengadaan',
            'Pekerjaan Pemasangan Accesories Pipa': 'Pemasangan'}


def load_changes():
    if not FILE.exists():
        return dict(version='awal', prices={}, extra=[])
    return json.loads(FILE.read_text(encoding='utf8'))


def display_name(row):
    label = clean(' '.join(row[k] for k in ('name', 'spec', 'material')))
    purpose = PURPOSES.get(row['group'])
    if purpose and not label.casefold().startswith(purpose.casefold()+' '):
        return purpose+' '+label
    return label


def item_key(row):
    # Keep procurement separate from installation. Spacing, case, and the
    # optional inch mark after a fraction vary between worksheets.
    label = display_name(row)
    label = ''.join(label.casefold().split()).replace('˚','°').replace('×','x')
    label = re.sub(r'(?<=\d)/(\d+)"', r'/\1', label)
    return koreksi.norm(row['group']), label


def preferred(rows, prices):
    # Existing manual entries and price overrides take precedence, including Rp0.
    for row in reversed(rows):
        if row['id'].startswith('lokal-') or row['id'] in prices:
            return row
    variants = defaultdict(list)
    for row in rows:
        variants[(koreksi.norm(row['unit']),raw_num(Decimal(row['price'])))].append(row)
    # A tie keeps the first occurrence in workbook order.
    best = max(variants.values(),key=lambda group:sum(len(r['sources']) for r in group))
    return dict(best[0],sources=[s for r in best for s in r['sources']])


def reference(changes=None):
    if changes is None and DATABASE is not None:return DATABASE.read()
    if changes is not None and 'entries' in changes:return changes
    base = koreksi.catalog()
    changes = load_changes() if changes is None else changes
    groups = defaultdict(list)
    units = changes.get('units', {})
    for row in base['entries'] + changes['extra']:
        groups[item_key(row)].append(row)
    entries = []
    for rows in groups.values():
        row = preferred(rows, changes['prices'])
        original = raw_num(Decimal(row['price']))
        price = changes['prices'].get(row['id'], original)
        unit = units.get(row['id'],row['unit'])
        entries.append(dict(row, display=display_name(row), price=price, original=original,
                            unit=unit, original_unit=row['unit'], edited=price!=original or unit!=row['unit'],
                            preparation=any(r['group']==PERSIAPAN and r['id'].startswith('harga-') for r in rows),
                            check_unit=row['id'] not in units and len({koreksi.norm(r['unit']) for r in rows})>1))
    name = 'Master Harga · '+base['source']
    return dict(entries=entries, source=name, sheets=base['sheets'], version=changes['version'])


def catalog(changes=None):
    book = reference(changes)
    return dict(version=book['version'], source=book['source'],
                entries=[dict(e, source_count=len(e['sources']), sources=e['sources'][:3])
                         for e in book['entries']])


def save(d):
    price = raw_num(number(d.get('price', ''), 'Harga satuan'))
    with LOCK:
        changes = DATABASE.read() if DATABASE is not None else load_changes()
        if d.get('version') != changes['version']:
            raise ValueError('Master Harga sudah berubah. Muat ulang daftar sebelum menyimpan.')
        book = reference(changes)
        if d.get('id'):
            row = next((e for e in book['entries'] if e['id']==d['id']), None)
            if not row:
                raise ValueError('Item tidak ditemukan.')
            if 'unit' in d:
                unit = clean(d['unit'])
                if not unit or len(unit)>20:
                    raise ValueError('Isi satuan dengan maksimal 20 karakter.')
                if DATABASE is not None:row.update(unit=unit,check_unit=False)
                else:changes.setdefault('units',{})[row['id']] = unit
            if DATABASE is not None:
                row.update(price=price,edited=price!=row['original'] or row['unit']!=row['original_unit'])
            else:changes['prices'][row['id']] = price
        else:
            new = {k:clean(d.get(k)) for k in ('name','group','spec','material','unit')}
            new['group'] = next((e['group'] for e in book['entries']
                                 if koreksi.norm(e['group'])==koreksi.norm(new['group'])),new['group'])
            if not all(new[k] for k in ('name','group','unit')) or len(new['unit'])>20 or sum(map(len,new.values()))>340:
                raise ValueError('Lengkapi kelompok, nama dan satuan. Periksa panjang isian.')
            if any(item_key(e)==item_key(new) for e in book['entries']):
                raise ValueError('Item ini sudah ada dalam kelompok tersebut. Gunakan Ubah harga pada item yang ada.')
            row=dict(new,id='lokal-'+secrets.token_hex(12),price=price,
                     sources=[dict(sheet='Master Harga',cell='lokal')])
            if DATABASE is not None:
                row.update(display=display_name(row),original=price,original_unit=row['unit'],
                           edited=False,preparation=False,check_unit=False)
                changes['entries'].append(row)
            else:changes['extra'].append(row)
        changes['version'] = secrets.token_hex(12)
        if DATABASE is not None:
            DATABASE.save(d['version'],changes,row['id'])
            return dict(catalog(changes),saved_id=row['id'])
        with NamedTemporaryFile('w',dir=FILE.parent,encoding='utf8',delete=False) as out:
            tmp = Path(out.name)
            json.dump(changes,out,ensure_ascii=False,indent=2)
        try:
            tmp.replace(FILE)
        finally:
            tmp.unlink(missing_ok=True)
        return dict(catalog(changes), saved_id=d.get('id') or changes['extra'][-1]['id'])


def new_rab():
    book = reference()
    items = [dict(label=e['name'], unit=e['unit'], volume='1', price=e['price'],
                  source='Master Harga / Persiapan') for e in book['entries'] if e['preparation']]
    return dict(schema_version=1, nama='', lokasi='', cv='BII', spk='', ppn='11',
                template='RAB Baru', sections={'A':PERSIAPAN},
                groups=[dict(key='A',section='A',title=PERSIAPAN,items=items)])
