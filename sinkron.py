"""Penghubung BII ke Google Apps Script. Tidak memerlukan paket tambahan."""
import os,re,json,hmac,secrets,time,hashlib,tempfile,ctypes,unicodedata
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlsplit
from urllib.error import URLError
from dokumen import perusahaan
from bii.settings import DATA,OPTIONS,secret

BOOK=OPTIONS.get('sheet_id','')
GID=int(OPTIONS.get('sheet_gid',0))
if BOOK and not re.fullmatch(r'[a-zA-Z0-9_-]+',BOOK):
    raise ValueError('Periksa sheet_id di bii.local.json. Gunakan ID tanpa URL.')
CONFIG=Path(os.getenv('LOCALAPPDATA',str(Path.home()/'.config')))/'BII-Dokumen'/'sheets-v12.dat'
if os.environ.get('BII_DATA_DIR'):
    CONFIG=DATA/'secrets'/'sheets.dat'

def _vault(content,save):
    if os.name!='nt' or os.getenv('BII_VAULT_KEY_FILE'):
        from cryptography.fernet import Fernet
        if not os.getenv('BII_VAULT_KEY_FILE'):
            raise ValueError('Siapkan BII_VAULT_KEY_FILE sebelum menyimpan koneksi Sheets.')
        vault=Fernet(secret('BII_VAULT_KEY_FILE').encode('ascii'))
        return vault.encrypt(content) if save else vault.decrypt(content)
    class Blob(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('data',ctypes.c_void_p)]
    raw=ctypes.create_string_buffer(content)
    src=Blob(len(content),ctypes.addressof(raw))
    dst=Blob()
    api=ctypes.windll.crypt32
    func=api.CryptProtectData if save else api.CryptUnprotectData
    if not func(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):
        raise ValueError('Windows tidak bisa membuka pengaturan. Hubungkan ulang sebagai pengguna ini.')
    try:return ctypes.string_at(dst.data,dst.size)
    finally:ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))

def _validate(url,key):
    if not re.fullmatch(r'https://script\.google\.com/macros/s/[\w-]{16,300}/exec',url,re.ASCII):
        raise ValueError('Tempel URL Web app dari Google Apps Script yang berakhiran /exec.')
    if not re.fullmatch('[a-f0-9]{64}',key):raise ValueError('Isi kunci BII_KEY yang sama dengan pengaturan Apps Script.')
    return url,key

def settings():
    if not CONFIG.is_file():raise ValueError('Hubungkan Google Sheets di bagian atas aplikasi terlebih dahulu.')
    try:return _validate(*json.loads(_vault(CONFIG.read_bytes(),False)))
    except Exception:raise ValueError('Baca pengaturan gagal. Hubungkan kembali Google Sheets.') from None

def simpan(url,key):
    config=_validate(url.strip(),key.strip())
    info=request('check',config=config)
    CONFIG.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    payload=_vault(json.dumps(config).encode(),True)
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent,delete=False) as f:
        f.write(payload)
    os.replace(f.name,CONFIG)
    return info

class LimitRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        dest=urlsplit(newurl)
        if dest.scheme!='https' or dest.netloc!='script.googleusercontent.com' or code not in (302,303):
            raise ValueError('Akses Web app belum cocok. Periksa URL /exec dan pengaturan deployment.')
        return Request(newurl,method='GET')

def _mac(key,prefix,text):
    return hmac.new(key.encode(),(prefix+text).encode(),hashlib.sha256).hexdigest()

def _network(url,payload):
    req=Request(url,data=payload,headers={'Content-Type':'application/json; charset=utf-8'})
    with build_opener(LimitRedirect).open(req,timeout=45) as stream:
        return stream.read(25000)

def request(op,data=None,nomor=None,config=None):
    if not BOOK:raise ValueError('Isi sheet_id dan sheet_gid di bii.local.json lalu jalankan ulang aplikasi.')
    url,key=config or settings()
    q=dict(id=secrets.token_hex(16),ts=int(time.time()*1000),op=op,data=data,nomor=nomor)
    raw=json.dumps(q,ensure_ascii=False,separators=(',',':'))
    payload=json.dumps(dict(raw=raw,sig=_mac(key,'req:',raw)),ensure_ascii=False).encode()
    try:
        ans=json.loads(_network(url,payload))
        if ans.get('error')=='AUTH':raise ValueError('Kunci tidak cocok atau jam komputer meleset. Periksa BII_KEY dan waktu Windows.')
        msg=ans['raw']
        if not hmac.compare_digest(_mac(key,'res:',msg),ans['sig']):raise ValueError('Balasan Google tidak terverifikasi.')
        response=json.loads(msg)
        if (response['id'],response['book'],response['tabId'])!=(q['id'],BOOK,GID):
            raise ValueError('Balasan tidak berasal dari register BII yang dipilih.')
        if not response.get('ok'):raise ValueError(response.get('error','Register gagal diproses.'))
        return response['result']
    except (OSError,URLError,KeyError,TypeError,AttributeError,json.JSONDecodeError) as err:
        raise ConnectionError('Tidak ada konfirmasi dari Google. Periksa koneksi, akses Web app dan pengaturan skrip.') from err

def _hash(text):return hashlib.sha256(text.encode()).hexdigest()
def _normalize(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def metadata(d):
    info=perusahaan(d.get('cv'))
    x={k:' '.join(str(d.get(k,'')).split()) for k in ('nama','lokasi','tgl','undangan','pemohon')}
    spk=re.sub(r'\s+','',_normalize(d.get('spk','')))
    if not spk or not all(x[k] for k in ('nama','lokasi','tgl','undangan')):
        raise ValueError('Lengkapi nama, lokasi, nomor SPK dan tanggal.')
    x['sid']=_hash('BII-SP|'+spk)
    extra=[] if info['code']=='BII' else [info['code']]
    x['fid']=_hash(json.dumps([_normalize(x[k]) for k in ('lokasi','nama','pemohon','tgl','undangan')]+[d['amount']]+extra,ensure_ascii=False))
    if info['code']=='BII':
        # Before CV selection, sorted(x) also included sid. Recognize those
        # existing records without changing the format written by this version.
        x['fid_legacy']=_hash(json.dumps([_normalize(x[k]) for k in ('lokasi','nama','pemohon','sid','tgl','undangan')]+[d['amount']],ensure_ascii=False))
    x['cv']=info['code']
    return x

def buat(d,root,render,call=None):
    """Siapkan dokumen dahulu. Terbitkan hanya setelah nomor yang sama terkonfirmasi."""
    call=call or request
    x=metadata(d)
    root.mkdir(exist_ok=True,parents=True)
    for attempt in range(3):
        p=call('plan',x)
        nomor=p['nomor']
        with tempfile.TemporaryDirectory(dir=root,prefix='.proses-') as td:
            stage=Path(td)
            r=render({**d,'nomor':nomor},stage)
            folder=stage/r['folder']
            if '1.pdf' not in r['files'] or not (folder/'1.pdf').is_file():
                raise ValueError('Ekspor PDF surat gagal. Periksa Word atau LibreOffice. Tidak ada baris baru.')
            for j in range(2):
                try:
                    done=call('commit',x,nomor)
                    break
                except ConnectionError:
                    if j:raise ValueError('Status pencatatan belum pasti. Ulangi dengan data SPK yang sama agar nomor diperiksa kembali. Jangan mencatat manual.')
            if done.get('retry') or done.get('nomor')!=nomor:continue
            dest=root/r['folder']
            try:folder.rename(dest)
            except OSError:raise ValueError('Nomor '+nomor+' sudah tercatat. Periksa folder Hasil kemudian ulangi dengan data yang sama.') from None
            r['folder_path']=str(dest.resolve())
            r['register']={'row':done['row'],'nomor':nomor,'existing':bool(p.get('existing') or done.get('existing'))}
            return r
    raise ValueError('Nomor berubah beberapa kali. Silakan ulangi dengan data yang sama.')
