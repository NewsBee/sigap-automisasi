"""Editor RAB dan paket pekerjaan lokal. Tidak mengakses register atau SIGAP."""
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from lxml import etree as ET
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.pagesizes import legal
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader, simpleSplit

from dokumen import baca_excel, clean, idr, raw_num, terbilang, perusahaan
from cetak import reg, bold

Q = Decimal('0.00000001')


def number(value, label):
    # API values use a decimal point and never contain thousands separators.
    s = str(value).strip()
    if not re.fullmatch(r'\d+(?:\.\d{1,8})?', s):
        raise ValueError(label + ': gunakan angka positif/nol dengan maksimal 8 desimal.')
    d = Decimal(s)
    if d >= 10**12:
        raise ValueError(label + ' terlalu besar.')
    return d


def measure(unit, points):
    unit = clean(unit).lower().replace('³','3').replace('²','2')
    if unit not in ('m2','m3','ton','liter','l'):
        raise ValueError('Hitung ukuran tersedia untuk m², m³, ton, atau liter.')
    if not isinstance(points,list) or not 1 <= len(points) <= 100:
        raise ValueError('Masukkan 1–100 titik per item.')
    results = []
    for i,p in enumerate(points,1):
        def field(key):
            v = number(p.get(key,''),f'Titik {i} · {key}')
            if v <= 0 or v >= 10**6:
                raise ValueError(f'Titik {i} · {key} harus lebih dari nol dan kurang dari 1.000.000.')
            return v
        if len(clean(p.get('nama')))>80:
            raise ValueError('Nama titik maksimal 80 karakter.')
        qty = field('panjang') * field('lebar')
        if unit in ('m3','ton'):
            qty *= field('tebal')
        if unit in ('ton','liter','l'):
            qty *= field('faktor')
        if qty >= 10**12:
            raise ValueError('Volume terlalu besar.')
        results.append(qty.quantize(Q, rounding=ROUND_HALF_UP))
    total = sum(results)
    if not 0 < total < 10**12:
        raise ValueError('Periksa total volume titik.')
    return dict(volume=raw_num(total),results=list(map(raw_num,results)))


def template(path, tab):
    data = baca_excel(path, tab)
    groups, section, current = [], '', None
    sections = {}
    ppn = None
    notices = list(data.get('warn',[]))
    for row, raw in zip(data['rows'], data['raw_rows']):
        kind, no, label, unit, vol, price, amount = row
        if kind == 'bagian':
            section = no.strip('. ').upper()
            if section not in ('A', 'B', 'C'):
                raise ValueError('Editor mendukung bagian A, B, dan C. Gunakan alur Excel untuk struktur ini.')
            sections[section] = label
            current = None
            if section == 'A':
                current = dict(key='A', section='A', title=label, items=[])
                groups.append(current)
        elif kind == 'judul':
            n = re.fullmatch(r'([1-4])[.)]?', no.strip())
            if section not in ('B', 'C') or not n:
                raise ValueError('Subbagian template belum didukung editor. Gunakan alur Excel yang tersedia.')
            key = section + n[1]
            if any(g['key'] == key for g in groups):
                raise ValueError('Template memuat subbagian berulang. Pisahkan lokasi sebelum mengedit RAB.')
            current = dict(key=key, section=section, title=label, items=[])
            groups.append(current)
        elif kind == 'item':
            if current is None or raw is None:
                raise ValueError('Bagian item template tidak dikenali.')
            item=dict(label=clean(label),unit=unit,volume=raw['volume'],price=raw['harga'],
                      source=f'{Path(path).name} / {tab} / baris {raw["row"]}')
            parts=label.split('   ')
            if no=='-' and len(parts)==3:
                item['columns']=parts
            current['items'].append(item)
            calculated = (Decimal(raw['volume']) * Decimal(raw['harga'])).quantize(Q, rounding=ROUND_HALF_UP)
            if abs(calculated - Decimal(raw['jumlah'])) > Decimal('0.005') and not any(s.startswith(f'K{raw["row"]} (') for s in notices):
                notices.append(f'{clean(label)}: jumlah template berbeda dari volume × harga; editor menghitung ulang.')
        elif kind == 'total' and re.match(r'PPN\b', label, re.I):
            m = re.fullmatch(r'PPN\s+(\d+(?:[.,]\d+)?)\s*%', label, re.I)
            if not m or ppn is not None:
                raise ValueError('Rumus pajak template belum didukung editor.')
            ppn = m[1].replace(',', '.')
        elif kind == 'total' and re.match(r'PPh\b', label, re.I):
            raise ValueError('Template dengan PPh belum didukung editor. Gunakan alur Excel.')
    if ppn is None:
        raise ValueError('Tarif PPN template tidak ditemukan. Gunakan alur Excel untuk memeriksa rumusnya.')
    result=dict(schema_version=1, nama=data['nama'], lokasi='', cv='BII', spk='', ppn=ppn,
                sections=sections, groups=groups, template=tab, source_job=data['nama'], original_amount=data['amount'],
                notes=notices, source='Excel / '+tab)
    recalculated=calculate(result)['amount']
    if recalculated!=data['amount']:
        notices.append(f"Total awal Excel Rp{idr(data['amount'])}. Editor memakai volume × harga semua item dan menghasilkan Rp{idr(recalculated)} sebelum perubahan Anda.")
    return result


def calculate(draft, final=False):
    if not isinstance(draft, dict) or draft.get('schema_version') != 1:
        raise ValueError('Format draf RAB tidak dikenal.')
    groups = draft.get('groups')
    if not isinstance(groups, list) or not 1 <= len(groups) <= 9:
        raise ValueError('Pilih template RAB terlebih dahulu.')
    skipped = 0
    active = []
    for g in groups:
        items = g.get('items')
        if not isinstance(items,list) or len(items)>300:
            raise ValueError('Maksimum 300 item per bagian.')
        used = [item for item in items if item.get('volume') != '' or 'points' in item]
        skipped += len(items)-len(used)
        if used or g.get('key')=='A':
            active.append(dict(g,items=used))
    groups = active
    ppn = number(draft.get('ppn', ''), 'PPN')
    if ppn > 100:
        raise ValueError('Tarif PPN harus antara 0 dan 100%.')
    name, location = clean(draft.get('nama')), clean(draft.get('lokasi'))
    if len(name) > 350 or len(location) > 350:
        raise ValueError('Nama atau lokasi terlalu panjang (maksimal 350 karakter).')
    if final and (not name or not location):
        raise ValueError('Isi nama pekerjaan dan lokasi yang benar.')
    rows, raws, totals, item_count, seen = [], [], {}, 0, set()
    sections = draft.get('sections', {})
    def add(kind, no='', label='', unit='', vol='', price='', amount='', raw=None):
        rows.append([kind, no, label, unit, vol, price, amount]); raws.append(raw)
    for section in ('A', 'B', 'C'):
        selected = [g for g in groups if g.get('section') == section]
        if not selected:
            continue
        title = clean(sections.get(section))
        if not title or len(title) > 200:
            raise ValueError('Judul bagian RAB tidak valid.')
        add('bagian', section+'.', title)
        section_sum = Decimal(0)
        for group in selected:
            key = group.get('key', '')
            if key in seen or not re.fullmatch('A' if section == 'A' else section+'[1-4]', key):
                raise ValueError('Kode subbagian RAB tidak valid atau berulang.')
            seen.add(key)
            group_title = clean(group.get('title'))
            if not group_title or len(group_title) > 200:
                raise ValueError('Judul subbagian RAB tidak valid.')
            if section != 'A':
                add('judul', key[1]+'.', group_title)
            items = group.get('items')
            group_sum = Decimal(0)
            for i, item in enumerate(items, 1):
                label, unit = clean(item.get('label')), clean(item.get('unit'))
                if not label or len(label) > 350 or not unit or len(unit) > 20:
                    raise ValueError(f'{key} item {i}: isi uraian (maks. 350 karakter) dan satuan (maks. 20).')
                volume = number(item.get('volume', ''), f'{key} item {i}: volume')
                if 'points' in item:
                    measured = measure(unit,item['points'])
                    if volume != Decimal(measured['volume']):
                        raise ValueError(f'{key} item {i}: perbarui perhitungan titik atau gunakan volume manual.')
                price = number(item.get('price', ''), f'{key} item {i}: harga')
                amount = (volume * price).quantize(Q, rounding=ROUND_HALF_UP)
                if amount >= 10**14:
                    raise ValueError('Jumlah biaya item terlalu besar.')
                group_sum += amount
                no = str(i)+'.' if section == 'A' else '-'
                raw = dict(row=len(rows)+1, bagian=section+'. '+title,
                           judul='' if section == 'A' else key[1]+'. '+group_title,
                           no=no, uraian=label, satuan=unit, volume=raw_num(volume),
                           harga=raw_num(price), jumlah=raw_num(amount),
                           tampil=dict(volume=idr(volume), harga=idr(price), jumlah=idr(amount)))
                add('item', no, label, unit, idr(volume), '-' if price == 0 else idr(price),
                    '-' if price == 0 else idr(amount), raw)
                item_count += 1
            totals[key] = raw_num(group_sum)
            section_sum += group_sum
            if section != 'A':
                add('sub', label='sub total '+section+'. '+key[1], amount=idr(group_sum))
        totals[section] = raw_num(section_sum)
        add('total', label='TOTAL BIAYA - '+section, amount=idr(section_sum))
    if len(seen) != len(groups) or item_count > 500:
        raise ValueError('Struktur RAB tidak valid atau melebihi 500 item.')
    subtotal = sum((Decimal(totals[s]) for s in ('A', 'B', 'C') if s in totals), Decimal(0))
    tax = (subtotal * ppn / 100).quantize(Q, rounding=ROUND_HALF_UP)
    total = subtotal + tax
    if total >= 10**14:
        raise ValueError('Total RAB terlalu besar.')
    amount = int(total)
    if final and (not item_count or amount < 1):
        raise ValueError('RAB harus memiliki item dan total positif sebelum diekspor.')
    for label, value in [('TOTAL BIAYA -KESELURUHAN '+'+'.join(s for s in ('A','B','C') if s in totals), subtotal),
                         ('PPN '+raw_num(ppn).replace('.',',')+'%', tax), ('TOTAL',total), ('DIBULATKAN',amount)]:
        add('total', label=label, amount=idr(value))
    return dict(nama=name, lokasi=location, cv=perusahaan(draft.get('cv'))['code'], rows=rows,
                raw_rows=raws, source_rows=list(range(1,len(rows)+1)), amount=amount, asli=amount,
                total_raw=raw_num(total), total_tampil=idr(total), subtotal=raw_num(subtotal),
                tax=raw_num(tax), totals=totals, skipped=skipped, words=terbilang(amount) if amount else 'Nol Rupiah', warn=[])


def write_excel(data, draft, path):
    """Formula cells include cached values, so existing BII imports can read them immediately."""
    wb = Workbook(); ws = wb.active; ws.title = 'RAB'
    ordered = [item for s in 'ABC' for group in draft['groups'] if group['section']==s
               for item in group['items'] if item.get('volume')!='']
    source_items=iter(ordered)
    ws.append(['PEKERJAAN', '', '', data['nama']])
    ws.append(['LOKASI', '', '', data['lokasi']])
    ws.append(['PERUMDA AIR MINUM TIRTA KHATULISTIWA KOTA PONTIANAK'])
    ws.append(['NO.', 'URAIAN PEKERJAAN', '', '', '', '', '', 'SATUAN', 'VOLUME', 'HARGA SATUAN', 'JUMLAH BIAYA'])
    cached, group_cells, section_cells, section_totals = {}, [], [], []
    for row, raw in zip(data['rows'], data['raw_rows']):
        kind, no, label, unit, volume, price, amount = row
        n = ws.max_row + 1
        cells = [''] * 11
        if kind == 'bagian':
            cells[0], cells[1] = no, label; group_cells=[]; section_cells=[]
        elif kind == 'judul':
            cells[2], cells[3] = no, label; group_cells=[]
        elif kind == 'item':
            item=next(source_items)
            cells[1], cells[2], cells[7] = no, label, unit
            fields=item.get('columns',[])
            if no=='-' and len(fields)==3 and clean(' '.join(fields))==label:
                cells[1:7]=['','','-',*fields]
            cells[8], cells[9] = Decimal(raw['volume']), Decimal(raw['harga'])
            cells[10] = f'=ROUND(I{n}*J{n},8)'
            cached[f'K{n}'] = raw['jumlah']; group_cells.append(n); section_cells.append(n)
        else:
            cells[9 if kind == 'sub' else 2] = label
            if kind == 'sub':
                refs = group_cells
                cells[10] = '=' + ('+'.join('K'+str(x) for x in refs) or '0')
            elif re.fullmatch(r'TOTAL BIAYA - [ABC]', label):
                cells[10] = '=' + ('+'.join('K'+str(x) for x in section_cells) or '0')
                section_totals.append(n)
            elif label.startswith('TOTAL BIAYA -KESELURUHAN'):
                cells[10] = '=' + '+'.join('K'+str(x) for x in section_totals)
                subtotal_row = n
            elif label.startswith('PPN '):
                cells[10] = f'=ROUND(K{subtotal_row}*{raw_num(number(draft["ppn"], "PPN"))}/100,8)'
            elif label == 'TOTAL':
                cells[10] = f'=K{subtotal_row}+K{n-1}'
            elif label == 'DIBULATKAN':
                cells[10] = f'=ROUNDDOWN(K{n-1},0)'
            else:
                raise ValueError('Label total tidak dikenal: '+label)
            cached[f'K{n}'] = str(Decimal(amount.replace('.','').replace(',','.')))
            # Keep exact totals in caches, not two-decimal presentation values.
            if label.startswith('TOTAL BIAYA -KESELURUHAN'):cached[f'K{n}']=data['subtotal']
            elif label.startswith('PPN '):cached[f'K{n}']=data['tax']
            elif label=='TOTAL':cached[f'K{n}']=data['total_raw']
            elif kind=='sub':cached[f'K{n}']=raw_num(sum(Decimal(cached[f'K{x}']) for x in group_cells))
            elif re.fullmatch(r'TOTAL BIAYA - [ABC]',label):cached[f'K{n}']=data['totals'][label[-1]]
        ws.append(cells)
        # User-authored descriptions must remain text even when starting with '='.
        for cell in ws[n]:
            if cell.column!=11 and isinstance(cell.value,str):cell.data_type='s'
        if kind in ('total','bagian','judul'):
            for cell in ws[n]:cell.font=Font(bold=True)
        for col in ('I','J','K'):ws[f'{col}{n}'].number_format='#,##0.00########'
        ws[f'C{n}'].alignment=Alignment(wrap_text=True)
    for col,width in {'A':5,'B':8,'C':35,'D':20,'E':3,'F':3,'G':3,'H':10,'I':18,'J':22,'K':24}.items():
        ws.column_dimensions[col].width=width
    for row in ws.iter_rows(min_row=1,max_row=4):
        for cell in row:
            if isinstance(cell.value,str):cell.data_type='s'
    ws.freeze_panes='H5';ws.print_title_rows='1:4';ws.print_options.horizontalCentered=True
    ws.page_setup.orientation='landscape';ws.page_setup.paperSize=ws.PAPERSIZE_A4
    for cell in ws[4]:cell.font=Font(bold=True);cell.fill=PatternFill('solid',fgColor='E6F6F1')
    # Keep the supporting measurements in the same sheet, outside the BOQ print area.
    ws.print_area=f'A1:K{ws.max_row}'
    point_row=5
    item_rows = [i for i,r in enumerate(data['raw_rows'],5) if r]
    for n,item in zip(item_rows,ordered):
        if not item.get('points'):continue
        if point_row==5:
            for col,label in enumerate(['Item RAB','Titik','Panjang (m)','Lebar (m)','Tebal / dalam (m)','Faktor','Hasil','Satuan'],13):
                cell=ws.cell(4,col,label);cell.font=Font(bold=True)
                ws.column_dimensions[cell.column_letter].width=36 if col==13 else 19
        start=point_row
        unit=clean(item['unit']).lower().replace('³','3')
        quantities=measure(unit,item['points'])
        for i,p in enumerate(item['points']):
            r=point_row
            for col,text in [(13,item['label']),(14,clean(p.get('nama')) or str(i+1)),(20,item['unit'])]:
                ws.cell(r,col,text).data_type='s'
            fields={15:'panjang',16:'lebar'}
            if unit in ('m3','ton'):fields[17]='tebal'
            if unit in ('ton','liter','l'):fields[18]='faktor'
            refs=[ws.cell(r,col,Decimal(str(p[key]))).coordinate for col,key in fields.items()]
            ws[f'S{r}']='=ROUND('+'*'.join(refs)+',8)'
            cached[f'S{r}']=quantities['results'][i]
            point_row+=1
        ws[f'I{n}']=f'=ROUND(SUM(S{start}:S{point_row-1}),8)'
        cached[f'I{n}']=quantities['volume']
    wb.save(path);wb.close()
    with ZipFile(path) as src:
        blobs={name:src.read(name) for name in src.namelist()}
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    xml=ET.fromstring(blobs['xl/worksheets/sheet1.xml'])
    for cell in xml.findall('.//s:c',ns):
        if cell.get('r') in cached:
            v=cell.find('s:v',ns)
            if v is None:v=ET.SubElement(cell,'{'+ns['s']+'}v')
            v.text=cached[cell.get('r')]
    blobs['xl/worksheets/sheet1.xml']=ET.tostring(xml)
    with ZipFile(path,'w',ZIP_DEFLATED) as out:
        for name,blob in blobs.items():out.writestr(name,blob)


DOC_FONT, DOC_BOLD = 'Helvetica', 'Helvetica-Bold'
DOC_WIDTH = 536
PHOTO_WIDTH = 255


def wrapped_lines(text, font, size, width):
    """Wrap even an unbroken measurement or address within its printed column."""
    lines=[]
    for paragraph in text.splitlines():
        line=''
        for word in paragraph.split():
            if line and stringWidth(line+' '+word,font,size)>width:
                lines.append(line)
                line=''
            if stringWidth(word,font,size)>width:
                for char in word:
                    if stringWidth(line+char,font,size)>width:
                        lines.append(line)
                        line=''
                    line+=char
            else:
                line=(line+' '+word).strip()
        if line:
            lines.append(line)
    return lines


def photo_caption(item):
    lines=[]
    for field,font,default,minimum,maximum in (
            ('caption',DOC_BOLD,12,9,16),('subtitle',DOC_FONT,9,7,14)):
        size=item.get(field+'_size',default)
        if type(size) is not int or not minimum<=size<=maximum:
            raise ValueError(f'Ukuran teks foto harus antara {minimum} dan {maximum} pt.')
        text=item.get(field,'')
        if not isinstance(text,str) or len(text)>160:
            raise ValueError('Judul dan subjudul foto masing-masing maksimal 160 karakter.')
        for line in wrapped_lines(text,font,size,PHOTO_WIDTH-4):
            lines.append((line,font,size))
    return lines


def draw_photo(c,item,x,y,width,height):
    with Image.open(item['path']) as original:
        photo=ImageOps.exif_transpose(original).convert('RGB')
        if item.get('rotation'):
            photo=photo.rotate(-item['rotation'],expand=True)
        photo.thumbnail((2400,3200))
        scale=min(width/photo.width,height/photo.height)
        w,h=photo.width*scale,photo.height*scale
        left,bottom=x+(width-w)/2,y+(height-h)/2
        c.drawImage(ImageReader(photo),left,bottom,width=w,height=h)
        return left,bottom,w,h


def documentation_pages(items,output,title,location,cv):
    # The Meliau and Adi Sucipto originals use 612 x 1008 pt with a binding margin.
    c=canvas.Canvas(str(output),pagesize=legal)
    left,top,bottom=54,legal[1]-16,92
    fields=[('PEKERJAAN',title.upper()),('LOKASI',location.upper()),('INSTALATIR',perusahaan(cv)['nama'])]
    header=[(label,wrapped_lines(text,DOC_BOLD,12,DOC_WIDTH-124)) for label,text in fields]
    header_height=max(68,16+14*sum(len(lines) for _,lines in header))
    frame_top=top-header_height-10
    row_height=(frame_top-bottom-16)/2
    for offset in range(0,len(items),4):
        c.setLineWidth(2.8)
        c.rect(left,top-header_height,DOC_WIDTH,header_height)
        c.rect(left,bottom,DOC_WIDTH,frame_top-bottom)
        c.setFont(DOC_BOLD,12)
        y=top-17
        for label,lines in header:
            c.drawString(left+8,y,label)
            c.drawString(left+94,y,':')
            for line in lines:
                c.drawString(left+114,y,line)
                y-=14
        for index,item in enumerate(items[offset:offset+4]):
            x=left+8+(index%2)*(DOC_WIDTH-16-PHOTO_WIDTH)
            row_top=frame_top-8-(index//2)*row_height
            lines=photo_caption(item)
            reserve=max(57,14+sum(size*1.22 for _,_,size in lines))
            height=row_height-reserve
            if height<85:
                raise ValueError(f'Keterangan foto {offset+index+1} terlalu panjang. Ringkas teks atau kecilkan ukuran huruf.')
            box=draw_photo(c,item,x,row_top-height,PHOTO_WIDTH,height)
            c.setLineWidth(0.8)
            c.rect(*box)
            y=box[1]-4
            for line,font,size in lines:
                c.setFont(font,size)
                c.drawCentredString(x+PHOTO_WIDTH/2,y-size,line)
                y-=size*1.22
        c.showPage()
    c.save()


def image_page(items, output, title, location, cv, category):
    if category=='dokumentasi':
        return documentation_pages(items,output,title,location,cv)
    c=canvas.Canvas(str(output),pagesize=(595,842))
    for item in items:
        c.setFont(bold,11);c.drawString(28,811,{'desain':'GAMBAR DESAIN','bon':'BON / BUKTI BARANG'}[category])
        y=793
        for text in (title,location,perusahaan(cv)['nama']):
            for line in simpleSplit(text,reg,9,539):
                c.setFont(reg,9);c.drawString(28,y,line);y-=12
        caption=clean(item.get('caption'))
        if len(caption)>160:raise ValueError('Keterangan foto maksimal 160 karakter.')
        lines=simpleSplit(caption,reg,9,539)
        reserve=max(18,12*len(lines)+8)
        draw_photo(c,item,28,35+reserve,539,y-55-reserve)
        c.setFont(reg,9)
        for k,line in enumerate(lines):c.drawString(28,35+reserve-12*(k+1),line)
        c.showPage()
    c.save()


def assemble(entries, output, scratch, title, location, cv):
    if not clean(title) or not clean(location):raise ValueError('Isi nama pekerjaan dan lokasi paket.')
    if len(title)>350 or len(location)>350:raise ValueError('Nama atau lokasi maksimal 350 karakter.')
    if not isinstance(entries,list) or not 1<=len(entries)<=100:raise ValueError('Pilih 1–100 berkas pekerjaan.')
    categories=('desain','dokumentasi','bon')
    if any(e.get('category') not in categories for e in entries):raise ValueError('Jenis berkas tidak dikenal.')
    writer=PdfWriter();counts={key:0 for key in categories}
    for category in categories:
        selected=[e for e in entries if e['category']==category]
        if not selected:continue
        start=len(writer.pages);pending=[]
        def append_pdf(path,rotation=0):
            reader=PdfReader(path)
            if reader.is_encrypted and not reader.decrypt(''):raise ValueError('PDF terkunci.')
            if not reader.pages:raise ValueError('PDF kosong.')
            for page in reader.pages:
                if rotation:page.rotate(rotation)
                writer.add_page(page)
            if len(writer.pages)>500:raise ValueError('Paket maksimal 500 halaman.')
        def flush():
            if pending:
                path=Path(scratch)/('foto-'+str(len(writer.pages))+'.pdf')
                image_page(pending,path,title,location,cv,category);append_pdf(path);pending.clear()
        for entry in selected:
            if entry.get('rotation',0) not in (0,90,180,270):raise ValueError('Rotasi harus kelipatan 90 derajat.')
            path=Path(entry['path'])
            if path.suffix.lower()=='.pdf':
                flush();append_pdf(path,entry.get('rotation',0))
            elif path.suffix.lower() in ('.jpg','.jpeg','.png'):
                pending.append(entry)
            else:raise ValueError('Desain harus diekspor ke PDF atau gambar JPG/PNG terlebih dahulu.')
        flush();counts[category]=len(writer.pages)-start
        writer.add_outline_item(category.capitalize(),start)
    with open(output,'wb') as f:writer.write(f)
    if len(PdfReader(output).pages)!=sum(counts.values()):raise ValueError('Halaman paket belum lengkap.')
    return counts
