import csv,json,sys,secrets,threading,webbrowser,traceback,os,re,shutil
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import sinkron
import koreksi
import persiapan
import master_harga
import riwayat
import revisi
from bii import projects,access,validation
from sqlalchemy import text
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from html import escape
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
from dokumen import BASE,baca_excel,baca_pdf,baca_baris,demo,isi_surat,ekspor,clean,periksa_nomor,build_autoinput,attach_file,AUTOINPUT_NAME,perusahaan
from cetak import cetak
from dokumen import cv_dokumen
from gabung import gabung
from pypdf import PdfReader

TOKEN=secrets.token_hex(20)
ROOT=BASE/'Hasil'
JOIN_ROOT=(BASE/sinkron.OPTIONS.get('join_root','Gabungan')).resolve()
SPK_BII=BASE/'spk_bii.csv'
WORK=TemporaryDirectory(prefix='BII-')
TMP=Path(WORK.name)
REVIEWS={}
REVISIONS={}
REVIEW_LOCK=threading.Lock()
DB=None
AUTH=None
STORE=None
STORAGE=BASE/'storage'
IMPORTS={}

def start_database(engine=None):
    global DB,STORE,AUTH
    from bii.mysql_local import connect
    from bii.database import migrate,Prices
    from bii.spk import seed
    from bii.storage import Storage
    engine=engine or connect()
    migrate(engine)
    seed(engine,SPK_BII)
    master_harga.DATABASE=Prices(engine,lambda:master_harga.reference(master_harga.load_changes()))
    DB=engine
    AUTH=access.Sessions(engine)
    STORE=Storage(engine,STORAGE,output_roots())
    STORE.migrate()
    for warning in STORE.warnings:print(warning,flush=True)

def manage_spk(route,d):
    from bii.spk import listing,import_list
    cv=perusahaan(d.get('cv'))['code']
    if route=='/spk/list':
        if DB is None:return dict(rows=spk_bii() if cv=='BII' else [],history=[],database=False)
        return dict(listing(DB,cv),database=True)
    if DB is None:raise ValueError('Jalankan aplikasi dengan koneksi MySQL.')
    if route=='/spk/preview':
        preview=import_list(DB,d)
        token=secrets.token_hex(24)
        with REVIEW_LOCK:
            while len(IMPORTS)>=8:IMPORTS.pop(next(iter(IMPORTS)))
            IMPORTS[token]=dict(d,version=preview['version'],session=access.namespace.get())
        return dict(preview,token=token)
    with REVIEW_LOCK:pending=IMPORTS.pop(d.get('token'),None)
    if not pending or pending.get('cv')!=cv or pending['session']!=access.namespace.get():raise ValueError('Pratinjau sudah kedaluwarsa. Periksa ulang daftar.')
    with STORE.lock:result=import_list(DB,pending,True)
    try:
        STORE.folders()
        STORE.report()
    except Exception:
        traceback.print_exc()
        result['warning']='MySQL sudah diperbarui. Tutup Inventaris.csv dan jalankan kembali aplikasi untuk memperbarui folder.'
    return result

def archive(result,d):
    if STORE is None or d.get('mode')=='contoh':return result
    try:
        prefix=result['download_prefix']
        record=riwayat.describe(output_roots()[prefix].resolve(),Path(result['folder_path']),prefix)
        originals=[]
        if record['feature']=='paket' and d.get('entries'):
            originals=[(e['category'],e['path'],e.get('name','')) for e in package_entries(d)]
        elif d.get('mode') in ('excel','pdf'):
            if d.get('job'):originals.append(('job',source(d['job']),'Pekerjaan.pdf'))
            if d.get('mode')=='excel':
                file=source(d['file'])
                originals.append(('excel',file,'RAB'+file.suffix))
        identity=d['draft'] if record['feature']=='rab' and d.get('draft') else d
        reason=STORE.add(record,identity,originals,result.get('register'),note=d.get('reason',''),
                         activate=record['feature']=='rab' or d.get('mode')=='excel' and d.get('action')=='create')
        if reason:result.setdefault('notice',[]).append('Arsip di Perlu-Diperiksa. '+reason)
        try:STORE.report()
        except OSError:result.setdefault('notice',[]).append('Tutup Inventaris.csv untuk memperbarui laporan.')
    except Exception:
        traceback.print_exc()
        result.setdefault('notice',[]).append('Hasil sudah tersimpan. Arsip MySQL tertunda. Pertahankan sumber asli dan jalankan kembali aplikasi. Jangan ulangi penomoran surat.')
    return result

def output_roots():
    return {'hasil':ROOT,'siap-print':JOIN_ROOT}

def spk_bii():
    if DB is not None:
        from bii.spk import listing
        return listing(DB,'BII')['rows']
    rows=[]
    with SPK_BII.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,delimiter=';')
        required={'ID','Tanggal SPK','Nomor SPK','Pekerjaan','Lokasi','Pengawas Lapangan','Status'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError('Periksa judul kolom dan pemisah titik koma di spk_bii.csv.')
        for row in reader:
            if clean(row['Status']).casefold()!='belum ded':
                continue
            number=re.sub(r'\s*/\s*','/',clean(row['Nomor SPK']))
            if not number or not clean(row['ID']):
                raise ValueError(f'Baris {reader.line_num} tidak memiliki ID atau nomor SPK.')
            date=datetime.strptime(clean(row['Tanggal SPK']),'%d-%m-%Y').date()
            rows.append(dict(id=clean(row['ID']),spk=number,tgl=date.isoformat(),
                             nama=clean(row['Pekerjaan']),lokasi=clean(row['Lokasi']),
                             pengawas=clean(row['Pengawas Lapangan'])))
    return sorted(rows,key=lambda r:r['tgl'],reverse=True)

def collection_folder():
    folder=ROOT/riwayat.COLLECTION
    folder.mkdir(parents=True,exist_ok=True)
    if riwayat.linked(folder) or folder.resolve().parent!=ROOT.resolve():
        raise ValueError('Periksa folder PDF Gabungan.')
    return folder

def copy_combined(result):
    # Only publish a complete, independent copy after the normal output is final.
    try:
        folder=collection_folder()
        source_pdf=Path(result['folder_path'])/result['combined']
        with TemporaryDirectory(dir=ROOT,prefix='.salinan-') as stage:
            temp=Path(stage)/'gabungan.pdf'
            shutil.copyfile(source_pdf,temp)
            i=1
            while True:
                suffix=(' - Revisi' if result.get('revision') else '')+('' if i==1 else f' ({i})')
                dest=folder/(source_pdf.stem+suffix+'.pdf')
                try:
                    if os.name=='nt':
                        temp.rename(dest)  # Windows refuses to replace existing files.
                    else:
                        os.link(temp,dest)
                    break
                except FileExistsError:
                    i+=1
        result['collection_file']=str(dest)
    except (OSError,ValueError) as err:
        result['notice'].append('PDF asli tersimpan. Salinan ke PDF Gabungan gagal. Salin dari folder hasil. '+str(err))
    return result

def session_tmp():
    base=TMP/access.namespace.get()
    base.mkdir(exist_ok=True)
    return base

def source(id):
    if not isinstance(id,str) or not re.fullmatch(r'[a-f0-9]{32}\.(pdf|xlsx|xlsm|jpg|jpeg|png)',id):raise ValueError('Pilih berkas sumber.')
    return session_tmp()/id
def read(d):
    if d['mode']=='contoh':return baca_baris(demo(d.get('tab')!='raw'))
    p=source(d['file'])
    if p.suffix=='.pdf':return baca_pdf(p)
    data=baca_excel(p,d.get('tab'))
    if isinstance(data,dict):data['lokasi']=''
    return data

def review_identity(d):
    return (d.get('file'),d.get('tab'),clean(d.get('spk_nama')),clean(d.get('spk')))

def review(d):
    if d.get('mode')!='excel':raise ValueError('Koreksi rincian tersedia untuk RAB Excel.')
    path=source(d['file'])
    if path.suffix not in ('.xlsx','.xlsm') or not d.get('tab'):raise ValueError('Pilih RAB Excel dan tab pekerjaan.')
    result=koreksi.inspect(path,d['tab'],d.get('spk_nama'),d.get('correction_choices'),
                           d.get('correction_rename') is True,current_name=d.get('nama'),reference=master_harga.reference())
    for key in ('original','proposal'):
        if result[key] is not None:result[key]['lokasi']=clean(d.get('lokasi'))
    token=secrets.token_hex(24)
    with REVIEW_LOCK:
        while len(REVIEWS)>=128:REVIEWS.pop(next(iter(REVIEWS)))
        REVIEWS[token]=dict(identity=review_identity(d),session=access.namespace.get(),**deepcopy(result))
    return dict(review_token=token,**result)

def reviewed(d):
    if d.get('mode')=='pdf':
        data=read(d)
        if data.get('cv') and data['cv']!=perusahaan(d.get('cv'))['code']:
            raise ValueError('CV pada BOQ adalah '+perusahaan(data['cv'])['label']+'. Pilih CV tersebut atau ganti BOQ.')
        return data
    if d.get('mode')!='excel':return read(d)
    decision=d.get('review_decision')
    if decision=='apply':
        with REVIEW_LOCK:record=REVIEWS.get(d.get('review_token'))
        if not record or record['session']!=access.namespace.get() or record['identity'][:2]!=review_identity(d)[:2]:
            raise ValueError('Pratinjau biaya tidak tersedia untuk file/tab ini. Pilih ulang koreksi atau gunakan rincian RAB semula.')
        data=deepcopy(record['proposal'])
        if data is None:raise ValueError('Usulan biaya belum dapat dihitung. Gunakan rincian RAB semula untuk melanjutkan.')
        data['correction_notice']='Koreksi biaya dikonfirmasi: '+str(len(record['report']['changes']))+' baris. Nama dan lokasi mengikuti isian pengguna.'
    else:
        data=read(d)
        if decision=='keep':data['correction_notice']='Rincian biaya RAB dipertahankan sesuai konfirmasi pengguna.'
    if data.get('sum_errors'):
        raise ValueError('BOQ belum bisa diterbitkan. '+data['sum_errors'][0]+' Perbaiki rumus pada Excel lalu muat ulang.')
    if data.get('subtotal_repairs') and d.get('accepted_subtotals')!=data['subtotal_repairs']:
        raise ValueError('Periksa dan konfirmasi item yang sebelumnya tidak masuk subtotal di langkah 2.')
    if d.get('amount')!=data['amount']:raise ValueError('Nominal tampilan berbeda dari perhitungan. Muat ulang tab atau pratinjau biaya.')
    return data
def periksa(job,letter,boq):
    alerts=[]
    def text(f):
        try:
            r=PdfReader(str(f))
            return ' '.join((r.pages[i].extract_text() or '') for i in sorted({0,len(r.pages)-1}))
        except Exception:return ''
    parts=list(map(text,(job,letter,boq)))
    from dokumen import validate_embedded_totals
    validate_embedded_totals(PdfReader(str(boq)),parts[2])
    letter_cv,boq_cv=map(cv_dokumen,parts[1:])
    if letter_cv and boq_cv and letter_cv!=boq_cv:
        raise ValueError(f'CV surat ({letter_cv}) berbeda dari CV BOQ ({boq_cv}). Pilih pasangan berkas yang sesuai.')
    if not letter_cv or not boq_cv:
        alerts.append('CV belum terbaca di kedua dokumen. Periksa surat dan BOQ.')
    codes=[set(re.findall(r'\bSA\s*[.:\-]?\s*(\d{5,})\b',t,re.I)) for t in parts]
    if any(a and b and not a.intersection(b) for a in codes for b in codes):
        raise ValueError('Nomor SA berbeda. Periksa pekerjaan, surat dan BOQ: '+' / '.join(', '.join(sorted(k)) or '?' for k in codes))
    if not all(codes):alerts.append('Nomor SA tidak terbaca pada semua PDF. Periksa lokasi secara manual.')
    amt=re.search(r'(?i)sebesar\s+Rp\.?\s*([\d.,]+)',parts[1])
    roundval=re.search(r'(?i)DIBULATKAN\s*(?:Rp\.?\s*)?([\d.,]+)',parts[2])
    if amt and roundval:
        from dokumen import angka
        if angka(amt[1].rstrip('., '))!=angka(roundval[1].rstrip('., ')):
            raise ValueError('Nilai surat berbeda dengan nilai DIBULATKAN. Periksa PDF yang dipilih.')
    else:alerts.append('Periksa harga secara manual karena teks harga pada PDF tidak lengkap.')
    return alerts

def open_revision(d):
    original=revisi.open_pdf(output_roots(),session_tmp(),d)
    original['session']=access.namespace.get()
    key=secrets.token_hex(24)
    with REVIEW_LOCK:
        while len(REVISIONS)>=64:REVISIONS.pop(next(iter(REVISIONS)))
        REVISIONS[key]=original
    return dict(revision=key,files=original['files'],old=original['old'],location=original['location'])

def revise(d):
    with REVIEW_LOCK:original=REVISIONS.get(d.get('revision'))
    if not original or original['session']!=access.namespace.get():raise ValueError('Buka kembali PDF dari Riwayat berkas.')
    if d.get('checked') is not True:raise ValueError('Konfirmasi perubahan terlebih dahulu.')
    if d.get('mode')=='gabung' and d.get('action')=='join':
        if all(d.get(k)==v for k,v in original['files'].items()) and clean(d.get('lokasi'))==original['location']:
            raise ValueError('Pilih PDF pengganti atau ubah lokasi keluaran sebelum menyimpan revisi.')
        result=render_merge(d,JOIN_ROOT)
    elif d.get('mode')=='excel' and d.get('action')=='create' and original['old']:
        old=original['old']
        if not d.get('job'):raise ValueError('Sertakan PDF pekerjaan untuk revisi gabungan.')
        if any(clean(d.get(k))!=old[k] for k in ('spk','nomor','cv','tgl','undangan','lokasi','nama')):
            raise ValueError('Identitas SPK dan nomor surat harus sama dengan gabungan asal.')
        checked=reviewed(d)
        if checked['amount']!=d.get('amount'):raise ValueError('Muat ulang nominal RAB.')
        if d.get('cara')=='revisi':
            result=revisi.update_register(d,old,ROOT,render)
        elif d.get('cara')=='lokal':
            result=render(d,ROOT)
        else:raise ValueError('Pilih revisi lokal atau revisi dengan register.')
    else:raise ValueError('Pilih metode revisi yang tersedia.')
    result['revision']=True
    if not result.get('register'):result['notice'].append('Revisi lokal. Register Google Sheets tidak diubah.')
    copy_combined(result)
    if result.get('collection_file') and d.get('archive') is True:
        try:result['notice'].append(revisi.archive_copy(collection_folder(),original))
        except (ValueError,OSError) as e:result['notice'].append('Periksa salinan lama di PDF Gabungan. '+str(e))
    return result

def make(d):
    if d.get('revision'):return revise(d)
    if d.get('action') not in ('boq','join','create'):raise ValueError('Tindakan tidak dikenal.')
    if d.get('mode') in ('excel','pdf') and d.get('cara')=='auto' and d['action']=='create':
        check=reviewed(d)
        if d.get('amount')!=check['amount']:raise ValueError('Nominal berubah. Baca ulang sumber.')
    if d['mode'] in ('excel','pdf') and d['action']!='boq':
        if d['action']!='create':raise ValueError('Gunakan Buat surat.')
        if d.get('cara')=='auto':
            if not d.get('checked'):raise ValueError('Konfirmasikan data terlebih dahulu.')
            result=sinkron.buat(d,ROOT,render)
            return copy_combined(result) if d.get('job') and result.get('combined') else result
        if d.get('cara')!='ulang':raise ValueError('Pilih penomoran otomatis atau cetak ulang.')
    elif d['mode'] not in ('excel','pdf','gabung','contoh'):raise ValueError('Mode tidak valid.')
    result=render(d,JOIN_ROOT if d['mode']=='gabung' else ROOT)
    return copy_combined(result) if result.get('combined') and d['mode']!='contoh' else result

def nama_gabungan(lokasi):
    name=clean(re.sub(r'[<>:"/\\|?*\x00-\x1f]',' ',clean(lokasi))).strip(' .')[:120].rstrip(' .')
    if not name:raise ValueError('Isi lokasi pengerjaan untuk nama PDF gabungan.')
    if re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]',name.split('.')[0],re.I):name='Lokasi '+name
    if (name+'.pdf').casefold() in ('pekerjaan.pdf','1.pdf','boq.pdf'):name+=' - Gabungan'
    return name+'.pdf'

def render_merge(d,root):
    combined=nama_gabungan(d.get('lokasi'))
    job,letter,boq=[source(d[key]) for key in ('job','letter','file')]
    notice=periksa(job,letter,boq)
    folder=datetime.now().strftime('%Y%m%d_%H%M%S_')+('Revisi_' if d.get('revision') else '')+'Gabungan_'+secrets.token_hex(4)
    root.mkdir(parents=True,exist_ok=True)
    out=root/folder
    # Publish the folder only after all four PDFs have been written successfully.
    with TemporaryDirectory(prefix='.bii-',dir=root) as temporary:
        ready=Path(temporary)/folder;ready.mkdir()
        names=['Pekerjaan.pdf','1.pdf','BOQ.pdf']
        for src,name in zip((job,letter,boq),names):shutil.copyfile(src,ready/name)
        counts=gabung(*(ready/name for name in names),ready/combined)
        ready.rename(out)
    return dict(folder=folder,folder_path=str(out.resolve()),download_prefix='siap-print',
                files=names+[combined],combined=combined,counts=counts,notice=notice)

def render(d,root):
    if d['mode']=='gabung':return render_merge(d,root)
    root.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(prefix='.dokumen-',dir=root) as temporary:
        result=render_documents(d,Path(temporary))
        target=root/result['folder']
        (Path(temporary)/result['folder']).rename(target)
        result['folder_path']=str(target.resolve())
        return result

def render_documents(d,root):
    z=reviewed(d)
    z['cv']=perusahaan(d.get('cv'))['code']
    if d['action']!='boq':periksa_nomor(d)
    if not z['rows'] and (z['nama']!=d['nama'] or z['lokasi']!=d['lokasi']):raise ValueError('Data tidak sesuai BOQ PDF. Perbaiki dokumen asal.')
    z.update(nama=clean(d['nama']),lokasi=clean(d['lokasi']))
    if not z['nama'] or not z['lokasi']:raise ValueError('Isi pekerjaan dan lokasi.')
    if d.get('amount')!=z['amount']:raise ValueError('Baca ulang RAB. Nominal berubah.')
    label=('Revisi ' if d.get('revision') else '')+z['lokasi']
    folder=datetime.now().strftime('%Y%m%d_%H%M%S_')+re.sub(r'[^\w -]','',label)[:42].strip()+'_'+secrets.token_hex(2)
    out=root/folder;out.mkdir(parents=True,exist_ok=False)
    notice=list(z.get('warn',[]))
    if z.get('correction_notice'):notice.append(z['correction_notice'])
    counts=[]
    boq=out/'BOQ.pdf'
    if z['rows']:
        cetak(z,boq)
        attach_file(boq,AUTOINPUT_NAME,json.dumps(build_autoinput(z,d),ensure_ascii=False,indent=2).encode('utf-8'))
    else:shutil.copyfile(source(d['file']),boq)
    job=source(d['job']) if d.get('job') else None
    letter=None
    if d['action']!='boq':
        doc=out/'1.docx'
        isi_surat({**d,**z},z['amount'],doc)
        try:
            letter=ekspor(doc)
            if not PdfReader(str(letter)).pages:raise ValueError('PDF surat kosong.')

        except Exception as err:
            if d.get('revision'):raise ValueError('Revisi dibatalkan karena PDF surat gagal dibuat. '+str(err)) from err
            if d.get('cara')=='auto' and d['mode']!='contoh':
                raise ValueError('PDF surat gagal dibuat. Periksa Word atau LibreOffice. Tidak ada nomor baru. '+str(err)) from err
            letter=None
            notice.append('DOCX tersimpan. Ekspor PDF gagal. '+str(err))
        if letter and len(PdfReader(str(letter)).pages)>1:notice.append('Surat lebih dari satu halaman. Periksa tata letak.')
    combined=None
    if job and letter:
        notice.extend(periksa(job,letter,boq))
        combined=nama_gabungan(z['lokasi'])
        counts=gabung(job,letter,boq,out/combined)
    return dict(folder=folder,folder_path=str(out.resolve()),download_prefix='hasil',files=sorted(f.name for f in out.iterdir() if f.is_file() and not f.name.startswith('~')),combined=combined,counts=counts,notice=notice)

def prepare_result(folder,files,**extra):
    return dict(folder=folder,folder_path=str((ROOT/folder).resolve()),download_prefix='hasil',files=files,**extra)

def save_rab(d,draft_only=False):
    draft=deepcopy(d['draft'])
    data=persiapan.calculate(draft,final=not draft_only)
    folder=datetime.now().strftime('%Y%m%d_%H%M%S_RAB_')+secrets.token_hex(4)
    ROOT.mkdir(parents=True,exist_ok=True)
    names=['Draf RAB.json']
    with TemporaryDirectory(prefix='.rab-',dir=ROOT) as temporary:
        stage=Path(temporary)/folder;stage.mkdir()
        (stage/names[0]).write_text(json.dumps(draft,ensure_ascii=False,indent=2),encoding='utf-8')
        if not draft_only:
            persiapan.write_excel(data,draft,stage/'RAB.xlsx')
            cetak(data,stage/'BOQ.pdf')
            attach_file(stage/'BOQ.pdf',AUTOINPUT_NAME,json.dumps(build_autoinput(data,dict(cv=draft.get('cv'),spk=draft.get('spk'),tab=draft.get('template'))),ensure_ascii=False).encode())
            names+=['RAB.xlsx','BOQ.pdf']
        stage.rename(ROOT/folder)
    result=prepare_result(folder,names,amount=data['amount'])
    if not draft_only:
        file=secrets.token_hex(16)+'.xlsx';shutil.copyfile(ROOT/folder/'RAB.xlsx',source(file))
        result.update(file=file,tab='RAB',nama=data['nama'],lokasi=data['lokasi'],cv=data['cv'],spk=clean(draft.get('spk')))
    return result

def package_entries(d):
    entries=d.get('entries')
    if not isinstance(entries,list) or not 1<=len(entries)<=100:raise ValueError('Pilih 1–100 berkas pekerjaan.')
    return [{**entry,'path':source(entry.get('file'))} for entry in entries]

def preview_documentation(d):
    prepared=[e for e in package_entries(d) if e.get('category')=='dokumentasi']
    if not prepared:raise ValueError('Tambahkan dokumentasi terlebih dahulu.')
    with TemporaryDirectory(prefix='preview-',dir=TMP) as temporary:
        pdf=Path(temporary)/'Dokumentasi.pdf'
        persiapan.assemble(prepared,pdf,temporary,clean(d.get('nama')) or 'Belum diisi',
                           clean(d.get('lokasi')) or 'Belum diisi',d.get('cv'))
        return pdf.read_bytes()

def save_package(d,mode='save'):
    prepared=[] if mode=='ready' else package_entries(d)
    folder=datetime.now().strftime('%Y%m%d_%H%M%S_Pekerjaan_')+secrets.token_hex(4)
    ROOT.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='.paket-',dir=ROOT) as temporary:
        stage=Path(temporary)/folder;stage.mkdir()
        pdf=stage/'Pekerjaan.pdf'
        counts={}
        if mode=='ready':
            src=source(d['file'])
            if src.suffix!='.pdf' or not PdfReader(src).pages:raise ValueError('Pilih PDF pekerjaan yang dapat dibaca.')
            shutil.copyfile(src,pdf)
        elif mode=='draft':
            for entry in prepared:
                if entry['category'] not in ('desain','dokumentasi','bon') or entry['path'].suffix not in ('.pdf','.jpg','.jpeg','.png') or not entry['path'].is_file():
                    raise ValueError('Periksa berkas sumber dan jenis lampiran.')
        else:
            counts=persiapan.assemble(prepared,pdf,temporary,clean(d.get('nama')),clean(d.get('lokasi')),d.get('cv'))
        manifest={key:d.get(key) for key in ('nama','lokasi','cv','spk')}
        fields=('name','category','rotation','caption','subtitle','caption_size','subtitle_size')
        manifest['entries']=[{key:e[key] for key in fields if key in e} for e in prepared]
        (stage/'Susunan berkas.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        stage.rename(ROOT/folder)
    if mode=='draft':return prepare_result(folder,['Susunan berkas.json'])
    file=secrets.token_hex(16)+'.pdf';shutil.copyfile(ROOT/folder/'Pekerjaan.pdf',source(file))
    return prepare_result(folder,['Pekerjaan.pdf','Susunan berkas.json'],job=file,counts=counts,nama=clean(d.get('nama')),lokasi=clean(d.get('lokasi')))

def cad_source(name):
    if not isinstance(name,str) or not re.fullmatch(r'[a-f0-9]{32}\.(dwg|dxf)',name):
        raise ValueError('Pilih gambar DWG atau DXF.')
    return session_tmp()/name

def save_cad(d):
    src=cad_source(d['file'])
    if not src.stat().st_size:raise ValueError('File desain kosong.')
    folder=datetime.now().strftime('%Y%m%d_%H%M%S_Desain_')+secrets.token_hex(4)
    ROOT.mkdir(parents=True,exist_ok=True)
    name='Desain'+src.suffix
    with TemporaryDirectory(prefix='.cad-',dir=ROOT) as temporary:
        stage=Path(temporary)/folder;stage.mkdir()
        shutil.copyfile(src,stage/name)
        meta={k:d[k] for k in ('nama','lokasi','spk','cv')}
        meta['sumber']=clean(d.get('name'))[:250]
        (stage/'Identitas desain.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf-8')
        stage.rename(ROOT/folder)
    return prepare_result(folder,[name,'Identitas desain.json'])

def check_changes(route,d,state=None):
    values=d['draft'] if route=='/rab/save' else d
    if not state and STORE and values.get('spk') and (route=='/rab/save' or route=='/make' and d.get('mode')=='excel'):
        from bii.spk import key
        with STORE.engine.connect() as con:
            sid=con.execute(text('SELECT id FROM spk WHERE cv=:cv AND number_key=:num'),
                dict(cv=perusahaan(values.get('cv'))['code'],num=key(values['spk']))).scalar()
        if sid:state=projects.load(STORE,sid)
    if route=='/rab/save':
        data=persiapan.calculate(d['draft'],final=True)
        title=state['row']['nama'] if state else data['nama']
        report=validation.preflight(STORE,state,data,title,values.get('source_job') or values.get('template',''))
    elif route=='/make' and d.get('mode')=='excel':
        data=reviewed(d)
        title=state['row']['nama'] if state else d.get('spk_nama') or d.get('nama')
        report=validation.preflight(STORE,state,data,title,data.get('nama'),bool(d.get('revision')))
    elif route=='/make' and d.get('revision'):
        report=dict(warnings=[],changes=[],errors=[],revision=True)
    else:return
    if state and 'project' not in d and values.get('lokasi'):
        report['warnings'].extend(validation.compare_address(state['row']['lokasi'],values['lokasi'],'Lokasi isian'))
    return validation.confirm(report,d)

def project_request(route,d):
    if STORE is None:raise ValueError('Buka aplikasi melalui JALANKAN.bat untuk menggunakan arsip MySQL.')
    user=access.current.get()
    if route=='/pekerjaan/list':return dict(rows=projects.listing(STORE,user))
    sid=projects.project_id(d.get('project'))
    if route=='/pekerjaan/detail':
        state=projects.load(STORE,sid)
        if not state['row']['listed']:return dict(archived=True)
        result=projects.public(state)
        if user and user['role']=='designer':
            result['batches']=[dict(id=b['id'],date=b['date'],reason=b['reason'],docs=[
                doc for doc in b['docs'] if doc['kind'] in ('cad','desain')]) for b in result['batches']]
            result['batches']=[b for b in result['batches'] if b['docs']]
            return {k:result[k] for k in ('row','stamp','batches')}
        return result
    if route=='/pekerjaan/buka':return projects.restore(STORE,projects.load(STORE,sid),d.get('part'),session_tmp(),d.get('version'))
    with STORE.lock:
        state=projects.load(STORE,sid)
        projects.check(state,d)
        if route=='/pekerjaan/validasi':return validation.review(STORE,state)
        if route=='/pekerjaan/setujui':return validation.approve(STORE,state,d)
        if route=='/pekerjaan/input':return projects.record_input(STORE,state,d)
        row=state['row']
        identity={k:row[k] for k in ('cv','nama','lokasi','spk','tgl')}
        preview=check_changes(route,d,state)
        if preview:return preview
        if route in ('/rab/save','/rab/draft'):
            data=dict(d,draft=dict(d['draft'],**identity))
            result=archive(save_rab(data,route.endswith('/draft')),data)
        elif route in ('/paket/save','/paket/draft','/paket/ready'):
            data=dict(d,**identity)
            if route=='/paket/ready':data['entries']=[]
            result=archive(save_package(data,route.split('/')[-1]),data)
        elif route=='/pekerjaan/desain':
            file=source(d['file'])
            if file.suffix not in ('.pdf','.jpg','.jpeg','.png'):raise ValueError('Pilih PDF atau gambar desain.')
            try:
                if file.suffix=='.pdf':
                    if not len(PdfReader(file).pages):raise ValueError()
                else:
                    from PIL import Image
                    with Image.open(file,formats=['JPEG','PNG']) as picture:picture.verify()
            except Exception as exc:
                raise ValueError('Desain tidak dapat dibaca. Pilih PDF tanpa sandi atau gambar JPG/PNG yang valid.') from exc
            entries=projects.restore(STORE,state,'paket',session_tmp())['entries']
            entries=[e for e in entries if e['category']!='desain']
            entries.insert(0,dict(category='desain',name=clean(d['name'])[:200],file=file.name,rotation=0,caption=''))
            data=dict(identity,entries=entries)
            result=archive(save_package(data,'draft'),data)
            result=dict(notice=result.get('notice',[]))
        elif route=='/pekerjaan/cad':
            result=archive(save_cad(identity|dict(file=d['file'],name=d.get('name'))),identity)
        elif route=='/pekerjaan/ambil':
            batch=next((b for b in state['batches'] if b['id']==d.get('batch') and not b['reason']),None)
            path=projects.verified(STORE,projects.file_of(batch,'merged'))
            data=dict(identity,file=revisi.extract_job(path,session_tmp()))
            result=archive(save_package(data,'ready'),data)
        elif route=='/pekerjaan/gabung':
            if state['complete']:raise ValueError('Gabungan terbaru sudah tersedia.')
            data=projects.restore(STORE,state,'gabung',session_tmp())
            data.update(identity,mode='gabung',action='join')
            result=archive(make(data),data)
        elif route=='/make':
            if d.get('mode')!='excel' or not state['ready'] or d.get('revision'):
                raise ValueError('Gunakan RAB aktif dari halaman pekerjaan.')
            if d.get('tab')!=('RAB' if state['active']['feature']=='rab' else state['active']['sheet']):
                raise ValueError('Tab RAB berbeda dari versi aktif.')
            for field,kind,batch in [('file','excel',state['active']),('job','job',state['job'])]:
                doc=projects.file_of(batch,kind)
                if bool(doc)!=bool(d.get(field)) or doc and projects.digest(source(d[field]))!=doc['sha']:
                    raise ValueError('Sumber telah berubah. Buka kembali pekerjaan dan periksa berkas.')
            data=dict(d,**identity)
            result=archive(make(data),data)
        else:raise ValueError('Tindakan pekerjaan tidak dikenal.')
        try:
            current=projects.load(STORE,sid)
            result.update(stamp=current['stamp'],ready=current['ready'] and not current['unfinished'])
            if current['stamp']==state['stamp']:
                result['ready']=False
                result.setdefault('notice',[]).append('Hasil belum terhubung ke SPK. Periksa Riwayat berkas sebelum melanjutkan.')
        except Exception:
            result.setdefault('notice',[]).append('Hasil tersimpan. Muat ulang pekerjaan sebelum melanjutkan.')
        return result


def dashboard(user):
    rows=projects.listing(STORE,user)
    active_ids={r['id'] for r in rows}
    where='cv IN :cvs' if user['role']!='super' else '1=1'
    with DB.connect() as con:
        issues=[] if user['role']=='designer' else [dict(batch=bid,cv=cv,spk=num,location=loc,reason=reason)
            for bid,cv,num,loc,reason in con.execute(text("SELECT id,cv,spk_number,location,reason FROM batches WHERE reason<>'' AND "+where+
                ' ORDER BY occurred DESC'),dict(cvs=tuple(user['cvs'])))]
        recent=[dict(name=name,action=action,detail=detail,date=str(dt),project=sid if sid in active_ids else None,cv=cv)
            for name,action,detail,dt,sid,cv,uid in con.execute(text('''SELECT u.full_name,a.action,a.detail,a.created_at,a.spk_id,a.cv,a.user_id
               FROM activity a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 200'''))
            if user['role']=='super' or cv in user['cvs'] and (user['role']!='designer' or uid==user['id'] and sid in user['assigned'])]
    return dict(rows=rows,issues=issues,recent=recent[:30])


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def answer(self,obj,code=200,kind='application/json'):
        b=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        if getattr(self,'new_cookie',None) is not None:
            self.send_header('Set-Cookie',AUTH.cookie+'='+self.new_cookie+'; Path=/; HttpOnly; SameSite=Strict'+('' if self.new_cookie else '; Max-Age=0'))
        self.send_header('X-Frame-Options','SAMEORIGIN' if kind=='application/pdf' else 'DENY')
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        try:
            self.end_headers()
            self.wfile.write(b)
        except (BrokenPipeError,ConnectionAbortedError,ConnectionResetError):
            self.close_connection=True
    def valid(self):return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
    def session(self):
        return AUTH.resolve(self.headers.get('Cookie'),touch=self.headers.get('X-BII-Poll')!='1') if AUTH else None
    def page(self,name,token,user=None):
        html=(BASE/name).read_text(encoding='utf-8').replace('__TOKEN__',token)
        if name=='index.html':
            register=f'https://docs.google.com/spreadsheets/d/{sinkron.BOOK}/edit#gid={sinkron.GID}' if sinkron.BOOK else '#setup'
            html=html.replace('__REGISTER_URL__',register).replace('__JOIN_ROOT__',escape(str(JOIN_ROOT)))
        config=dict(user=user,setup=bool(AUTH and AUTH.setup))
        if name=='index.html':
            config['directors']={cv:perusahaan(cv)['direktur'] for cv in ('BII','AA')}
        config_js='<script>window.BII_CONFIG='+json.dumps(config,ensure_ascii=True).replace('<','\\u003c')+'</script>'
        html=html.replace('<body',config_js+'<body',1)
        return self.answer(html.encode(),kind='text/html; charset=utf-8')
    def do_GET(self):
        if not self.valid():return self.answer({},403)
        route=urlsplit(self.path).path
        pages={'/':'index.html','/persiapan':'persiapan.html','/riwayat':'riwayat.html','/spk':'spk.html','/pekerjaan':'pekerjaan.html','/dashboard':'dashboard.html','/akun':'akun.html'}
        if route in ('/persiapan.js','/ui.js','/ui.css','/riwayat.js','/spk.js','/pekerjaan.js','/dashboard.js','/akun.js','/login.js'):
            return self.answer((BASE/route[1:]).read_bytes(),kind='text/javascript; charset=utf-8' if route.endswith('.js') else 'text/css; charset=utf-8')
        session=self.session()
        if not session:
            if route in pages or route=='/login':return self.page('login.html',TOKEN)
            return self.answer(dict(error='Silakan masuk kembali.'),401)
        user=session['user'];token=session['token']
        if route=='/login':route='/dashboard'
        if route in pages:
            if user['role'] in ('viewer','designer') and (route in ('/','/persiapan') or route in ('/spk','/riwayat') and user['role']=='designer'):
                route='/dashboard'
            return self.page(pages[route],token,user)
        match=re.fullmatch('/dokumen/'+token+r'/(\d+)/(\d+)/[^/]+',route)
        if match and STORE:
            try:
                with DB.connect() as con:
                    access.project(con,user,match[1])
                    if user['role']=='designer':
                        access.require(con.execute(text("SELECT kind FROM documents WHERE id=:id"),dict(id=int(match[2]))).scalar() in ('cad','desain'))
                path=projects.document(STORE,match[1],match[2])
                mime={'.pdf':'application/pdf','.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png'}
                return self.answer(path.read_bytes(),kind=mime.get(path.suffix.lower(),'application/octet-stream'))
            except (OSError,ValueError):return self.answer(dict(error='Dokumen tidak ditemukan atau berubah.'),404)
        for prefix,root in output_roots().items():
            if self.path.startswith('/'+prefix+'/'+token+'/'):
                p=(root/unquote(self.path.split('/',3)[3])).resolve()
                if user['role']!='super':
                    if not p.parent.is_relative_to(root.resolve()):return self.answer({},404)
                    rel=p.parent.relative_to(root.resolve()).as_posix()
                    with DB.connect() as con:
                        if not access.folder_allowed(con,user,prefix,rel):return self.answer({},404)
                        allowed=con.execute(text('''SELECT d.sha256 FROM batches b JOIN documents d ON b.id=d.batch_id
                          WHERE b.source_key=:sk AND d.source_name=:name'''),dict(sk=access.source_key(prefix,rel),name=p.name)).scalars().all()
                        if not allowed or not p.is_file() or projects.digest(p) not in allowed:return self.answer({},404)
                kinds={'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','.xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','.json':'application/json; charset=utf-8'}
                kinds.update({'.dwg':'application/octet-stream','.dxf':'application/octet-stream'})
                if p.is_relative_to(root.resolve()) and p.is_file() and p.suffix.lower() in kinds:
                    return self.answer(p.read_bytes(),kind=kinds[p.suffix.lower()])
        self.answer({},404)
    def do_POST(self):
        if not self.valid():return self.answer({},403)
        if self.headers.get('Origin') not in (None,'http://'+self.headers['Host']):return self.answer({},403)
        login=self.path=='/login'
        session=self.session()
        if not session and not login:return self.answer(dict(error='Sesi berakhir. Silakan masuk kembali.'),401)
        if self.headers.get('X-BII')!=(TOKEN if login else session['token']):return self.answer(dict(error='Sesi berubah. Muat ulang halaman.'),403)
        user=session['user'] if session else None
        try:
            size=int(self.headers['Content-Length'])
            if not 0<=size<=(8192 if login else 150*1024**2):raise ValueError('Ukuran data tidak valid.')
            payload=self.rfile.read(size)
            if login:
                if not AUTH:raise ValueError('Database belum siap.')
                self.new_cookie=AUTH.login(json.loads(payload))
                if session:AUTH.logout(session)
                return self.answer(dict(ok=True))
            access.current.set(user)
            access.namespace.set(session['token'])
            if self.path.startswith('/upload/'):
                access.authorize(DB,user,self.path,{})
                name=secrets.token_hex(16)+'.'+self.path.split('/')[-1]
                p=cad_source(name) if self.path in ('/upload/dwg','/upload/dxf') else source(name)
                p.write_bytes(payload)
                return self.answer(dict(id=name,tabs=baca_excel(p) if p.suffix in ('.xlsx','.xlsm') else []))
            d=json.loads(payload)
            if not isinstance(d,dict):raise ValueError('Format data tidak sesuai.')
            access.authorize(DB,user,self.path,d)
            if self.path=='/logout':
                AUTH.logout(session);self.new_cookie=''
                return self.answer(dict(ok=True))
            if self.path.startswith('/akun/'):return self.answer(access.manage(DB,self.path,user,d))
            if self.path=='/dashboard':return self.answer(dashboard(user))
            if self.path in ('/rab/save','/make') and 'project' not in d:
                preview=check_changes(self.path,d)
                if preview:return self.answer(preview)
            if self.path.startswith('/pekerjaan/') or ('project' in d and self.path in (
                    '/rab/save','/rab/draft','/paket/save','/paket/draft','/paket/ready','/make')):
                return self.answer(project_request(self.path,d))
            if self.path=='/spk/bii':return self.answer(spk_bii())
            if self.path in ('/spk/list','/spk/preview','/spk/import'):
                return self.answer(manage_spk(self.path,d))
            if self.path=='/gabungan/folder':
                os.startfile(str(collection_folder()))
                return self.answer(dict(ok=True))
            if self.path=='/riwayat':
                history=STORE.history()
                if user['role']!='super':
                    with DB.connect() as con:
                        ids=set(con.execute(text('SELECT id FROM batches WHERE cv IN :cv'),dict(cv=tuple(user['cvs']))).scalars())
                    history.update(records=[r for r in history['records'] if r.get('batch') in ids],warnings=[],storage=True)
                return self.answer(history)
            if self.path=='/arsip/folder' and STORE:return self.answer(STORE.open(d))
            if self.path=='/revisi/buka':return self.answer(open_revision(d))
            if self.path=='/riwayat/folder':return self.answer(riwayat.open_folder(output_roots(),d))
            if self.path=='/status':return self.answer({'configured':sinkron.CONFIG.is_file()})
            if self.path=='/check':return self.answer(sinkron.request('check'))
            if self.path=='/save':return self.answer(sinkron.simpan(d['url'],d['key']))
            if self.path=='/script':
                if not sinkron.BOOK:raise ValueError('Isi sheet_id dan sheet_gid di bii.local.json lalu jalankan ulang aplikasi.')
                script=(BASE/'NomorSurat.gs').read_text(encoding='utf-8')
                script=script.replace('__BOOK_BII__',sinkron.BOOK).replace('const TAB_BII=0;',f'const TAB_BII={sinkron.GID};')
                return self.answer({'script':script})
            if self.path=='/read':return self.answer(read(d))
            if self.path=='/review':return self.answer(review(d))
            if self.path=='/make':return self.answer(archive(make(d),d))
            if self.path=='/rab/template':
                if source(d['file']).suffix not in ('.xlsx','.xlsm'):raise ValueError('Pilih template Excel.')
                result=persiapan.template(source(d['file']),d['tab'])
                for group in result['groups']:
                    for item in group['items']:item['source']='Excel / '+d['tab']+' / '+item['source'].split(' / ')[-1]
                return self.answer(result)
            if self.path=='/rab/catalog':return self.answer(master_harga.catalog())
            if self.path=='/rab/master':return self.answer(master_harga.save(d))
            if self.path=='/rab/new':return self.answer(master_harga.new_rab())
            if self.path=='/rab/measure':return self.answer(persiapan.measure(d.get('unit'),d.get('points')))
            if self.path=='/rab/calculate':return self.answer(persiapan.calculate(d['draft']))
            if self.path=='/rab/save':return self.answer(archive(save_rab(d),d))
            if self.path=='/rab/draft':return self.answer(archive(save_rab(d,True),d))
            if self.path=='/paket/preview':return self.answer(preview_documentation(d),kind='application/pdf')
            if self.path=='/paket/save':return self.answer(archive(save_package(d),d))
            self.answer({},404)
        except PermissionError:
            self.answer(dict(error='Akses ditolak untuk akun ini.'),403)
        except Exception as err:
            if not isinstance(err,(ValueError,ConnectionError)) and not login:traceback.print_exc()
            detail=str(err) if isinstance(err,(ValueError,ConnectionError)) else 'Proses gagal. Periksa berkas dan koneksi lokal.'
            self.answer(dict(error=detail or 'Periksa berkas dan data.'),400)
        finally:
            access.current.set(None);access.namespace.set('')
if __name__=='__main__':
    print('Menyiapkan MySQL BII…',flush=True)
    start_database()
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url='http://127.0.0.1:'+str(server.server_port)+'/dashboard'
    print('Buka '+url+'  |  Tutup jendela terminal setelah selesai.',flush=True)
    if AUTH.setup:
        print('Kode penyiapan Super Admin (jangan dibagikan) '+AUTH.setup,flush=True)
        url+='#setup='+AUTH.setup
    if '--test' not in sys.argv:threading.Timer(.6,webbrowser.open,args=[url]).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();WORK.cleanup()
