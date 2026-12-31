"""Buat direktori privat untuk Docker. Tidak menyalin konfigurasi atau data desktop."""
from argparse import ArgumentParser
from base64 import urlsafe_b64encode
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED


def write_secret(path, value):
    if path.exists():
        if not path.is_file() or not path.stat().st_size:
            raise ValueError('Periksa berkas rahasia '+path.name)
        return
    with path.open('x', encoding='ascii') as f:
        f.write(value)
    # Compose memasang hanya berkas yang dipilih. Folder induk privat di host.
    if os.name=='posix':
        path.chmod(0o444)


def demo_template(path, company):
    """DOCX minimal untuk simulasi, tanpa kop dan identitas penandatangan kantor."""
    rows=['SIMULASI - '+company, '{{No_Surat_Penawaran}}','{{Nama_Pekerjaan}}','{{Lokasi}}',
          '{{No_SPK}}','{{Tanggal_SPK}}','{{Tanggal_Undangan}}',
          'sebesar Rp','{{Harga_Penawaran}}','{{Terbilang_Penawaran}}']
    body=''.join('<w:p><w:r><w:t>'+value+'</w:t></w:r></w:p>' for value in rows)
    with ZipFile(path,'x',compression=ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
         <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
         <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
        </Types>''')
        z.writestr('_rels/.rels','''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
         <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
        </Relationships>''')
        z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'</w:body></w:document>')


def prepare(directory, demo=False):
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    private=directory/'secrets'
    private.mkdir(mode=0o700,exist_ok=True)
    if os.name=='posix':
        directory.chmod(0o700)
        private.chmod(0o700)
    keys=[private/name for name in ('mysql_app','mysql_root','vault')]
    if any(p.exists() for p in keys) and not all(p.exists() for p in keys):
        raise ValueError('Kunci server tidak lengkap. Pulihkan dari cadangan privat.')
    for name in ('mysql_app','mysql_root'):
        write_secret(private/name,secrets.token_hex(32))
    write_secret(private/'vault',urlsafe_b64encode(secrets.token_bytes(32)).decode('ascii'))
    config=directory/'config'
    config.mkdir(exist_ok=True)
    (config/'fonts').mkdir(exist_ok=True)
    if os.name=='posix':
        config.chmod(0o755)
        (config/'fonts').chmod(0o755)
    if not demo:
        return
    if any(p.name!='fonts' for p in config.iterdir()):
        raise ValueError('Folder konfigurasi sudah berisi data. Simulasi tidak menimpa berkas yang ada.')
    from openpyxl import Workbook
    from contoh import demo as example
    from koreksi import build_catalog
    from dokumen import perusahaan
    with TemporaryDirectory() as tmp:
        source=Path(tmp)/'Simulasi.xlsx'
        wb=Workbook()
        for row in example():
            wb.active.append(row)
        wb.save(source)
        wb.close()
        catalog=build_catalog(source)
    if not catalog['entries']:
        raise ValueError('Katalog uji kosong.')
    (config/'harga_rab_oktober.json').write_text(json.dumps(catalog),encoding='utf8')
    (config/'spk_bii.csv').write_text('Nomor SPK;Tanggal SPK;Pekerjaan;Lokasi\n001/SPK-UJI/XI/2026;18-11-2026;Perbaikan Pipa Bocor PVC Ø 50 MM;Jl. Uji No. 1\n',encoding='utf8')
    for code in ('AA','BII'):
        demo_template(config/('Surat-'+code+'.docx'),perusahaan(code)['nama'])
    (config/'bii.local.json').write_text(json.dumps(dict(director_BII='SIMULASI BII',director_AA='SIMULASI AA')),encoding='utf8')
    if os.name=='posix':
        for file in config.iterdir():
            if file.is_file():file.chmod(0o644)


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--demo',action='store_true',help='Buat contoh SPK, harga dan surat untuk database uji baru.')
    prepare(Path(__file__).resolve().parent/'server-local',parser.parse_args().demo)
    print('Direktori server-local siap. Simpan kunci secara privat dan jangan mengunggahnya ke Git.')
