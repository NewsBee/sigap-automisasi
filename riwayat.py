"""Daftar hasil yang masih ada di kedua lokasi keluaran aplikasi."""
import json
import os
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader
from dokumen import AUTOINPUT_NAME, clean

COLLECTION='PDF Gabungan'

FOLDER = re.compile(r'(\d{8}_\d{6})_(.*)_([0-9a-f]{4,8})', re.I)
NAMES = {
    'desain.dwg':'cad','desain.dxf':'cad','identitas desain.json':'cadinfo',
    'rab.xlsx': 'excel', 'draf rab.json': 'draft', 'susunan berkas.json': 'manifest',
    'pekerjaan.pdf': 'job', '1.pdf': 'letter', '1.docx': 'word', 'boq.pdf': 'boq'
}
ORDER = ('merged', 'excel', 'job', 'letter', 'word', 'boq', 'draft', 'manifest','cad','cadinfo')


@lru_cache(maxsize=512)
def metadata(path, modified, size):
    # Only use the small identity fields. Never load a draft into the editor here.
    try:
        if path.suffix.lower()=='.pdf':
            with path.open('rb') as stream:
                attachments=PdfReader(stream).attachments
                if AUTOINPUT_NAME not in attachments:
                    return {}
                obj=json.loads(attachments[AUTOINPUT_NAME][0])['meta']
        else:
            obj=json.loads(path.read_text(encoding='utf-8-sig'))
        return {key:clean(obj.get(key))[:350] for key in ('nama','lokasi','spk','nomor_surat')}
    except Exception:
        # Missing or damaged metadata must not hide the other documents.
        return {}


@lru_cache(maxsize=1024)
def combined_pdf(path, modified, size):
    """Recognize a moved output by the writer and bookmarks used in gabung.py."""
    try:
        with path.open('rb') as stream:
            if b'/Producer (pypdf)' not in stream.read(1024):
                return False
            stream.seek(0)
            outline=PdfReader(stream).outline
            return [getattr(mark,'title',None) for mark in outline]==['Pekerjaan','Surat penawaran','BOQ']
    except Exception:
        return False


def linked(path):
    return path.is_symlink() or getattr(path,'is_junction',lambda:False)()


def describe(root, folder, prefix):
    match=FOLDER.fullmatch(folder.name)
    names={p.name.lower():p for p in folder.iterdir()
           if not p.name.startswith(('~','.')) and not linked(p) and p.is_file()}
    # Also recognize complete sets that have been renamed by the admin.
    package='susunan berkas.json' in names
    rab='draf rab.json' in names or 'rab.xlsx' in names and 'boq.pdf' in names
    merged={'pekerjaan.pdf','1.pdf','boq.pdf'} <= names.keys()
    known=bool(match or package or rab or merged)
    files=[]
    for name,path in names.items():
        kind=NAMES.get(name) if known else None
        if not kind and name.endswith('.pdf') and (match or merged):
            kind='merged'
        elif not known and name.endswith('.pdf') and name not in NAMES:
            stat=path.stat()
            if combined_pdf(path,stat.st_mtime_ns,stat.st_size):
                kind='merged'
        if kind:
            files.append(dict(name=path.name,kind=kind))
    if not files:
        return None
    files.sort(key=lambda f:ORDER.index(f['kind']))
    kinds={f['kind'] for f in files}
    if rab or 'excel' in kinds:
        feature='rab'
    elif package or 'cad' in kinds:
        feature='paket'
    elif merged or (match and match[2]=='Gabungan' and len(match[3])==8):
        feature='gabung'
    elif kinds=={'job'}:
        feature='paket'
    elif kinds=={'boq'}:
        feature='boq'
    elif kinds=={'merged'}:
        feature='gabung'
    else:
        feature='surat'
    info={}
    for key in ('draf rab.json','susunan berkas.json','identitas desain.json','boq.pdf') if known else ():
        if key in names:
            path=names[key]
            stat=path.stat()
            info=metadata(path,stat.st_mtime_ns,stat.st_size)
            if info:
                break
    date=None
    if match:
        try:
            date=datetime.strptime(match[1],'%Y%m%d_%H%M%S')
        except ValueError:
            pass
    modified=folder.stat().st_mtime
    if date is None:
        date=datetime.fromtimestamp(modified)
    combined=next((Path(f['name']).stem for f in files if f['kind']=='merged'),'')
    location=info.get('lokasi','')
    if combined and combined.casefold()!='gabungan' and (not location or feature=='gabung'):
        location=combined
    if not location and feature in ('surat','boq','gabung'):
        location=match[2] if match else folder.name
    return dict(prefix=prefix,folder=folder.relative_to(root).as_posix(),path=str(folder),
                feature=feature,date=date.isoformat(timespec='seconds'),modified=modified,files=files,
                location=location,name=info.get('nama',''),spk=info.get('spk',''),
                number=info.get('nomor_surat',''))


def scan(roots):
    records=[]
    warnings=[]
    for prefix,base in roots.items():
        root=base.resolve()
        def inaccessible(error):
            warnings.append('Sebagian folder di '+str(root)+' tidak dapat dibaca.')
        if not root.exists():
            continue
        for current,dirs,_ in os.walk(root,onerror=inaccessible):
            folder=Path(current)
            if prefix=='hasil' and folder==root and COLLECTION in dirs:
                dirs.remove(COLLECTION)
            dirs[:]=[d for d in dirs if not d.startswith(('.','~')) and not linked(folder/d)]
            try:
                record=describe(root,folder,prefix)
                if record:
                    records.append(record)
            except OSError as error:
                inaccessible(error)
    records.sort(key=lambda r:(r['date'],r['modified'],r['folder']),reverse=True)
    return dict(records=records,warnings=list(dict.fromkeys(warnings)))


def result_folder(roots, data):
    base=roots.get(data.get('prefix'))
    relative=data.get('folder')
    if not base or not isinstance(relative,str) or not relative:
        raise ValueError('Folder hasil tidak dikenal.')
    root=base.resolve()
    folder=root
    for part in Path(relative).parts:
        if not part or part.startswith(('.','~')) or any(c in part for c in '\\:'):
            raise ValueError('Folder hasil tidak valid.')
        folder=folder/part
        if linked(folder):
            raise ValueError('Folder hasil tidak valid.')
    folder=folder.resolve()
    if (not folder.is_relative_to(root) or not folder.is_dir()
            or not describe(root,folder,data['prefix'])):
        raise ValueError('Folder hasil tidak ditemukan. Muat ulang riwayat.')
    return folder


def open_folder(roots, data):
    os.startfile(str(result_folder(roots,data)))
    return dict(ok=True)
