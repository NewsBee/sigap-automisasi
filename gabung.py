from pathlib import Path
from pypdf import PdfReader, PdfWriter

def gabung(pekerjaan,surat,boq,keluaran,attachments=None):
    w=PdfWriter()
    counts=[]
    embedded={}
    for path,label in [(pekerjaan,'Pekerjaan'),(surat,'Surat penawaran'),(boq,'BOQ')]:
        r=PdfReader(str(path))
        if r.is_encrypted and not r.decrypt(''):raise ValueError('PDF terkunci: '+label)
        if not len(r.pages):raise ValueError('PDF kosong: '+label)
        n=len(w.pages)
        for p in r.pages:w.add_page(p)
        for name,blobs in r.attachments.items():
            if blobs:embedded[name]=blobs[0]
        w.add_outline_item(label,n)
        counts.append(len(r.pages))
    if attachments:embedded.update(attachments)
    for name,blob in embedded.items():w.add_attachment(name,blob)
    with open(keluaran,'wb') as f:w.write(f)
    if len(PdfReader(str(keluaran)).pages)!=sum(counts):raise ValueError('Hasil tidak lengkap')
    return counts
