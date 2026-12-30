"""Arsip per SPK. Sumber lama tetap dapat digunakan untuk cetak ulang dan revisi."""
import csv
import hashlib
import json
import os
import shutil
import threading
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from pypdf import PdfReader
from sqlalchemy import text
import riwayat
from dokumen import AUTOINPUT_NAME, baca_pdf, clean, cv_dokumen, COMPANIES
from .database import encode
from .spk import key

GROUPS=('01-spk','02-desain','03-lapangan','04-pekerjaan','05-rab','06-penawaran','07-gabungan')
GROUP=dict(cad=1,cadinfo=1,desain=1,dokumentasi=2,bon=2,job=3,manifest=3,excel=4,boq=4,draft=4,
           word=5,letter=5,merged=6)
REVIEW='Perlu-Diperiksa'


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def source_key(prefix,folder):
    return hashlib.sha256(encode([prefix,folder]).encode()).hexdigest()


def copy_verified(src,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    sha=digest(src)
    if not target.exists():
        with NamedTemporaryFile(dir=target.parent,delete=False) as f:tmp=Path(f.name)
        try:
            shutil.copyfile(src,tmp)
            if digest(tmp)!=sha:raise OSError('Salinan tidak cocok dengan sumber.')
            tmp.rename(target)
        finally:tmp.unlink(missing_ok=True)
    elif not target.is_file() or digest(target)!=sha:
        raise OSError('Versi arsip sudah ada dengan isi berbeda.')
    return sha


def inspect(files,identity):
    parts={kind:path for kind,path,_ in files}
    payload=draft=None
    meta={}
    reason=''
    try:
        for kind in ('draft','manifest','cadinfo'):
            if kind in parts:
                meta=json.loads(parts[kind].read_text(encoding='utf-8-sig'))
                if kind=='draft':draft=meta
        if 'boq' in parts:
            path=parts['boq']
            with path.open('rb') as f:
                attachments=PdfReader(f).attachments
                if AUTOINPUT_NAME in attachments:
                    payload=json.loads(attachments[AUTOINPUT_NAME][0])
                    meta=payload['meta']
            printed=baca_pdf(path)
            if not payload:reason='BOQ tanpa rincian terlampir'
            elif printed['amount']!=int(meta['amount_boq']):reason='Nilai BOQ dan lampiran berbeda'
            elif printed['cv'] and printed['cv']!=cv_dokumen(meta.get('cv')):reason='CV BOQ dan lampiran berbeda'
    except Exception as err:
        reason='Periksa dokumen. '+str(err)[:280]
    cv=clean(meta.get('cv'))
    cv=cv if cv in COMPANIES else cv_dokumen(cv)
    inf=dict(cv=cv,number=clean(meta.get('spk')),location=clean(meta.get('lokasi')),
             job=clean(meta.get('nama')),letter=clean(meta.get('nomor_surat')),
             issued=clean(identity.get('tgl') or meta.get('tanggal')))
    for name,field in [('cv','cv'),('number','spk'),('location','lokasi'),('job','nama'),('letter','nomor')]:
        value=clean(identity.get(field))
        if not value:continue
        if inf[name] and value.casefold()!=inf[name].casefold():
            reason=reason or 'Data input dan dokumen berbeda pada '+field
        elif not inf[name]:inf[name]=value
    return inf,reason,payload,draft


def match_project(con,info):
    if not info['number']:return None,'Nomor SPK belum tersedia'
    if info['cv'] not in COMPANIES:return None,'CV belum pasti'
    row=con.execute(text('''SELECT p.id,p.path,s.location,s.job,s.issued FROM projects p
        JOIN spk s ON s.id=p.spk_id WHERE s.cv=:cv AND s.number_key=:k FOR UPDATE'''),
        dict(cv=info['cv'],k=key(info['number']))).mappings().first()
    if not row:return None,'SPK belum ada di MySQL'
    for field,label in [('location','Lokasi'),('job','Pekerjaan')]:
        if clean(row[field]).casefold()!=info[field].casefold():return None,label+' berbeda dengan SPK'
    if info['issued'] and str(row['issued'])!=info['issued']:return None,'Tanggal berbeda dengan SPK'
    return row,''


def save_rab(con,bid,pid,payload,draft,valid,activate):
    if payload is None and draft is None:return
    items=(payload or {}).get('items') or []
    amount=(payload or {}).get('meta',{}).get('amount_boq')
    version=con.execute(text('''INSERT INTO rab_versions(batch_id,project_id,amount,data_raw,draft,valid)
        VALUES (:bid,:pid,:amount,:raw,:draft,:valid)'''),dict(bid=bid,pid=pid,amount=amount,
        raw=encode(payload or {}),draft=encode(draft) if draft else None,valid=bool(valid and items))).lastrowid
    if items:
        con.execute(text('''INSERT INTO rab_items(version_id,position_no,label,unit,volume,price,amount)
            VALUES (:v,:n,:uraian,:satuan,:volume,:harga,:jumlah)'''),
            [dict(i,v=version,n=n) for n,i in enumerate(items,1)])
        if activate and valid and pid:
            con.execute(text('UPDATE projects SET active_rab=:v WHERE id=:pid'),dict(v=version,pid=pid))


class Storage:
    def __init__(self,engine,root,roots):
        self.engine,self.root,self.roots=engine,root.resolve(),roots
        self.lock=threading.RLock()
        self.warnings=[]

    def safe(self,relative):
        path=self.root/relative
        if not path.resolve().is_relative_to(self.root) or path.resolve()!=path:
            raise ValueError('Jalur arsip tidak valid.')
        return path

    def folders(self):
        with self.lock,self.engine.connect() as con:
            for cv in COMPANIES:self.safe(cv).mkdir(parents=True,exist_ok=True)
            self.safe(REVIEW).mkdir(exist_ok=True)
            for info in con.execute(text('''SELECT p.path,s.cv,s.number,s.issued,s.job,s.location,s.supervisor,
                    s.external_id,s.listed FROM projects p JOIN spk s ON s.id=p.spk_id''')).mappings():
                path=info['path']
                for group in GROUPS:self.safe(path+'/'+group).mkdir(parents=True,exist_ok=True)
                target=self.safe(path+'/01-spk/Identitas.json')
                data=dict(cv=info['cv'],spk=info['number'],tgl=str(info['issued']),nama=info['job'],
                          lokasi=info['location'],pengawas=info['supervisor'],id_sigap=info['external_id'],
                          dalam_daftar=bool(info['listed']))
                body=json.dumps(data,indent=2,ensure_ascii=False).encode()
                if target.exists() and target.read_bytes()==body:continue
                with NamedTemporaryFile(dir=target.parent,delete=False) as f:
                    tmp=Path(f.name)
                    f.write(body)
                try:tmp.replace(target)
                finally:tmp.unlink(missing_ok=True)

    def add(self,record,identity=None,originals=(),register=None,activate=False,note=''):
        folder=Path(record['path'])
        files=[(f['kind'],folder/f['name'],f['name']) for f in record['files']]
        sk=source_key(record['prefix'],record['folder'])
        stamp=datetime.fromisoformat(record['date'])
        slug=stamp.strftime('v%Y%m%d-%H%M%S-')+sk[:10]
        with self.lock,self.engine.begin() as con:
            if con.execute(text('SELECT id FROM batches WHERE source_key=:sk'),dict(sk=sk)).first():return
            info,reason,raw,draft=inspect(files,identity or {})
            project=None
            if not reason:project,reason=match_project(con,info)
            pid=project['id'] if project else None
            base=project['path'] if project else REVIEW+'/'+slug
            def directory(kind):
                section=GROUPS[GROUP[kind]]
                return base+'/'+section+('/'+slug if project else '')
            anchor=directory(files[0][0]) if project else base
            bid=con.execute(text('''INSERT INTO batches
                (source_key,project_id,prefix,folder,feature,occurred,cv,spk_number,letter_number,location,job,reason,folder_rel,register_info)
                VALUES(:sk,:pid,:prefix,:folder,:feature,:stamp,:cv,:number,:letter,:location,:job,:reason,:anchor,:reg)'''),
                dict(info,sk=sk,pid=pid,prefix=record['prefix'],folder=record['folder'],feature=record['feature'],
                     stamp=stamp,reason=reason,anchor=anchor,reg=encode(register) if register else None)).lastrowid
            from . import access
            actor=access.current.get()
            if actor:
                prior=None
                if pid:
                    if activate:
                        prior=con.execute(text('''SELECT r.batch_id FROM projects p JOIN rab_versions r
                            ON r.id=p.active_rab WHERE p.id=:pid'''),dict(pid=pid)).scalar()
                    if not prior:
                        prior=con.execute(text('''SELECT id FROM batches WHERE project_id=:pid AND feature=:f
                            AND id<>:id ORDER BY occurred DESC,id DESC LIMIT 1'''),
                            dict(pid=pid,f=record['feature'],id=bid)).scalar()
                con.execute(text('INSERT INTO version_notes VALUES (:bid,:prior,:actor,:note)'),
                    dict(bid=bid,prior=prior,actor=actor['id'],note=clean(note)[:1000]))
                sid=con.execute(text('SELECT spk_id FROM projects WHERE id=:pid'),dict(pid=pid)).scalar() if pid else None
                access.audit(con,'Simpan '+record['feature'],'Versi '+str(bid)+' · '+(clean(note) or info['number']),info['cv'],sid)
            save_rab(con,bid,pid,raw,draft,not reason,activate)
            docs=[]
            def store(kind,path,name,target):
                dest=self.safe(directory(kind)+'/'+target)
                sha=copy_verified(path,dest)
                docs.append(dict(bid=bid,kind=kind,path=dest.relative_to(self.root).as_posix(),
                                 name=name,sha=sha,size=dest.stat().st_size))
            for kind,path,name in files:
                # Nama lengkap disimpan juga di MySQL agar jalur Windows tetap pendek.
                target=name if len(name)<=95 else name[:80]+'-'+digest(path)[:8]+path.suffix
                store(kind,path,name,target)
            for n,(kind,path,name) in enumerate(originals,1):
                store(kind,path,name,'sumber-'+str(n).zfill(3)+'-'+kind+path.suffix)
            con.execute(text('''INSERT INTO documents(batch_id,kind,path,source_name,sha256,size_bytes)
                VALUES(:bid,:kind,:path,:name,:sha,:size)'''),docs)
            return reason

    def inventory(self,records):
        known={Path(r['path'])/f['name'] for r in records for f in r['files']}
        extras=[]
        with self.engine.begin() as con:
            existing=set(con.execute(text('SELECT source_key FROM legacy_files')).scalars())
            merged=set(con.execute(text("SELECT sha256 FROM documents WHERE kind='merged'")).scalars())
            for prefix,root in self.roots.items():
                root=root.resolve()
                for current,dirs,names in os.walk(root):
                    folder=Path(current)
                    dirs[:]=[d for d in dirs if (not d.startswith(('.','~')) or d=='.arsip-revisi')
                             and not riwayat.linked(folder/d)]
                    for name in names:
                        path=folder/name
                        if path in known or name.startswith(('~','.')) or riwayat.linked(path):continue
                        if path.suffix.lower() not in ('.pdf','.docx','.xlsx','.xlsm'):continue
                        rel=path.relative_to(root)
                        sk=source_key(prefix,rel.as_posix())
                        if sk in existing:continue
                        sha=digest(path)
                        group='periksa'
                        if rel.parts[0]=='.arsip-revisi':group='arsip'
                        elif rel.parts[0]==riwayat.COLLECTION and sha in merged:group='salinan'
                        extras.append(dict(sk=sk,prefix=prefix,path=rel.as_posix(),sha=sha,size=path.stat().st_size,group=group))
            if extras:con.execute(text('''INSERT IGNORE INTO legacy_files(source_key,prefix,path,sha256,size_bytes,classification)
                            VALUES(:sk,:prefix,:path,:sha,:size,:group)'''),extras)

    def report(self):
        with self.lock,self.engine.connect() as con:
            with NamedTemporaryFile(dir=self.root,mode='w',newline='',encoding='utf-8-sig',delete=False) as f:
                tmp=Path(f.name)
                out=csv.writer(f,delimiter=';')
                def row(*values):
                    out.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in values])
                row('Status','CV','Nomor SPK','Lokasi','Folder arsip','Sumber lama')
                for cv,num,loc,path,listed in con.execute(text('''SELECT s.cv,s.number,s.location,p.path,s.listed
                        FROM projects p JOIN spk s ON p.spk_id=s.id ORDER BY p.id''')):
                    row('Belum DED' if listed else 'Diarsipkan',cv,num,loc,path,'')
                for reason,cv,num,loc,path,prefix,src in con.execute(text('''SELECT reason,cv,spk_number,location,
                        folder_rel,prefix,folder FROM batches ORDER BY occurred DESC''')):
                    row(reason or 'Terhubung',cv,num,loc,path,str(self.roots[prefix]/src))
                for label,prefix,src in con.execute(text('SELECT classification,prefix,path FROM legacy_files ORDER BY path')):
                    row(label,'','','','',str(self.roots[prefix]/src))
            try:tmp.replace(self.root/'Inventaris.csv')
            finally:tmp.unlink(missing_ok=True)

    def migrate(self):
        try:self.folders()
        except OSError as err:self.warnings.append('Periksa akses folder SPK. '+str(err))
        scan=riwayat.scan(self.roots)
        self.warnings.extend(scan['warnings'])
        with self.engine.connect() as con:
            known=set(con.execute(text('SELECT source_key FROM batches')).scalars())
        for record in scan['records']:
            if source_key(record['prefix'],record['folder']) not in known:
                try:self.add(record)
                except Exception as err:
                    self.warnings.append('Arsip tertunda untuk '+record['folder']+'. '+str(err)[:160])
        try:
            self.inventory(scan['records'])
            self.report()
        except OSError:self.warnings.append('Inventaris belum diperbarui. Tutup Inventaris.csv dan jalankan kembali.')

    def history(self):
        scan=riwayat.scan(self.roots)
        with self.engine.connect() as con:
            lookup={sk:dict(batch=bid,reason=reason,active=bool(active)) for sk,bid,reason,active in
                    con.execute(text('''SELECT b.source_key,b.id,b.reason,p.active_rab=r.id FROM batches b
                           LEFT JOIN projects p ON p.id=b.project_id LEFT JOIN rab_versions r ON r.batch_id=b.id'''))}
        for record in scan['records']:
            record.update(lookup.get(source_key(record['prefix'],record['folder']),{}))
        scan['warnings'].extend(self.warnings)
        return dict(scan,storage=True)

    def open(self,d):
        with self.engine.connect() as con:
            if 'batch' in d:
                rel=con.execute(text('''SELECT COALESCE(p.path,b.folder_rel) FROM batches b
                    LEFT JOIN projects p ON p.id=b.project_id WHERE b.id=:id'''),dict(id=int(d['batch']))).scalar()
            elif 'project' in d:
                rel=con.execute(text('SELECT path FROM projects WHERE spk_id=:id'),dict(id=int(d['project']))).scalar()
            else:rel='.'
        if not rel or not self.safe(rel).is_dir():raise ValueError('Folder arsip tidak ditemukan.')
        os.startfile(str(self.safe(rel)))
        return dict(ok=True)
