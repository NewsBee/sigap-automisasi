"""Impor lokal, tanpa mengakses SIGAP. Semua perubahan diverifikasi ulang saat disimpan."""
import csv
import io
import json
import re
from datetime import datetime
from sqlalchemy import text
from dokumen import clean, perusahaan
from .database import encode

HEADERS={'id':'id','tanggal spk':'tgl','nomor spk':'spk','pekerjaan':'nama',
         'nama pekerjaan':'nama','lokasi':'lokasi','lokasi pekerjaan':'lokasi',
         'pengawas lapangan':'pengawas','tanggal verif':'verified','status':'status'}


def key(number):
    return re.sub(r'\s+','',clean(number)).upper()


def parse(d):
    if d.get('manual') is not None:
        if not isinstance(d['manual'],dict):raise ValueError('Isian SPK tidak valid.')
        lines=[(1,d['manual'])]
    else:
        raw=d.get('content','')
        if not isinstance(raw,str) or len(raw)>4_000_000:raise ValueError('Gunakan CSV maksimal 4 juta karakter.')
        raw=raw.lstrip('\ufeff').strip('\r\n ')
        if '\ufffd' in raw or '\x00' in raw:raise ValueError('Gunakan CSV berformat UTF-8 atau tempel tabel dari Excel.')
        if not raw:raise ValueError('Pilih daftar.csv atau tempel tabel beserta judul kolom.')
        header=raw.splitlines()[0]
        delim=max((';','\t',','),key=header.count)
        reader=csv.reader(io.StringIO(raw,newline=''),delimiter=delim,strict=True)
        cols=[HEADERS.get(clean(x).lower()) for x in next(reader)]
        fields=[k for k in cols if k]
        if not {'spk','tgl','nama','lokasi'}<=set(fields) or len(set(fields))!=len(fields):
            raise ValueError('Sertakan header Tanggal SPK, Nomor SPK, Pekerjaan dan Lokasi, masing-masing sekali.')
        lines=[]
        for row in reader:
            if not any(clean(x) for x in row):continue
            if len(row)!=len(cols):raise ValueError(f'Baris {reader.line_num} tidak sesuai jumlah kolom.')
            lines.append((reader.line_num,{k:v for k,v in zip(cols,row) if k}))
    if not 1<=len(lines)<=10000:raise ValueError('Daftar harus berisi 1–10.000 baris.')
    result={};ids={};duplicates=0
    for n,values in lines:
        row={k:clean(values.get(k)) for k in HEADERS.values()}
        row['spk']=re.sub(r'\s*/\s*','/',row['spk'])
        name=key(row['spk'])
        if not name or not row['nama'] or not row['lokasi']:
            raise ValueError(f'Baris {n} belum memiliki nomor SPK, pekerjaan atau lokasi.')
        for col,limit in dict(id=100,spk=160,nama=600,lokasi=600,pengawas=250,status=100,verified=60).items():
            if len(row[col])>limit:raise ValueError(f'Baris {n} terlalu panjang pada kolom {col}.')
        for fmt in ('%d-%m-%Y','%Y-%m-%d','%d/%m/%Y'):
            try:
                row['tgl']=datetime.strptime(row['tgl'],fmt).date().isoformat()
                break
            except ValueError:pass
        else:raise ValueError(f'Baris {n} memiliki tanggal SPK yang tidak valid.')
        if row['status'] and row['status'].casefold()!='belum ded':
            raise ValueError(f'Baris {n} berstatus {row["status"]}. Gunakan ekspor Belum DED.')
        row['status']='Belum DED'
        if row['id'] and ids.setdefault(row['id'],name)!=name:
            raise ValueError(f'Baris {n} memuat ID SIGAP yang dipakai nomor SPK lain.')
        if name in result:
            if result[name]!=row:raise ValueError(f'Baris {n} memuat dua versi berbeda untuk {name}.')
            duplicates+=1
        result[name]=row
    return result,duplicates


def rows(con,cv,listed=True):
    sql='''SELECT id AS internal_id,external_id AS id,number AS spk,issued AS tgl,job AS nama,
        location AS lokasi,supervisor AS pengawas,verified,status,listed,cv FROM spk WHERE cv=:cv'''
    if listed:sql+=' AND listed=1'
    result=[]
    for r in con.execute(text(sql+' ORDER BY issued DESC,spk.id'),dict(cv=cv)).mappings():
        row=dict(r,tgl=r['tgl'].isoformat(),id=r['id'] or '',listed=bool(r['listed']))
        if listed:row['id']=row['id'] or 'manual-'+str(row['internal_id'])
        result.append(row)
    return result


def listing(engine,cv):
    with engine.connect() as con:
        records=rows(con,cv)
        history=con.execute(text('''SELECT list_version,imported_at,source,mode,summary FROM spk_imports
                  WHERE cv=:cv ORDER BY list_version DESC LIMIT 5'''),dict(cv=cv))
        return dict(rows=records,history=[dict(version=v,date=str(t),source=s,mode=m,**json.loads(a)) for v,t,s,m,a in history])


def import_list(engine,d,save=False):
    cv=perusahaan(d.get('cv'))['code']
    complete=d.get('complete') is True
    if complete and d.get('manual') is not None:raise ValueError('Input manual hanya dapat menambah atau memperbarui.')
    incoming,duplicates=parse(d)
    with engine.begin() as con:
        version=con.execute(text('SELECT list_version FROM companies WHERE code=:cv FOR UPDATE'),dict(cv=cv)).scalar_one()
        if save and version!=d.get('version'):raise ValueError('Daftar sudah berubah. Periksa pratinjau lagi.')
        previous={key(r['spk']):r for r in rows(con,cv,False)}
        by_id={r['id']:k for k,r in previous.items() if r['id']}
        changes=[]
        for k,row in incoming.items():
            old=previous.get(k)
            if row['id'] and (by_id.get(row['id'],k)!=k or old and old['id'] and old['id']!=row['id']):
                raise ValueError('ID SIGAP bertentangan dengan nomor '+row['spk']+'. Periksa ekspor dan pilihan CV.')
            if old:
                for name in ('id','pengawas','verified'):
                    if not row[name]:row[name]=old[name]
            if not old or not old['listed'] or any(old[name]!=value for name,value in row.items()):
                changes.append(dict(action='baru' if not old else 'ubah',old=old,row=row))
        if complete:
            for k,old in previous.items():
                if old['listed'] and k not in incoming:
                    changes.append(dict(action='arsip',old=old,row=old))
        counts={action:sum(c['action']==action for c in changes) for action in ('baru','ubah','arsip')}
        counts.update(sama=len(incoming)-counts['baru']-counts['ubah'],duplikat=duplicates)
        if save and changes:
            from .access import audit
            audit(con,'Pembaruan SPK',f"{counts['baru']} baru · {counts['ubah']} berubah · {counts['arsip']} diarsipkan",cv)
            for change in changes:
                old,row=change['old'],change['row']
                if change['action']=='arsip':
                    con.execute(text('UPDATE spk SET listed=0 WHERE id=:internal_id'),old)
                    continue
                params=dict(row,cv=cv,ext=row['id'] or None,k=key(row['spk']))
                if old:
                    params['pid']=old['internal_id']
                    if any(old[f]!=row[f] for f in ('nama','lokasi','tgl')):
                        con.execute(text('''UPDATE batches b JOIN projects p ON p.id=b.project_id
                            SET b.reason='Data SPK berubah setelah berkas dibuat. Periksa kembali.'
                            WHERE p.spk_id=:pid AND b.reason='' '''),params)
                        con.execute(text('UPDATE projects SET active_rab=NULL WHERE spk_id=:pid'),params)
                    con.execute(text('''UPDATE spk SET external_id=:ext,number=:spk,issued=:tgl,job=:nama,
                        location=:lokasi,supervisor=:pengawas,verified=:verified,status=:status,listed=1 WHERE id=:pid'''),params)
                    pid=params['pid']
                else:
                    pid=con.execute(text('''INSERT INTO spk
                        (cv,external_id,number,number_key,issued,job,location,supervisor,verified,status,listed)
                        VALUES (:cv,:ext,:spk,:k,:tgl,:nama,:lokasi,:pengawas,:verified,:status,1)'''),params).lastrowid
                path=f"{cv}/{row['tgl'][:4]}/{row['tgl'][5:7]}/SPK-{pid:07d}"
                con.execute(text('INSERT IGNORE INTO projects(spk_id,path) VALUES (:pid,:path)'),dict(pid=pid,path=path))
            version+=1
            con.execute(text('UPDATE companies SET list_version=:v WHERE code=:cv'),dict(v=version,cv=cv))
            con.execute(text('''INSERT INTO spk_imports (cv,list_version,imported_at,source,mode,summary,changes)
                VALUES (:cv,:v,:dt,:source,:mode,:summary,:changes)'''),
                dict(cv=cv,v=version,dt=datetime.now(),source=clean(d.get('source'))[:255] or 'Input admin',
                     mode='lengkap' if complete else 'gabung',summary=encode(counts),changes=encode(changes)))
        return dict(cv=cv,version=version,counts=counts,changes=changes)


def seed(engine,path):
    with engine.connect() as con:
        if con.execute(text("SELECT list_version FROM companies WHERE code='BII'")).scalar_one():return
    if path.is_file():
        import_list(engine,dict(cv='BII',content=path.read_text(encoding='utf-8-sig'),source=path.name,version=0),True)
