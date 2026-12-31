from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth,registerFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import simpleSplit
from pathlib import Path
import os
from decimal import Decimal, ROUND_HALF_UP
from dokumen import perusahaan, angka, idr
reg,bold='Helvetica','Helvetica-Bold'
fonts=Path(os.environ.get('BII_FONT_DIR',Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'))
for root,regular,strong in [(fonts,'ARIALN.TTF','ARIALNB.TTF'),
        (Path('/usr/share/fonts/truetype/liberation'),'LiberationSansNarrow-Regular.ttf','LiberationSansNarrow-Bold.ttf'),
        (Path('/usr/share/fonts/truetype/liberation2'),'LiberationSans-Regular.ttf','LiberationSans-Bold.ttf')]:
    if (root/regular).is_file() and (root/strong).is_file():
        registerFont(TTFont('AN',str(root/regular)))
        registerFont(TTFont('ANB',str(root/strong)))
        reg,bold='AN','ANB'
        break

def print_rows(data):
    """Explain accumulated cent rounding only when all source amounts reconcile."""
    rows=data['rows']
    details=[r for r in data.get('raw_rows',[]) if r]
    if not details or len(details)!=sum(r[0]=='item' for r in rows):return rows
    cents=Decimal('0.01')
    printed=sum(angka(r[6]) for r in rows if r[0]=='item')
    exact=sum(Decimal(r['jumlah']) for r in details).quantize(cents,rounding=ROUND_HALF_UP)
    delta=exact-printed
    if abs(delta)<=cents:return rows
    for i,row in enumerate(rows):
        if row[0]=='total' and 'KESELURUHAN' in row[2].upper() and angka(row[6])==exact:
            # Preserve the tax base and final total. Never reconcile a missing line
            # or an inconsistent source formula as a display-only difference.
            if any(abs(Decimal(r['volume'])*Decimal(r['harga'])-Decimal(r['jumlah']))>cents for r in details):
                return rows
            return rows[:i]+[
                ['total','',row[2]+' (jumlah baris tercetak)','','','',idr(printed)],
                ['total','','Selisih pembulatan rincian','','','',idr(delta)],
                ['total','','Jumlah sebelum pajak (dari nilai asli)','','','',row[6]],
            ]+rows[i+1:]
    return rows

def cetak(data,path):
    c=canvas.Canvas(str(path),pagesize=(612,792))
    c.setTitle('BOQ | '+data['nama'])
    xs=[18,54,347,389,432,514,592]
    def txt(x,y,s,w,style=reg,size=9,align='left'):
        f=min(size,w*size/max(1,stringWidth(s,style,size)))
        if f<5:raise ValueError('Teks terlalu panjang untuk BOQ: '+s[:48])
        c.setFont(style,f)
        if align=='center':c.drawCentredString(x+w/2,y,s)
        elif align=='right':c.drawRightString(x+w,y,s)
        else:c.drawString(x,y,s)
    def borders(y,h,cols,box=False,thick=.45):
        c.setLineWidth(thick)
        for x in cols:c.line(x,y,x,y-h)
        if box:
            for t in (y,y-h):c.line(cols[0],t,cols[-1],t)
    def header():
        y=728
        for label,s in [('PEKERJAAN',data['nama']),('LOKASI',data['lokasi'])]:
            txt(20,y,label,80);txt(105,y,':',12)
            for line in simpleSplit(s,reg,9,458):
                txt(127,y,line,458);y-=13
        txt(20,y,'PERUMDA AIR MINUM TIRTA KHATULISTIWA KOTA PONTIANAK',565,bold,9.5)
        y-=5
        borders(y,35,xs,True,1)
        for i,title in enumerate(['NO.','URAIAN PEKERJAAN.','SATUAN.','VOLUME.','HARGA SATUAN.','JUMLAH BIAYA.']):
            w=xs[i+1]-xs[i]-4
            txt(xs[i]+2,y-(15 if i>3 else 21),title,w,bold,9,'center')
            if i>3:txt(xs[i]+2,y-27,'(Rp.)',w,bold,9,'center')
        borders(y-35,12,xs)
        return y-47
    def next_page(y):
        c.line(xs[0],y,xs[-1],y);c.showPage();return header()
    y=header()
    rows=print_rows(data)
    for index,(kind,no,label,unit,vol,price,amt) in enumerate(rows):
        start=57 if kind in ['bagian','lokasi'] else 91 if kind=='total' or unit=='ls' else 130 if kind=='judul' else 161 if no=='-' else 88
        width=(511 if kind=='total' else 429 if kind=='bagian' else 344)-start
        font=bold if kind in ['bagian','total'] else reg
        fields=label.split('   ') if kind=='item' and no=='-' else []
        columns=len(fields)==3 and all(stringWidth(field,font,9)<=space for field,space in zip(fields,[91,40,46]))
        lines=[label] if columns or kind in ['sub','bagian'] else simpleSplit(label,font,9,width) or ['']
        h=14*len(lines)+(9 if kind=='judul' else 0)
        if h>500:raise ValueError('Uraian terlalu panjang untuk satu halaman.')
        tail=len(rows)-index
        if y-h<36+(48 if kind in ('bagian','judul') else 0) or ((tail<=5 or 'KESELURUHAN' in label.upper()) and y<190+tail*14):y=next_page(y)
        if kind=='total':borders(y,h,[18,54,514,592],True,1)
        elif kind=='bagian':borders(y,h,[18,54,432,514,592],True,1)
        elif kind=='sub':
            borders(y,h,xs)
            borders(y,h,[432,514,592],True,.85)
        else:borders(y,h,xs)
        base=y-10-(9 if kind=='judul' else 0)
        if no:txt(20 if kind=='bagian' else start-26,base,no,32 if kind=='bagian' else 18,font,9,'center')
        if kind=='sub':txt(436,base,label,75)
        elif columns:
            for off,part,space in zip([start,254,297],fields,[91,40,46]):txt(off,base,part,space)
        else:
            for j,part in enumerate(lines):txt(start,base-14*j,part,width,font,9)
        txt(349,base,unit,38,reg,9,'center')
        txt(390,base,vol,40,reg,9,'right')
        txt(434,base,price,76,reg,9,'right')
        txt(516,base,amt,72,bold if kind in ('sub','total') else reg,9,'right')
        y-=h
    info=perusahaan(data.get('cv'))
    if y<170:y=next_page(y)
    txt(364,y-40,'PELAKSANA',216,reg,8,'center')
    txt(364,y-52,info['nama'],216,bold,8,'center')
    txt(364,y-141,info['direktur'],216,bold,8,'center')
    w=stringWidth(info['direktur'],bold,8)
    c.setLineWidth(.5);c.line(472-w/2,y-142,472+w/2,y-142)
    txt(364,y-154,'Direktur',216,reg,8,'center')
    c.save()
