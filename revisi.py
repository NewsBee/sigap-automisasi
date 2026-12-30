"""Buka salinan bagian PDF lama dan revisi RAB dengan nomor surat tetap."""
import hashlib
import json
import re
import secrets
from datetime import date
from pathlib import Path

from pypdf import PdfReader, PdfWriter

import riwayat
import sinkron
from dokumen import AUTOINPUT_NAME, BULAN, clean, cv_dokumen, periksa_nomor


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def letter_data(reader,start,end):
    text=clean(' '.join(page.extract_text() or '' for page in reader.pages[start:end]))
    doc=json.loads(reader.attachments[AUTOINPUT_NAME][0])
    meta=doc['meta']
    number=clean(meta['nomor_surat'])
    spk=clean(meta['spk'])
    cv=cv_dokumen(text)
    if not cv or not spk or not number or not re.search(r'\bNomor\s*:\s*'+re.escape(number)+r'\b',text,re.I):
        raise ValueError('Identitas surat tidak lengkap.')
    match=re.search(re.escape(spk)+r'\s*,\s*tanggal\s+(\d{1,2})\s+(\w+)\s+(\d{4})',text,re.I)
    if not match:
        raise ValueError('Tanggal SPK tidak terbaca.')
    day,month,year=match.groups()
    tgl=date(int(year),BULAN.index(month.title()),int(day)).isoformat()
    old=dict(nomor=number,spk=spk,tgl=tgl,undangan=date.fromisoformat(meta['tanggal']).isoformat(),
             cv=cv,nama=clean(meta['nama']),lokasi=clean(meta['lokasi']),amount=int(meta['amount_boq']),
             tab=clean(doc.get('source',{}).get('sheet')))
    periksa_nomor(old)
    return old


def open_pdf(roots,tmp,d):
    folder=riwayat.result_folder(roots,d)
    record=riwayat.describe(roots[d['prefix']].resolve(),folder,d['prefix'])
    if not any(f['kind']=='merged' and f['name']==d.get('pdf') for f in record['files']):
        raise ValueError('Pilih PDF gabungan dari riwayat.')
    path=folder/d['pdf']
    reader=PdfReader(path)
    cuts=section_offsets(reader)
    files={}
    for key,start,end in zip(('job','letter','file'),cuts,cuts[1:]):
        writer=PdfWriter()
        for page in reader.pages[start:end]:
            writer.add_page(page)
        # Jangan menempelkan autoinput lama ke foto atau surat yang akan dipakai ulang.
        if key=='file' and AUTOINPUT_NAME in reader.attachments:
            writer.add_attachment(AUTOINPUT_NAME,reader.attachments[AUTOINPUT_NAME][0])
        files[key]=secrets.token_hex(16)+'.pdf'
        writer.write(tmp/files[key])
    try:
        old=letter_data(reader,cuts[1],cuts[2])
    except (KeyError,ValueError,TypeError,IndexError,AttributeError):
        old=None
    return dict(files=files,old=old,location=record['location'],fingerprint=digest(path),size=path.stat().st_size)


def section_offsets(reader):
    bookmarks=reader.outline
    if [getattr(mark,'title',None) for mark in bookmarks]!=['Pekerjaan','Surat penawaran','BOQ']:
        raise ValueError('Batas bagian PDF tidak dikenali. Gunakan Gabung PDF dengan tiga berkas terpisah.')
    cuts=[reader.get_destination_page_number(mark) for mark in bookmarks]+[len(reader.pages)]
    if cuts[0]!=0 or not all(isinstance(a,int) and isinstance(b,int) and a<b for a,b in zip(cuts,cuts[1:])):
        raise ValueError('Urutan halaman gabungan tidak valid.')
    return cuts


def extract_job(path,tmp):
    reader=PdfReader(path)
    cuts=section_offsets(reader)
    writer=PdfWriter()
    for page in reader.pages[:cuts[1]]:writer.add_page(page)
    name=secrets.token_hex(16)+'.pdf'
    writer.write(tmp/name)
    return name


def update_register(d,old,root,render):
    previous=sinkron.metadata({**old,'pemohon':d.get('pemohon','')})
    previous['fid_baru']=sinkron.metadata(d)['fid']
    def call(op,meta,nomor=None):
        operation={'plan':'revisionPlan','commit':'revisionCommit'}[op]
        try:
            response=sinkron.request(operation,previous,old['nomor'])
        except ValueError as error:
            if 'Operasi tidak dikenal' in str(error):
                raise ValueError('Perbarui deployment Apps Script dengan NomorSurat.gs terbaru atau pilih revisi lokal. Register belum diubah.') from error
            if 'SPK sudah dicatat' in str(error):
                raise ValueError(str(error)+' Cocokkan nama pengaju lama dan gunakan versi terakhir dari riwayat.') from error
            raise
        if not response.get('existing') or response.get('nomor')!=old['nomor']:
            raise ValueError('Nomor revisi tidak sesuai dengan surat lama.')
        return response
    return sinkron.buat(d,root,render,call)


def archive_copy(folder,original):
    # Hanya arsipkan salinan tunggal yang isinya identik dengan gabungan lama.
    matches=[p for p in folder.glob('*.pdf') if not riwayat.linked(p) and p.is_file()
             and p.stat().st_size==original['size'] and digest(p)==original['fingerprint']]
    if len(matches)!=1:
        return 'Periksa folder PDF Gabungan. Jumlah salinan lama yang identik adalah '+str(len(matches))+'. Tidak ada yang dipindahkan.'
    archive=folder.parent/'.arsip-revisi'
    archive.mkdir(exist_ok=True)
    if riwayat.linked(archive) or archive.resolve().parent!=folder.parent.resolve():
        raise ValueError('Folder arsip tidak valid.')
    dest=archive/(secrets.token_hex(8)+'_'+matches[0].name)
    matches[0].rename(dest)
    return 'Salinan lama diarsipkan di '+str(dest)+'.'
