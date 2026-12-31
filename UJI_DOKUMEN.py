"""Uji ekspor dua CV dengan LibreOffice tanpa menyimpan ke arsip atau register."""
from argparse import ArgumentParser
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

import app
from dokumen import AUTOINPUT_NAME, baca_pdf, ekspor, perusahaan


def positions(page, labels):
    """Koordinat awal teks pada halaman dalam point PDF."""
    found={}
    def visit(value,cm,tm,font,size):
        value=''.join(value.casefold().split())
        for key,label in labels.items():
            if label and ''.join(label.casefold().split()) in value:
                x,y=tm[4:6]
                found[key]=(cm[0]*x+cm[2]*y+cm[4],cm[1]*x+cm[3]*y+cm[5])
    page.extract_text(visitor_text=visit)
    return found


def check(root,cv,*,save=None,reference=None,desktop=False):
    name='0'*32+'.pdf'
    job=root/name
    canvas=Canvas(str(job))
    canvas.drawString(40,700,'Dokumentasi simulasi - Jl. Uji No. 1')
    canvas.save()
    params=dict(mode='contoh',tab='ok',action='create',cv=cv,job=name,
                spk='001/SPK-UJI/XI/2026',nama='Perbaikan Pipa Bocor PVC Ø 50 MM',
                lokasi='Jl. Uji No. 1',tgl='2026-11-18',undangan='2026-11-19',
                nomor='117/'+perusahaan(cv)['prefix']+'/11/2026',amount=552553)
    with patch.object(app,'TMP',root),patch.object(app,'ekspor',lambda path:ekspor(path,libreoffice=not desktop)),\
            patch.object(app.sinkron,'request',side_effect=AssertionError('Akses register saat uji')):
        result=app.render_documents(params,root)
    out=root/result['folder']
    assert (out/'1.pdf').is_file(),result['notice']
    letter=PdfReader(out/'1.pdf')
    text=''.join(''.join(page.extract_text().split()) for page in letter.pages)
    assert params['spk'] in text and params['nomor'] in text and '552.553' in text and '{{' not in text
    assert len(letter.pages)==1, 'Surat '+cv+' melebihi satu halaman'
    assert baca_pdf(out/'BOQ.pdf')['amount']==params['amount']
    merged=PdfReader(out/result['combined'])
    assert len(merged.pages)==sum(result['counts'])
    attached=json.loads(merged.attachments[AUTOINPUT_NAME][0])
    assert attached['meta']['spk']==params['spk'] and int(attached['meta']['amount_boq'])==params['amount']
    if save:
        for source,title in [('1.pdf','Surat'),('BOQ.pdf','BOQ'),(result['combined'],'Gabungan')]:
            shutil.copyfile(out/source,save/(title+'-'+cv+'.pdf'))
    labels={'nomor':params['nomor'],'SPK':params['spk'],'jabatan':'Direktur','penanda tangan':perusahaan(cv)['direktur']}
    current=positions(letter.pages[0],labels)
    print(cv,'posisi teks', {key:tuple(round(v,1) for v in pair) for key,pair in current.items()})
    if reference:
        baseline=PdfReader(reference/('Surat-'+cv+'.pdf'))
        assert len(baseline.pages)==1
        previous=positions(baseline.pages[0],labels)
        for key in labels:
            if key not in previous or key not in current:
                print(cv,key,'tidak terbaca sebagai satu teks. Periksa visual.')
                continue
            delta=max(abs(a-b) for a,b in zip(current[key],previous[key]))
            assert delta<=6, f'{cv} posisi {key} bergeser {delta:.1f} point. Periksa cetakan.'
        assert baca_pdf(reference/('BOQ-'+cv+'.pdf'))['amount']==params['amount']
        prior=PdfReader(reference/('Gabungan-'+cv+'.pdf'))
        assert len(merged.pages)==len(prior.pages)
        assert json.loads(prior.attachments[AUTOINPUT_NAME][0])==attached
    print('OK',cv,'desktop' if desktop else 'LibreOffice','1 halaman surat, nilai BOQ, nomor SPK dan lampiran PDF gabungan')


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--simpan',type=Path,help='Folder baru untuk PDF pembanding')
    parser.add_argument('--bandingkan',type=Path,help='Folder berisi hasil uji acuan')
    parser.add_argument('--desktop',action='store_true',help='Gunakan ekspor standar desktop Windows')
    args=parser.parse_args()
    if args.simpan:args.simpan.mkdir(parents=True,exist_ok=False)
    for code in ('BII','AA'):
        with TemporaryDirectory() as tmp:
            check(Path(tmp),code,save=args.simpan,reference=args.bandingkan,desktop=args.desktop)
