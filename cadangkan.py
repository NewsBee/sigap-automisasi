"""Cadangkan MySQL dan arsip terstruktur. Jalankan saat tidak ada penyuntingan."""
from datetime import datetime
import os
import shutil
import sys
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZIP_STORED,ZIP_DEFLATED

from bii.mysql_local import connect
from bii.storage import digest,Storage
from bii.settings import DATA


def backup(engine,root,destination,*,dump=None):
    url=engine.url
    name=datetime.now().strftime('BII-%Y%m%d-%H%M%S.zip')
    destination.mkdir(parents=True,exist_ok=True)
    store=Storage(engine,root,{})
    with TemporaryDirectory(dir=destination) as temp:
        sql=Path(temp)/'bii.sql'
        path=Path(temp)/name
        if dump is not None:
            with sql.open('xb') as out:
                shutil.copyfileobj(dump,out)
            with sql.open('rb') as src:
                src.seek(max(0,sql.stat().st_size-512))
                if b'-- Dump completed on ' not in src.read():
                    raise ValueError('Dump MySQL tidak lengkap. Cadangan dibatalkan.')
        else:
            runtime=Path(os.environ.get('BII_MYSQL_HOME',Path(os.getenv('LOCALAPPDATA','.'))/'BII-Dokumen'/'mysql-runtime-8.4'))
            tool=str(runtime/'bin'/'mysqldump.exe') if os.name=='nt' else 'mysqldump'
            cmd=[tool,'--no-defaults','--single-transaction','--no-tablespaces',
                 '--set-gtid-purged=OFF','--skip-triggers','--column-statistics=0','--skip-lock-tables',
                 '--default-character-set=utf8mb4','--result-file='+str(sql),'--protocol=TCP',
                 '--host='+url.host,'--port='+str(url.port or 3306),'--user='+url.username,url.database]
            subprocess.run(cmd,env={**os.environ,'MYSQL_PWD':url.password},check=True,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        with ZipFile(path,'w',allowZip64=True) as archive,engine.connect() as con:
            archive.write(sql,'bii.sql',compress_type=ZIP_DEFLATED)
            for rel,sha in con.exec_driver_sql('SELECT path,sha256 FROM documents'):
                source=store.safe(rel)
                if digest(source)!=sha:raise ValueError('Isi berkas arsip telah berubah. '+rel)
                archive.write(source,'storage/'+rel,compress_type=ZIP_STORED)
            for rel, in con.exec_driver_sql('SELECT path FROM projects'):
                file=store.safe(rel+'/01-spk/Identitas.json')
                archive.write(file,'storage/'+file.relative_to(store.root).as_posix())
            if (root/'Inventaris.csv').exists():archive.write(root/'Inventaris.csv','storage/Inventaris.csv')
            if dump is not None:
                for name_dir in ('Hasil','Gabungan'):
                    for src in (root.parent/name_dir).rglob('*'):
                        if src.is_file() and src.resolve()==src and not src.name.startswith('.'):
                            archive.write(src,src.relative_to(root.parent).as_posix())
        with ZipFile(path) as archive:
            if archive.testzip():raise ValueError('Arsip cadangan rusak.')
        if (destination/name).exists():raise FileExistsError(name)
        path.rename(destination/name)
    return destination/name


if __name__=='__main__':
    engine=connect()
    try:print(backup(engine,DATA/'storage',DATA/'cadangan',dump=sys.stdin.buffer if '--stdin' in sys.argv else None))
    finally:engine.dispose()
