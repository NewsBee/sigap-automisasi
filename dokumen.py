import re,os,shutil,tempfile,subprocess,json
from datetime import date
from decimal import Decimal,ROUND_HALF_UP
from zipfile import ZipFile,ZIP_DEFLATED
from pathlib import Path
from lxml import etree as X
from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter
from contoh import demo
from bii.settings import BASE, OPTIONS, PRIVATE
BULAN='- Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember'.split()
COMPANIES={
    'BII':{
        'code':'BII',
        'nama':'CV. BARA INTAN INTERNUSA',
        'label':'CV. Bara Intan Internusa',
        'direktur':OPTIONS.get('director_BII','[Direktur BII]'),
        'prefix':'BII-SP',
        'template':'Surat-BII.docx',
    },
    'AA':{
        'code':'AA',
        'nama':'CV. ABHINAYA ABADI',
        'label':'CV. Abhinaya Abadi',
        'direktur':OPTIONS.get('director_AA','[Direktur AA]'),
        'prefix':'AA-SP',
        'template':'Surat-AA.docx',
    },
}
CV=COMPANIES['BII']['nama']

def perusahaan(kode=None):
    k='BII' if kode is None or str(kode).strip()=='' else str(kode).strip().upper()
    if k not in COMPANIES:raise ValueError('Pilihan CV tidak dikenal.')
    return COMPANIES[k]

def tanggal(iso):
    d=date.fromisoformat(iso)
    return f'{d.day:02} {BULAN[d.month]} {d.year}'

def terbilang(n):
    def kata(x):
        if x<12:return ('','Satu','Dua','Tiga','Empat','Lima','Enam','Tujuh','Delapan','Sembilan','Sepuluh','Sebelas')[x]
        if x<20:return kata(x-10)+' Belas'
        for k,t in [(10**12,'Triliun'),(10**9,'Miliar'),(10**6,'Juta'),(1000,'Ribu'),(100,'Ratus'),(10,'Puluh')]:
            if x>=k:
                head=({100:'Seratus',1000:'Seribu'}[k] if k in (100,1000) and x//k==1 else kata(x//k)+' '+t)
                return (head+' '+kata(x%k)).strip()
    if not 0<n<10**15:raise ValueError('Periksa nominal penawaran.')
    return kata(n)+' Rupiah'

def clean(x):return ' '.join(str(x).split()) if x is not None else ''
def angka(v):
    if isinstance(v,str):
        v=re.sub(r'(?i)rp\.?|\s','',v)
        if v in ('-','–','—'):return Decimal(0)
        if ',' in v:v=v.replace('.','').replace(',','.')
        elif re.fullmatch(r'\d{1,3}(\.\d{3})+',v):v=v.replace('.','')
    try:
        d=Decimal(str(v))
        if d.is_finite() and abs(d)<10**16:return d
    except Exception:pass
    raise ValueError('Angka tidak dikenali: '+str(v)[:60]+'. Periksa rumus dan simpan ulang Excel.')
def idr(v):
    return f'{angka(v).quantize(Decimal(".01"),rounding=ROUND_HALF_UP):,.2f}'.translate(str.maketrans(',.','.,'))
def raw_num(v):
    d=angka(v).quantize(Decimal('0.00000001'),rounding=ROUND_HALF_UP)
    s=format(d,'f').rstrip('0').rstrip('.')
    return '0' if s in ('','-0') else s
AUTOINPUT_NAME='autoinput.json'
def bulat(v):
    d=angka(v)
    if d!=int(d) or d<=0:raise ValueError('DIBULATKAN harus berisi rupiah utuh positif.')
    return int(d)

def baca_excel(path,tab=None):
    with ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>300*1024**2:raise ValueError('Excel terlalu besar.')
    wb=load_workbook(path,read_only=True,data_only=True,keep_links=False)
    try:
        if tab is None:return [s.title for s in wb.worksheets if s.sheet_state=='visible']
        s=wb[tab]
        values=[list(r) for r in s.iter_rows(min_row=1,max_row=min(s.max_row or 5000,5000),max_col=11,values_only=True)]
        data=baca_baris(values)
    finally:wb.close()
    if data['subtotal_issues']:
        # Load formulas only for a suspect subtotal. Most tabs need one pass.
        from koreksi import prepare_subtotals
        wb=load_workbook(path,read_only=True,data_only=False,keep_links=False)
        try:
            formulas=[list(r) for r in wb[tab].iter_rows(max_row=len(values),max_col=11,values_only=True)]
        finally:wb.close()
        data,_,_=prepare_subtotals(data,values,formulas)
    return data

def baca_baris(grid):
    mentah=None;nama=lokasi=''; tempat=[]; rows=[]; raw_rows=[]; source_rows=[]; start=False; amount=None; warn=[]
    bagian=judul=''
    subtotal_items=Decimal(0)
    group_items=Decimal(0)
    group_rows=[];subtotal_issues=[];sum_errors=[]
    previous_block=False
    for no,raw in enumerate(grid,1):
        cells=(list(raw)+['']*11)[:11]
        a,b,c,d,e,f,g,h,i,j,k=map(clean,cells)
        line=' '.join(filter(None,[a,b,c,d,e,f,g]))
        if not start:
            if re.match(r'^PEKERJAAN\b',line,re.I):nama=re.sub(r'(?i)^pekerjaan\s*:?\s*','',line)
            if re.match(r'^LOKASI\b',line,re.I):lokasi=re.sub(r'(?i)^lokasi\s*:?\s*','',line)
            if 'URAIAN' in line.upper() and 'PEKERJAAN' in line.upper():start=True
            continue
        if not any((line,h,i,j,k)):continue
        if any(t.startswith(('#REF!','#N/A','#VALUE!','#DIV/0!','#NAME?','#NUM!')) for t in map(clean,cells)):
            raise ValueError(f'Error Excel pada baris {no}. Perbaiki RAB dahulu.')
        source_rows.append(no)
        def fmt(ix):
            x=cells[ix]
            if not clean(x):return ''
            return '-' if ix>=9 and angka(x)==0 else idr(x)
        loc=re.match(r'^(?:B\s*\.?\s*\d+\.?\s+)?Lokasi\s*:?\s*(.+)',line,re.I)
        if loc:
            tempat.append(loc[1])
            # B2 restarts the numbering after TOTAL BIAYA - B1 in the two-block sheets.
            # Keep a heading for the second block, without carrying over the address.
            if previous_block and re.match(r'^B\s*\.?\s*2\.?\s+Lokasi\b',line,re.I) and bagian.startswith('B'):
                bagian='C. PEKERJAAN TAMBAHAN'
                judul='';previous_block=False
                rows.append(['bagian','C.','PEKERJAAN TAMBAHAN','','','','']);raw_rows.append(None)
                warn.append('Blok kedua setelah total B1 ditampilkan terpisah sebagai bagian C. Periksa rincian kedua bagian.')
                continue
            rows.append(['lokasi','',line,'','','','']);raw_rows.append(None)
        elif re.match(r'^(TOTAL|PPN|PPh|DIBULATKAN|PEMBULATAN|JUMLAH BIAYA)\b',line,re.I):
            if not k:raise ValueError(f'Nilai K{no} kosong. Hitung dan simpan ulang Excel.')
            previous_block=bool(re.fullmatch(r'TOTAL BIAYA\s*-\s*B1',line,re.I))
            if 'KESELURUHAN' in line.upper() and abs(angka(cells[10])-subtotal_items)>Decimal('0.01'):
                sum_errors.append(f'K{no} memuat Rp{idr(cells[10])}, tetapi jumlah seluruh item sebelum pajak Rp{idr(subtotal_items)}. Periksa rentang subtotal Excel.')
                warn.append(sum_errors[-1])
            rows.append(['total','',line,'','','',fmt(10)]);raw_rows.append(None)
            if line.upper()=='TOTAL':mentah=angka(cells[10])
            if re.match('DIBULATKAN|PEMBULATAN',line,re.I):
                amount=bulat(cells[10]);break
        elif re.search(r'sub\s*total',line+' '+j,re.I):
            if not k:raise ValueError(f'Periksa subtotal K{no}.')
            if abs(angka(cells[10])-group_items)>Decimal('0.01'):
                subtotal_issues.append(dict(row=no,items=group_rows,label=j or line))
                sum_errors.append(f'{j or line} di K{no} memuat Rp{idr(cells[10])}, sedangkan jumlah itemnya Rp{idr(group_items)}.')
                warn.append(sum_errors[-1])
            group_items=Decimal(0);group_rows=[]
            rows.append(['sub','',j or line,'','','',fmt(10)]);raw_rows.append(None)
        elif re.fullmatch(r'[A-Z]\.?',a) and not (i or k):
            group_items=Decimal(0);group_rows=[];previous_block=False
            bagian=clean(f'{a} {line[len(a):].strip()}');judul=''
            rows.append(['bagian',a,line[len(a):].strip(),'','','','']);raw_rows.append(None)
        else:
            parts=[v for v in [a,b,c,d,e,f,g] if v]
            code=parts.pop(0) if parts and re.fullmatch(r'(?:\d+[.)]?|[-•–])',parts[0]) else ''
            if h or i or k:
                if not i or not k or not j:
                    raise ValueError(f'Periksa volume atau biaya I:K baris {no}. Simpan hasil rumus di Excel. Isi nol jika memang gratis.')
                subtotal_items+=angka(cells[10]);group_items+=angka(cells[10])
                group_rows.append(no)
                if abs(angka(cells[8])*angka(cells[9])-angka(cells[10]))>Decimal('0.02'):
                    warn.append(f'K{no} ({clean(" ".join(parts))}) berbeda dari volume × harga satuan.')
                vol_t,harga_t,jml_t=fmt(8),fmt(9),fmt(10)
                if angka(cells[9]) and not angka(cells[10]):
                    jml_t=idr(0)
                rows.append(['item',code,'   '.join(parts),h,vol_t,harga_t,jml_t])
                raw_rows.append(dict(row=no,bagian=bagian,judul=judul,no=code,uraian=' '.join(parts),satuan=h,
                                     volume=raw_num(cells[8]),harga=raw_num(cells[9]),jumlah=raw_num(cells[10]),
                                     tampil=dict(volume=vol_t,harga=harga_t,jumlah=jml_t)))
            else:
                group_items=Decimal(0);group_rows=[];previous_block=False
                judul=clean(f'{code} {" ".join(parts)}')
                rows.append(['judul',code,' '.join(parts),'','','','']);raw_rows.append(None)
    if not start or amount is None or not any(r[0]=='item' for r in rows):
        raise ValueError('Perlu kolom A–K, header URAIAN PEKERJAAN dan baris DIBULATKAN dengan angka di K. Pilih tab lain atau pakai BOQ PDF.')
    if tempat:
        # B1/B2 addresses belong to the reused template, not the new SPK.
        source_rows=[n for n,r in zip(source_rows,rows) if r[0]!='lokasi']
        raw_rows=[x for x,r in zip(raw_rows,rows) if r[0]!='lokasi']
        rows=[r for r in rows if r[0]!='lokasi']
    if 'Ø 50' in nama.upper() and any('Ø90' in r[2].replace(' ','') for r in rows):warn.append('Judul menyebut Ø 50, tetapi rincian memuat Ø90. Pastikan diameter dan jenis pipa.')
    if mentah is None or mentah<1:raise ValueError('TOTAL sebelum DIBULATKAN harus terisi dan bernilai positif.')
    # Setara dengan ROUNDDOWN(TOTAL,0) untuk biaya positif, sebelum format tampilan.
    nominal=int(mentah)
    rows[-1][-1]=idr(nominal)
    return dict(nama=nama,lokasi=lokasi,rows=rows,raw_rows=raw_rows,source_rows=source_rows,
                amount=nominal,warn=warn,words=terbilang(nominal),asli=amount,
                subtotal_issues=subtotal_issues,sum_errors=sum_errors,subtotal_repairs=[],
                total_raw=raw_num(mentah),total_tampil=idr(mentah))

def build_autoinput(data,meta=None):
    meta=meta or {}
    items=[x for x in data.get('raw_rows',[]) if x]
    return dict(
        schema_version=1,
        source=dict(sheet=meta.get('tab',''),excel_row_count=len(data.get('source_rows',[]))),
        meta=dict(
            cv=perusahaan(meta.get('cv') or data.get('cv'))['nama'],
            nama=data.get('nama',''),
            lokasi=data.get('lokasi',''),
            spk=clean(meta.get('spk','')),
            nomor_surat=clean(meta.get('nomor','')),
            tanggal=clean(meta.get('undangan','') or meta.get('tgl','')),
            total_tampil=data.get('total_tampil',''),
            total_asli=data.get('total_raw',''),
            amount_boq=data.get('amount'),
            dibulatkan_sumber=data.get('asli'),
        ),
        items=items,
    )

def attach_file(pdf_path,filename,content):
    path=Path(pdf_path)
    reader=PdfReader(str(path))
    writer=PdfWriter()
    for page in reader.pages:writer.add_page(page)
    for name,blobs in reader.attachments.items():
        if name!=filename and blobs:writer.add_attachment(name,blobs[0])
    writer.add_attachment(filename,content)
    tmp=path.with_suffix(path.suffix+'.tmp')
    try:
        with open(tmp,'wb') as f:writer.write(f)
        os.replace(tmp,path)
    except Exception:
        if tmp.exists():tmp.unlink()
        raise

def cv_dokumen(text):
    name=clean(text).upper()
    matches=[k for k,info in COMPANIES.items()
             if re.search(r'\bCV\.?\s*'+re.escape(info['nama'][4:])+r'\b',name)
             or re.search(r'/\s*'+re.escape(info['prefix'])+r'\s*/',name)]
    return matches[0] if len(matches)==1 else None

def validate_embedded_totals(reader,text):
    """Compare BII's original amounts with the tax base, not the rounded display sum."""
    if AUTOINPUT_NAME not in reader.attachments:return
    base=re.search(r'(?i)Jumlah sebelum pajak \(dari nilai asli\)\s*([\d.,]+)',text)
    if not base:base=re.search(r'(?im)TOTAL BIAYA\s*-\s*KESELURUHAN[^\n\d]*\s*([\d.,]+)',text)
    if not base:return
    try:
        payload=json.loads(reader.attachments[AUTOINPUT_NAME][0])
        if payload.get('schema_version')!=1:return
        total=sum((Decimal(str(item['jumlah'])) for item in payload['items']),Decimal(0))
        if not total.is_finite():raise ValueError()
    except (ValueError,ArithmeticError,KeyError,TypeError,AttributeError,IndexError) as err:
        raise ValueError('Rincian autoinput pada BOQ tidak dapat diverifikasi. Buat ulang dari Excel.') from err
    printed=angka(base[1])
    if abs(total-printed)>Decimal('.01'):
        raise ValueError(f'BOQ lama tidak cocok. Jumlah item Rp{idr(total)}, sebelum pajak tercetak Rp{idr(printed)}. Gunakan RAB Excel atau Edit gabungan → Ganti RAB Excel.')

def baca_pdf(path):
    reader=PdfReader(str(path))
    text='\n'.join(p.extract_text() or '' for p in reader.pages)
    validate_embedded_totals(reader,text)
    def grab(label):
        m=re.search(r'(?im)^\s*'+label+r'\s*:\s*(.+)$',text)
        return clean(m[1]) if m else ''
    values=re.findall(r'(?i)\bDIBULATKAN\s*(?:Rp\.?\s*)?([\d.,]+)',text)
    if len(values)!=1:raise ValueError('DIBULATKAN tidak terbaca secara unik. Gunakan RAB Excel atau gabungkan PDF yang sudah jadi.')
    n=bulat(values[0])
    cv=cv_dokumen(text)
    note='CV pada BOQ tidak terbaca dengan pasti. Periksa CV sebelum membuat surat.' if not cv else 'Surat mengikuti '+perusahaan(cv)['label']+' yang tercetak pada BOQ.'
    return dict(nama=grab('PEKERJAAN'),lokasi=grab('LOKASI'),cv=cv,amount=n,words=terbilang(n),rows=[],raw_rows=[],warn=[note,'BOQ PDF dipertahankan utuh. Cocokkan nama, lokasi dan harga sebelum membuat surat.'])

def periksa_nomor(data):
    info=perusahaan(data.get('cv'))
    periode=date.fromisoformat(data['tgl']).strftime('%m/%Y')
    if not re.fullmatch(r'[0-9]+/'+re.escape(info['prefix'])+'/'+periode,clean(data['nomor']),re.I):
        raise ValueError(f"Nomor surat harus berakhiran /{info['prefix']}/{periode} sesuai tanggal SPK.")
def isi_surat(data,n,out):
    periksa_nomor(data)
    info=perusahaan(data.get('cv'))
    vals=dict(Nama_Pekerjaan=data['nama'],Lokasi=data['lokasi'],No_SPK=data['spk'],Tanggal_SPK=tanggal(data['tgl']),Tanggal_Undangan=tanggal(data['undangan']),No_Surat_Penawaran=data['nomor'],Harga_Penawaran=f'{n:,}'.replace(',','.'),Terbilang_Penawaran=terbilang(n))
    if not all(clean(v) for v in vals.values()):raise ValueError('Lengkapi data surat.')
    used=set()
    template=PRIVATE/info['template']
    if not template.is_file():raise ValueError('Templat surat belum tersedia. Periksa '+template.name)
    with ZipFile(template) as src,ZipFile(out,'w',ZIP_DEFLATED) as dst:
        for f in src.namelist():
            raw=src.read(f)
            if f=='word/document.xml':
                root=X.fromstring(raw)
                for t in root.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t'):
                    if t.text and t.text.startswith('{{'):
                        key=t.text[2:-2];t.text=clean(vals[key]);used.add(key)
                raw=X.tostring(root,encoding='utf-8',xml_declaration=True,standalone=True)
            dst.writestr(f,raw)
    if used!=set(vals):raise ValueError(f"Periksa penanda template {info['template']}.")

def ekspor(path, *, libreoffice=False):
    path=Path(path).resolve();out=path.with_suffix('.pdf')
    if os.name=='nt' and not libreoffice:
        cmd="""$ErrorActionPreference='Stop'
$w=$null
$d=$null
try {
 $w=New-Object -ComObject Word.Application
 $w.Visible=$false
 $w.DisplayAlerts=0
 $d=$w.Documents.Open($env:BII_DOC,$false,$true,$false)
 $d.ExportAsFixedFormat($env:BII_PDF,17)
} finally {
 if($null -ne $d){$d.Close(0)}
 if($null -ne $w){$w.Quit()}
}"""
        try:
            subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],env={**os.environ,'BII_DOC':str(path),'BII_PDF':str(out)},capture_output=True,timeout=90,check=True)
            if out.is_file():return out
        except (OSError,subprocess.SubprocessError):pass
    lo=shutil.which('soffice') or next((str(p) for p in [Path(os.environ.get(key,''))/'LibreOffice/program/soffice.exe' for key in ('ProgramFiles','ProgramFiles(x86)')] if p.is_file()),None)
    if not lo:raise ValueError('Word tidak dapat mengekspor PDF. Buka DOCX di Microsoft Word atau instal LibreOffice, lalu gunakan Gabung 3 PDF.')
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run([lo,'-env:UserInstallation='+Path(profile).resolve().as_uri(),'--headless','--convert-to','pdf','--outdir',str(path.parent),str(path)],capture_output=True,timeout=100,check=True)
        if not out.is_file() or not out.stat().st_size:
            raise ValueError('LibreOffice tidak menghasilkan PDF. Periksa templat surat dan font.')
    if not out.is_file():raise ValueError('Gagal mengekspor surat. Coba simpan DOCX sebagai PDF.')
    return out
