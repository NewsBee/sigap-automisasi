"""MySQL privat untuk aplikasi Windows. Tidak memakai layanan XAMPP atau proyek lain."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time

from sqlalchemy import URL, create_engine

from sinkron import _vault


def local_engine(home=None):
    if os.name!='nt':
        raise RuntimeError('Gunakan BII_DATABASE_URL untuk server MySQL terpisah.')
    base=Path(os.environ['LOCALAPPDATA'])/'BII-Dokumen'
    runtime=Path(os.environ.get('BII_MYSQL_HOME',base/'mysql-runtime-8.4'))
    exe=runtime/'bin'/'mysqld.exe'
    if not exe.is_file():
        raise RuntimeError('MySQL 8.4 belum ditemukan. Atur BII_MYSQL_HOME ke folder instalasi MySQL.')
    root=Path(home or base/'mysql-bii').resolve()
    root.mkdir(parents=True,exist_ok=True)
    data=root/'data'
    cfg=root/'koneksi.dat'
    init=root/'siapkan.sql'
    log=root/'mysql.log'
    if not cfg.exists():
        if data.exists():raise RuntimeError('Pengaturan MySQL BII hilang. Jangan inisialisasi ulang folder data.')
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port=s.getsockname()[1]
        settings=dict(port=port,root=secrets.token_hex(32),password=secrets.token_hex(32))
        with cfg.open('xb') as f:f.write(_vault(json.dumps(settings).encode(),True))
    settings=json.loads(_vault(cfg.read_bytes(),False))
    port=settings['port']
    args=[str(exe),'--no-defaults','--basedir='+str(runtime),'--datadir='+str(data),
          '--log-error='+str(log),'--bind-address=127.0.0.1','--port='+str(port),
          '--mysqlx=OFF','--skip-log-bin','--innodb-buffer-pool-size=64M',
          '--innodb-redo-log-capacity=32M','--max-connections=30','--max-allowed-packet=64M',
          '--secure-file-priv=NULL','--local-infile=0','--character-set-server=utf8mb4']
    opts=dict(cwd=root,creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def url(user,pw,db=None):
        return URL.create('mysql+pymysql',username=user,password=pw,host='127.0.0.1',
                          port=port,database=db,query={'charset':'utf8mb4'})
    if not data.exists():
        # --initialize creates a random temporary root password. The init file sets
        # the private account password before a normal server is ever started.
        init.write_text("ALTER USER 'root'@'localhost' IDENTIFIED BY '"+settings['root']+"';\n",encoding='ascii')
        try:
            if subprocess.run(args+['--initialize','--init-file='+str(init)],**opts,timeout=180).returncode:
                raise RuntimeError('Inisialisasi MySQL gagal. Periksa '+str(log))
        finally:init.unlink(missing_ok=True)
    with socket.socket() as s:
        s.settimeout(.3)
        listening=s.connect_ex(('127.0.0.1',port))==0
    if not listening:
        proc=subprocess.Popen(args,**opts)
        for _ in range(120):
            if proc.poll() is not None:raise RuntimeError('MySQL BII gagal dimulai. Periksa '+str(log))
            with socket.socket() as s:
                s.settimeout(.25)
                if s.connect_ex(('127.0.0.1',port))==0:break
            time.sleep(.15)
        else:raise RuntimeError('MySQL BII belum siap. Periksa '+str(log))
    admin=create_engine(url('root',settings['root']),hide_parameters=True)
    try:
        with admin.connect() as con:
            actual=Path(con.exec_driver_sql('SELECT @@datadir').scalar_one()).resolve()
            if actual!=data:raise RuntimeError('Port dipakai oleh server lain. Tidak ada data yang diubah.')
            con.exec_driver_sql('CREATE DATABASE IF NOT EXISTS bii_dokumen CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs')
            con.exec_driver_sql("CREATE USER IF NOT EXISTS 'bii_app'@'127.0.0.1' IDENTIFIED BY %s",(settings['password'],))
            con.exec_driver_sql("GRANT SELECT,INSERT,UPDATE,DELETE,CREATE,ALTER,INDEX,REFERENCES ON bii_dokumen.* TO 'bii_app'@'127.0.0.1'")
    finally:admin.dispose()
    return create_engine(url('bii_app',settings['password'],'bii_dokumen'),pool_pre_ping=True,
                         pool_size=4,max_overflow=8,hide_parameters=True)


def connect():
    if os.environ.get('BII_DATABASE_URL'):
        return create_engine(os.environ['BII_DATABASE_URL'],pool_pre_ping=True,hide_parameters=True)
    if os.environ.get('BII_DB_PASSWORD_FILE'):
        from .settings import secret
        url=URL.create('mysql+pymysql',username='bii_app',password=secret('BII_DB_PASSWORD_FILE'),
                       host=os.getenv('BII_DB_HOST','db'),database='bii_dokumen',query={'charset':'utf8mb4'})
        return create_engine(url,pool_pre_ping=True,pool_recycle=1800,hide_parameters=True)
    return local_engine()
