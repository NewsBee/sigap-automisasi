"""Pemeriksaan RAB sebelum terbit dan persetujuan satu versi gabungan."""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import re

from pypdf import PdfReader
from sqlalchemy import text

from . import access,projects
from .database import encode
from .spk import key
from dokumen import AUTOINPUT_NAME,angka,baca_pdf,clean,cv_dokumen,idr
from koreksi import diameter,material,norm
from revisi import section_offsets


def category(value):
    for name,pattern in [('flushing',r'flush|flus[h]?ing|pengurasan pipa'),('perbaikan pipa bocor',r'bocor|kebocoran'),
                         ('rehabilitasi',r'rehabilitasi'),('test hole',r'te[s]?t? hole')]:
        if re.search(pattern,norm(value)):return name
    return ''


def compare_address(reference,body,source):
    issues=[]
    for label,pattern in [('SA',r'\bSA\s*[.:\-]?\s*(\d{5,})\b'),
                          ('nomor rumah',r'\bNO(?:MOR)?\s*[.:\-]?\s*([A-Z]?\d+[A-Z]?)\b')]:
        expected=set(re.findall(pattern,clean(reference).upper()))
        actual=set(re.findall(pattern,clean(body).upper()))
        if expected and actual and not expected.intersection(actual):
            issues.append(f'{source} · {label} {", ".join(sorted(actual))}, SPK {", ".join(sorted(expected))}.')
    return issues


def item_checks(title,items):
    warns=[];errors=[]
    td,tm,kind=diameter(title),material(title),category(title)
    for i in items:
        label=clean(i['uraian'])
        line='Baris '+str(i.get('row',''))+' · '+label
        try:
            volume,price,amount=[Decimal(str(i[k])) for k in ('volume','harga','jumlah')]
            if not all(n.is_finite() and n>=0 for n in (volume,price,amount)):raise ValueError()
            if abs(volume*price-amount)>Decimal('0.02'):
                errors.append(line+' · jumlah tidak sesuai volume × harga satuan.')
        except (ValueError,ArithmeticError,KeyError):
            errors.append(line+' · harga, volume atau jumlah tidak valid.')
        if not re.search(r'\b(pipa|flushing|kebocoran)\b',label,re.I):continue
        d,m=diameter(label),material(label)
        if td and d and td!=d:warns.append(line+' · diameter SPK Ø'+td+' mm, rincian Ø'+d+' mm.')
        if tm and m and tm!=m:warns.append(line+' · material SPK '+tm+', rincian '+m+'.')
        if kind and category(label) and category(label)!=kind:
            warns.append(line+' · jenis pekerjaan berbeda dari SPK '+kind+'.')
        elif kind=='flushing' and re.search(r'pemotongan|penggantian|perbaikan',label,re.I):
            warns.append(line+' · pastikan item ini termasuk pekerjaan flushing.')
    return warns,errors


def compare_items(old,new):
    def index(items):
        result={};seen=defaultdict(int)
        for i in items:
            k=tuple(norm(i.get(f,'')) for f in ('bagian','judul','uraian','satuan'))
            seen[k]+=1
            result[k+(seen[k],)]=i
        return result
    left,right=index(old),index(new)
    changes=[]
    for k in dict.fromkeys([*left,*right]):
        a,b=left.get(k),right.get(k)
        def fmt(i):
            return '—' if not i else f'{i["volume"]} {i["satuan"]} × Rp{idr(Decimal(i["harga"]))} = Rp{idr(Decimal(i["jumlah"]))}'
        if not a or not b or any(Decimal(a[v])!=Decimal(b[v]) for v in ('volume','harga','jumlah')):
            changes.append(clean((a or b)['uraian'])+' · '+fmt(a)+' → '+fmt(b))
    return changes


def payload(store,batch):
    if not batch:return None
    with store.engine.connect() as con:
        raw=con.execute(text('SELECT data_raw FROM rab_versions WHERE batch_id=:b'),dict(b=batch['id'])).scalar()
    return json.loads(raw) if raw else None


def billing(raw):
    items=raw['items']
    base=sum(Decimal(i['jumlah']) for i in items)
    total=Decimal(str(raw['meta']['total_asli']))
    return base,total-base,total


def preflight(store,state,data,title,source_name='',revision=False):
    items=[i for i in data.get('raw_rows',[]) if i]
    warnings,errors=item_checks(title,items)
    if source_name and category(source_name) and category(title) and category(source_name)!=category(title):
        warnings.append('Judul sumber “'+source_name+'” berbeda dari SPK “'+title+'”.')
    if state and state['followup']:warnings.append('Versi sebelumnya sudah dicatat di SIGAP. Periksa tindak lanjut secara manual.')
    old=payload(store,state['active']) if state else None
    changes=[]
    if old and old.get('items') and items:
        changes=compare_items(old['items'],items)
        before=billing(old)
        after=billing(dict(items=items,meta=dict(total_asli=data['total_raw'])))
        for label,a,b in zip(('Subtotal','Pajak','Total'),before,after):
            if abs(a-b)>Decimal('0.00000001'):changes.append(f'{label} · Rp{idr(a)} → Rp{idr(b)}')
        if changes and state['letter']:
            warnings.append('Terbitkan kembali BOQ, surat dan gabungan. Periksa nomor lama dan catatan nominal register bersama.')
    return dict(warnings=warnings,errors=errors,changes=changes,revision=bool(revision or changes))


def confirm(report,d):
    if report['errors']:raise ValueError(' '.join(report['errors'][:4])+' Simpan draf untuk memperbaiki rincian.')
    if not report['warnings'] and not report['revision']:return
    signature=hashlib.sha256(encode(report).encode()).hexdigest()
    if d.get('confirmation')!=signature or len(clean(d.get('reason')))<5:
        return dict(needsReview=True,signature=signature,**report)


def review(store,state):
    warnings=[];errors=[];checks=[];changes=[]
    if not state['complete']:raise ValueError('Lengkapi atau buat ulang gabungan dari dokumen terbaru.')
    row=state['row'];active=state['active']
    paths={k:projects.verified(store,projects.file_of(b,k)) for k,b in (
        ('job',state['job']),('letter',active),('boq',active),('merged',state['merged']))}
    checks.append('Sidik isi empat PDF sesuai arsip.')
    readers={k:PdfReader(path) for k,path in paths.items()}
    def pages(reader):
        return [clean(p.extract_text() or '') for p in reader.pages]
    texts={k:pages(r) for k,r in readers.items()}
    cuts=section_offsets(readers['merged'])
    for i,k in enumerate(('job','letter','boq')):
        if texts[k]!=texts['merged'][cuts[i]:cuts[i+1]]:errors.append('Halaman '+k+' berbeda dari dokumen sumber.')
    if not errors:checks.append('Urutan, jumlah halaman dan teks gabungan sesuai dokumen sumber.')
    raw=payload(store,active)
    if not raw or not raw.get('items'):raise ValueError('Rincian BOQ tidak tersedia. Buat ulang dari Excel.')
    meta=raw['meta']
    for k in ('boq','merged'):
        blobs=readers[k].attachments.get(AUTOINPUT_NAME,[])
        if len(blobs)!=1 or json.loads(blobs[0])!=raw:errors.append('Lampiran autoinput '+k+' berbeda dari RAB aktif.')
    printed=baca_pdf(paths['boq'])
    base,tax,total=billing(raw)
    if int(total)!=printed['amount'] or printed['amount']!=active['amount'] or tax<0:
        errors.append('Nominal RAB, pajak dan BOQ tidak cocok.')
    boq=' '.join(texts['boq'])
    ppn=re.search(r'\bPPN\s*([\d.,]+)\s*%\s*([\d.,]+)',boq,re.I)
    if ppn:
        if abs(base*angka(ppn[1])/100-tax)>Decimal('0.02') or abs(angka(ppn[2])-tax)>Decimal('0.02'):
            errors.append('Subtotal dan PPN tidak cocok dengan total BOQ.')
    else:warnings.append('PPN tidak terbaca jelas. Periksa pajak pada BOQ.')
    if key(meta['spk'])!=key(row['spk']) or cv_dokumen(meta['cv'])!=row['cv']:
        errors.append('CV atau nomor SPK pada lampiran berbeda dari pekerjaan.')
    if norm(meta.get('nama'))!=norm(row['nama']):warnings.append('Judul BOQ berbeda dari judul SPK.')
    if norm(meta.get('lokasi'))!=norm(row['lokasi']):warnings.append('Lokasi BOQ berbeda dari lokasi SPK.')
    letter=' '.join(texts['letter'])
    if cv_dokumen(letter) and cv_dokumen(letter)!=row['cv']:errors.append('CV pada surat berbeda dari SPK.')
    if key(row['spk']) not in key(letter):warnings.append('Nomor SPK tidak ditemukan pada teks surat. Periksa surat.')
    if not active['number'] or key(active['number']) not in key(letter):warnings.append('Periksa nomor surat pada PDF.')
    value=re.search(r'(?i)sebesar\s+Rp\.?\s*([\d.,]+)',letter)
    if value and angka(value[1].rstrip('., '))!=printed['amount']:errors.append('Nominal surat berbeda dari BOQ.')
    if not value:warnings.append('Nominal surat tidak terbaca. Cocokkan secara manual dengan BOQ.')
    issues,bad=item_checks(row['nama'],raw['items'])
    warnings+=issues;errors+=bad
    for label,k in [('Dokumentasi','job'),('Surat','letter'),('BOQ','boq')]:
        body=' '.join(texts[k])
        warnings.extend(compare_address(row['lokasi'],body,label))
        if k=='job':
            if norm(row['lokasi']) not in norm(body):warnings.append('Alamat lengkap SPK tidak ditemukan pada teks dokumentasi. Periksa foto dan bon secara visual.')
            kind=category(row['nama'])
            if kind and category(body) and kind!=category(body):warnings.append('Jenis pekerjaan pada dokumentasi berbeda dari SPK.')
    if state['followup']:warnings.append('Versi lain pernah dicatat di SIGAP. Periksa tindak lanjut sebelum mencatat ulang.')
    if not errors:checks.append('Nominal BOQ, rincian item dan lampiran autoinput sesuai RAB aktif.')
    prev=next((b for b in state['batches'] if b['id']<active['id'] and not b['reason'] and b['amount'] and b['id']!=active['id'] and b['feature']!='gabung'),None)
    old=payload(store,prev)
    if old and old.get('items'):
        changes=compare_items(old['items'],raw['items'])
        if prev['amount']!=active['amount']:changes.append(f'Nominal · Rp{idr(prev["amount"])} → Rp{idr(active["amount"])}')
    return dict(errors=errors,warnings=list(dict.fromkeys(warnings)),checks=checks,changes=changes,
                totals=f'Subtotal Rp{idr(base)} · Pajak Rp{idr(tax)} · Penawaran Rp{idr(printed["amount"])}')


def approve(store,state,d):
    batch=state['merged'];value=d.get('approved')
    if not state['complete'] or state['recorded'] or type(value) is not bool or state['approved']==value or d.get('batch')!=batch['id']:
        raise ValueError('Status versi telah berubah. Muat ulang pekerjaan.')
    note=clean(d.get('reason'))[:1000]
    report=review(store,state) if value else {}
    if report.get('errors'):raise ValueError('Perbaiki kesalahan nominal atau dokumen sebelum menyetujui.')
    if value and d.get('checked') is not True:raise ValueError('Konfirmasi hasil pemeriksaan terlebih dahulu.')
    if (not value or report.get('warnings')) and len(note)<5:raise ValueError('Tuliskan alasan konfirmasi atau pembatalan.')
    with store.engine.begin() as con:
        con.execute(text('SELECT id FROM projects WHERE id=:pid FOR UPDATE'),dict(pid=state['row']['pid']))
        current=projects.load(store,state['row']['id'])
        projects.check(current,d)
        con.execute(text('''INSERT INTO approvals(batch_id,user_id,approved,fingerprint,note,report,created_at)
             VALUES (:bid,:uid,:value,:fp,:note,:report,:dt)'''),dict(bid=batch['id'],uid=access.current.get()['id'],
             value=value,fp=state['fingerprint'],note=note,report=encode(report),dt=datetime.now()))
        access.audit(con,'Gabungan disetujui' if value else 'Persetujuan dibatalkan',
                     'Versi '+str(batch['id'])+' · '+note,state['row']['cv'],state['row']['id'])
    return dict(ok=True)
