import json
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from dokumen import COMPANIES


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False)


def migrate(engine):
    cfg=Config()
    cfg.set_main_option('script_location',str(Path(__file__).parent/'migrations'))
    with engine.begin() as con:
        if con.dialect.name!='mysql':raise ValueError('Koneksi harus menggunakan MySQL.')
        cfg.attributes['connection']=con
        command.upgrade(cfg,'head')
        for code,cv in COMPANIES.items():
            con.execute(text('INSERT IGNORE INTO companies (code,name) VALUES (:code,:name)'),dict(code=code,name=cv['nama']))


class Prices:
    def __init__(self,engine,seed):
        self.engine=engine
        with engine.begin() as con:
            if not con.execute(text('SELECT id FROM price_books WHERE id=1')).first():
                book=seed()
                con.execute(text('INSERT INTO price_books VALUES (1,:version,:source,:sheets)'),
                            dict(version=book['version'],source=book['source'],sheets=encode(book['sheets'])))
                self.record(con,book['entries'],book['version'])

    @staticmethod
    def record(con,items,version):
        rows=[dict(id=i['id'],pos=n,price=i['price'],unit=i['unit'],details=encode(i),
                   version=version,now=datetime.now()) for n,i in enumerate(items)]
        if not rows:return
        con.execute(text('''INSERT INTO price_items (id,position_no,price,unit,details)
                        VALUES (:id,:pos,:price,:unit,:details)'''),rows)
        con.execute(text('''INSERT INTO price_versions (item_id,book_version,changed_at,price,unit)
                         VALUES (:id,:version,:now,:price,:unit)'''),rows)

    def read(self):
        with self.engine.connect() as con:
            v,source,sheets=con.execute(text('SELECT version,source,sheets FROM price_books WHERE id=1')).one()
            entries=[json.loads(row[0]) for row in con.execute(text('SELECT details FROM price_items ORDER BY position_no'))]
            return dict(version=v,source=source,sheets=json.loads(sheets),entries=entries)

    def save(self,previous,book,item_id):
        with self.engine.begin() as con:
            from .access import audit
            if con.execute(text('SELECT version FROM price_books WHERE id=1 FOR UPDATE')).scalar_one()!=previous:
                raise ValueError('Master Harga sudah berubah. Muat ulang sebelum menyimpan.')
            item=next(i for i in book['entries'] if i['id']==item_id)
            audit(con,'Master Harga',item['display']+' · Rp'+str(item['price'])+' / '+item['unit'])
            args=dict(id=item_id,version=book['version'],unit=item['unit'],price=item['price'],
                      details=encode(item),now=datetime.now(),pos=len(book['entries'])-1)
            con.execute(text('''INSERT INTO price_items (id,position_no,price,unit,details)
                VALUES (:id,:pos,:price,:unit,:details) ON DUPLICATE KEY UPDATE
                price=:price,unit=:unit,details=:details'''),args)
            con.execute(text('''INSERT INTO price_versions (item_id,book_version,changed_at,price,unit)
                VALUES (:id,:version,:now,:price,:unit)'''),args)
            con.execute(text('UPDATE price_books SET version=:version WHERE id=1'),args)
