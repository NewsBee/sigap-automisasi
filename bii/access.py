"""Hak akses aplikasi lokal. Setiap permintaan mengambil ulang peran dari MySQL."""
from collections import deque
from contextvars import ContextVar
from datetime import datetime
from http.cookies import SimpleCookie, CookieError
import json
import re
import secrets
from threading import RLock
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from sqlalchemy import text
from .database import encode
from .storage import source_key
from dokumen import clean,perusahaan

ROLES=('super','admin','designer','viewer')
CVS=('BII','AA')
current=ContextVar('account',default=None)
namespace=ContextVar('workspace',default='')
hasher=PasswordHasher()
guard=RLock()


def require(condition):
    if not condition:raise PermissionError('Akun Anda tidak memiliki akses untuk tindakan ini.')


def password(value):
    if not isinstance(value,str) or not 12<=len(value)<=256 or not value.strip():
        raise ValueError('Gunakan kata sandi sepanjang 12–256 karakter.')
    return hasher.hash(value)


def verify(stored,value):
    try:return isinstance(value,str) and len(value)<=256 and hasher.verify(stored,value)
    except (VerificationError,InvalidHashError):return False


def audit(con,action,detail='',cv=None,sid=None,actor=None):
    uid=actor or (current.get() or {}).get('id')
    if not uid:return
    con.execute(text('''INSERT INTO activity(user_id,action,detail,cv,spk_id,created_at)
       VALUES (:uid,:action,:detail,:cv,:sid,:dt)'''),dict(uid=uid,action=action,detail=clean(detail)[:500],
                    cv=cv,sid=sid,dt=datetime.now()))


def account(con,uid):
    r=con.execute(text('''SELECT id,username,full_name,role,companies,generation FROM users
         WHERE id=:id AND enabled=1'''),dict(id=uid)).mappings().first()
    if not r:return
    assigned=[]
    if r['role']=='designer':
        assigned=list(con.execute(text('''SELECT p.spk_id FROM assignments a JOIN projects p ON a.project_id=p.id
            WHERE a.user_id=:id'''),dict(id=uid)).scalars())
    return dict(id=r['id'],username=r['username'],name=r['full_name'],role=r['role'],cvs=json.loads(r['companies']),
                assigned=assigned,generation=r['generation'])


def permitted(user,row):
    return row['cv'] in user['cvs'] and (user['role']!='designer' or row['id'] in user['assigned'])


def project(con,user,sid):
    row=con.execute(text('SELECT id,cv FROM spk WHERE id=:sid'),dict(sid=int(sid))).mappings().first()
    require(row and permitted(user,row))
    return row['cv']


def folder_allowed(con,user,prefix,folder):
    if user['role']=='super':return True
    cv=con.execute(text('SELECT cv FROM batches WHERE source_key=:k'),dict(k=source_key(prefix,folder))).scalar()
    return user['role']!='designer' and cv in user['cvs']


def authorize(engine,user,route,d):
    role=user['role']
    project_cv=None
    if route.startswith('/pekerjaan/') and route!='/pekerjaan/list' or 'project' in d:
        with engine.connect() as con:project_cv=project(con,user,d.get('project'))
    if route in ('/dashboard','/pekerjaan/list','/pekerjaan/detail','/akun/sandi','/logout'):return
    if route in ('/spk/list','/spk/bii','/spk/import','/spk/preview'):
        require(role!='designer' and ('BII' if route=='/spk/bii' else perusahaan(d.get('cv'))['code']) in user['cvs'])
        if route in ('/spk/list','/spk/bii'):return
    if route=='/riwayat' and role!='designer':return
    if role=='super':return
    if role=='designer':
        require(route in ('/pekerjaan/cad','/pekerjaan/desain','/upload/pdf','/upload/dwg','/upload/dxf',
                          '/upload/jpg','/upload/jpeg','/upload/png'))
        return
    require(role=='admin')
    if route.startswith('/upload/'):return
    require(route in ('/spk/import','/spk/preview','/pekerjaan/buka','/pekerjaan/cad','/pekerjaan/desain',
        '/pekerjaan/gabung','/pekerjaan/ambil','/pekerjaan/input','/pekerjaan/validasi','/pekerjaan/setujui',
        '/riwayat','/revisi/buka','/status','/read','/review','/make','/rab/template',
        '/rab/catalog','/rab/new','/rab/measure','/rab/calculate','/rab/save','/rab/draft','/paket/preview',
        '/paket/save','/paket/draft','/paket/ready','/validasi'))
    if route=='/revisi/buka':
        with engine.connect() as con:require(folder_allowed(con,user,d.get('prefix'),d.get('folder')))
    if route in ('/make','/rab/save','/rab/draft','/paket/save','/paket/draft','/paket/preview','/validasi'):
        values=d.get('draft') if route.startswith('/rab/') or route=='/validasi' and 'draft' in d else d
        cv=perusahaan(values.get('cv') or project_cv)['code']
        require(cv in user['cvs'] and (not project_cv or cv==project_cv))


def save_user(con,d,first=False):
    uid=int(d.get('id') or 0)
    username=clean(d.get('username')).lower()
    name=clean(d.get('name'))
    if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{2,59}',username) or not 1<=len(name)<=120:
        raise ValueError('Isi nama dan username 3–60 karakter dengan huruf, angka, titik, garis bawah atau tanda hubung.')
    role='super' if first else d.get('role')
    if role not in ROLES:raise ValueError('Pilih peran pengguna.')
    cvs=list(CVS) if role=='super' else [x for x in CVS if x in d.get('cvs',[])]
    if not cvs:raise ValueError('Pilih setidaknya satu CV.')
    enabled=first or d.get('enabled') is True
    if first:uid=0
    if uid and uid==current.get()['id'] and (role!='super' or not enabled):
        raise ValueError('Anda tidak dapat mencabut akses Super Admin sendiri.')
    if con.execute(text('SELECT id FROM users WHERE username=:u AND id<>:id'),dict(u=username,id=uid)).first():
        raise ValueError('Username sudah digunakan.')
    params=dict(name=name,username=username,role=role,cvs=encode(cvs),enabled=enabled,id=uid,
                pw=password(d.get('password')) if not uid or d.get('password') else None,dt=datetime.now())
    if uid:
        result=con.execute(text('''UPDATE users SET username=:username,full_name=:name,role=:role,companies=:cvs,
            enabled=:enabled,password_hash=COALESCE(:pw,password_hash),generation=generation+1 WHERE id=:id'''),params)
        if not result.rowcount:raise ValueError('Pengguna tidak ditemukan.')
        con.execute(text('DELETE FROM assignments WHERE user_id=:id'),params)
    else:
        uid=con.execute(text('''INSERT INTO users(username,full_name,role,companies,enabled,password_hash,created_at)
          VALUES (:username,:name,:role,:cvs,:enabled,:pw,:dt)'''),params).lastrowid
    if role=='designer':
        for sid in set(map(int,d.get('assigned',[]))):
            pid=con.execute(text('''SELECT p.id FROM projects p JOIN spk s ON s.id=p.spk_id
                WHERE s.id=:sid AND s.cv IN :cvs'''),dict(sid=sid,cvs=tuple(cvs))).scalar()
            if not pid:raise ValueError('Periksa penugasan dan akses CV.')
            con.execute(text('INSERT INTO assignments VALUES (:pid,:uid)'),dict(pid=pid,uid=uid))
    audit(con,'Akun dibuat' if not d.get('id') or first else 'Akun diubah',
          username+' · '+role+('' if enabled else ' · Nonaktif'),actor=uid if first else None)
    return uid


def manage(engine,route,user,d):
    with engine.begin() as con:
        if route=='/akun/sandi':
            old=con.execute(text('SELECT password_hash FROM users WHERE id=:u FOR UPDATE'),dict(u=user['id'])).scalar_one()
            if not verify(old,d.get('previous')):raise ValueError('Kata sandi lama tidak sesuai.')
            con.execute(text('UPDATE users SET password_hash=:pw,generation=generation+1 WHERE id=:u'),
                        dict(u=user['id'],pw=password(d.get('password'))))
            audit(con,'Kata sandi diubah')
            return dict(ok=True)
        require(user['role']=='super')
        if route=='/akun/simpan':
            return dict(id=save_user(con,d))
        require(route=='/akun/list')
        users={uid:dict(id=uid,username=u,name=n,role=r,cvs=json.loads(c),enabled=bool(e),login=str(dt or ''),assigned=[])
               for uid,u,n,r,c,e,dt in con.execute(text('''SELECT id,username,full_name,role,companies,enabled,last_login
                    FROM users ORDER BY full_name'''))}
        for uid,sid in con.execute(text('SELECT a.user_id,p.spk_id FROM assignments a JOIN projects p ON p.id=a.project_id')):
            users[uid]['assigned'].append(sid)
        options=[dict(id=i,cv=cv,label=num+' · '+loc) for i,cv,num,loc in con.execute(
            text('SELECT id,cv,number,location FROM spk ORDER BY issued DESC,id DESC'))]
        logs=[dict(name=n,action=a,detail=d,date=str(t)) for n,a,d,t in con.execute(text('''SELECT u.full_name,
              a.action,a.detail,a.created_at FROM activity a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 80'''))]
        return dict(users=list(users.values()),options=options,logs=logs)


class Sessions:
    def __init__(self,engine):
        self.engine=engine
        self.cookie='bii_'+secrets.token_hex(6)
        self.sessions={}
        self.failures=deque()
        self.setup=secrets.token_urlsafe(15) if self.empty() else None
        self.dummy=hasher.hash(secrets.token_hex(16))

    def empty(self):
        with self.engine.connect() as con:return not con.execute(text('SELECT id FROM users LIMIT 1')).first()

    @staticmethod
    def expired(item, now):
        return now-item['last']>3600 or now-item['start']>43200

    def active_tokens(self):
        with guard:
            now=time.monotonic()
            self.sessions={k:v for k,v in self.sessions.items() if not self.expired(v,now)}
            return {v['token'] for v in self.sessions.values()}

    def resolve(self,header,*,touch=True):
        cookies=SimpleCookie()
        try:cookies.load(header or '')
        except CookieError:return None
        if self.cookie not in cookies:return None
        key=cookies[self.cookie].value
        with guard:
            item=self.sessions.get(key)
            now=time.monotonic()
            if not item or self.expired(item,now):
                self.sessions.pop(key,None)
                return None
            with self.engine.connect() as con:user=account(con,item['uid'])
            if not user or user['generation']!=item['generation']:
                self.sessions.pop(key,None)
                return None
            if touch:item['last']=now
            return dict(user=user,key=key,token=item['token'],workbooks=item['workbooks'])

    def login(self,d):
        with guard,self.engine.begin() as con:
            now=time.monotonic()
            while self.failures and self.failures[0]<now-60:self.failures.popleft()
            if len(self.failures)>=8:raise ValueError('Terlalu banyak percobaan. Coba lagi dalam satu menit.')
            self.failures.append(now)
            if self.setup:
                con.execute(text("SELECT code FROM companies WHERE code='BII' FOR UPDATE"))
                if con.execute(text('SELECT id FROM users LIMIT 1 FOR UPDATE')).first():
                    self.setup=None
                    raise ValueError('Akun pertama sudah dibuat. Muat ulang halaman.')
                if not secrets.compare_digest(str(d.get('setup','')).encode(),self.setup.encode()):
                    raise ValueError('Periksa kode penyiapan di terminal BII.')
                uid=save_user(con,d,True)
            else:
                record=con.execute(text('SELECT id,password_hash,enabled FROM users WHERE username=:u'),
                                   dict(u=clean(d.get('username')).lower()[:60])).first()
                if not verify(record[1] if record else self.dummy,d.get('password')) or not record or not record[2]:
                    raise ValueError('Username atau kata sandi tidak sesuai, atau akun nonaktif.')
                uid=record[0]
            user=account(con,uid)
            con.execute(text('UPDATE users SET last_login=NOW() WHERE id=:uid'),dict(uid=uid))
            audit(con,'Masuk aplikasi',actor=uid)
            self.setup=None
            self.failures.pop()
            key=secrets.token_hex(32)
            self.sessions[key]=dict(token=secrets.token_hex(24),uid=uid,generation=user['generation'],start=now,last=now,workbooks={})
            return key

    def logout(self,session):
        with guard:self.sessions.pop(session['key'],None)
