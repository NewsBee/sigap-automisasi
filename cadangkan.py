"""Cadangkan MySQL dan arsip terstruktur. Jalankan saat tidak ada penyuntingan."""
from datetime import datetime
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZIP_STORED,ZIP_DEFLATED

from bii.mysql_local import connect
from bii.storage import digest,Storage
from dokumen import BASE


def backup(engine,root,destination):
    runtime=Path(os.environ.get('BII_MYSQL_HOME',Path(os.environ['LOCALAPPDATA'])/'BII-Dokumen'/'mysql-runtime-8.4'))
    url=engine.url
    name=datetime.now().strftime('BII-%Y%m%d-%H%M%S.zip')
    destination.mkdir(parents=True,exist_ok=True)
    store=Storage(engine,root,{})
    with TemporaryDirectory(dir=destination) as temp:
        sql=Path(temp)/'bii.sql'
        path=Path(temp)/name
        cmd=[str(runtime/'bin'/'mysqldump.exe'),'--no-defaults','--single-transaction','--no-tablespaces',
             '--set-gtid-purged=OFF','--skip-triggers','--column-statistics=0','--skip-lock-tables',
             '--default-character-set=utf8mb4','--result-file='+str(sql),'--protocol=TCP',
             '--host='+url.host,'--port='+str(url.port or 3306),'--user='+url.username,url.database]
        subprocess.run(cmd,env={**os.environ,'MYSQL_PWD':url.password},check=True,creationflags=subprocess.CREATE_NO_WINDOW)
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
        with ZipFile(path) as archive:
            if archive.testzip():raise ValueError('Arsip cadangan rusak.')
        path.rename(destination/name)
    return destination/name


if __name__=='__main__':
    engine=connect()
    try:print(backup(engine,BASE/'storage',BASE/'cadangan'))
    finally:engine.dispose()
