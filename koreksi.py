"""Referensi harga RAB dan koreksi terkonfirmasi. Workbook sumber tidak ditulis."""
import ast
import json
import re
from collections import defaultdict
from copy import deepcopy
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP, ROUND_UP
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.formula import Tokenizer
from openpyxl.utils.cell import range_boundaries, get_column_letter
from dokumen import BASE, angka, baca_baris, clean, idr

from bii.settings import PRIVATE
CATALOG=PRIVATE/'harga_rab_oktober.json'

def norm(value):
    return re.sub(r'\s+',' ',clean(value).casefold()).strip()

def diameter(value):
    """Only a single explicit metric diameter; fittings/reducers stay manual."""
    text=clean(value).upper()
    hits=re.findall(r'(?:[Ø⌀]|\bDN\s*|\bDIAMETER\s*:?\s*)(\s*\d+(?:[.,]\d+)?)',text)
    if not hits: hits=re.findall(r'\b(\d+(?:[.,]\d+)?)\s*MM\b',text)
    if len(hits)!=1 or re.search(r'\d\s*(?:[X×/]|["″]|INCH|INCI)',text):return None
    return str(Decimal(hits[0].strip().replace(',','.')).normalize()) if Decimal(hits[0].strip().replace(',','.'))%1 else str(int(Decimal(hits[0].strip().replace(',','.'))))

def material(value):
    found=set(re.findall(r'\b(?:PVC|HDPE|PE|GI|STEEL|DIP|AC)\b',clean(value).upper()))
    return next(iter(found)) if len(found)==1 else None

def extract(grid):
    """Use the same financial rows as the PDF parser, never helper calculations."""
    data=baca_baris(grid)
    items=[];group='';location=''
    for row,number in zip(data['rows'],data['source_rows']):
        kind=row[0];raw=grid[number-1]
        if kind=='bagian':group=clean(row[2])
        elif kind=='judul':group=re.sub(r'^\d+\.?\s*','',clean(row[2]))
        elif kind=='lokasi':location=row[2]
        if kind!='item':continue
        structured=clean(raw[3]) in ('-','•','–') and bool(clean(raw[4]))
        name=clean(raw[4]) if structured else clean(row[2])
        spec=clean(raw[5]) if structured else ''
        mat=clean(raw[6]) if structured else ''
        items.append(dict(row=number,name=name,spec=spec,material=mat,unit=clean(raw[7]),
                          group=group,location=location,structured=structured,
                          volume=str(angka(raw[8])),price=str(angka(raw[9])),amount=str(angka(raw[10])),
                          label=clean(row[2])))
    return data,items

def identity(item):
    return tuple(norm(item[k]) for k in ('group','name','spec','material','unit'))

def price_key(price):
    return str(Decimal(price).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))

def build_catalog(path):
    variants={};sheets=[];all_items=[];failures=[]
    wb=load_workbook(path,read_only=True,data_only=True,keep_links=False)
    try:
        for sheet in wb:
            grid=[list(r) for r in sheet.iter_rows(max_row=min(sheet.max_row,5000),max_col=11,values_only=True)]
            try:data,items=extract(grid)
            except ValueError as error:
                failures.append(dict(sheet=sheet.title,error=str(error)));continue
            sheets.append(dict(sheet=sheet.title,state=sheet.sheet_state,title=data['nama'],
                               location=data['lokasi'],amount=data['amount'],rounded=data['asli'],items=len(items)))
            for item in items:
                item={**item,'sheet':sheet.title};all_items.append(item)
                key=identity(item)+(price_key(item['price']),)
                if key not in variants:
                    variants[key]={k:item[k] for k in ('name','spec','material','unit','group','price')}
                    variants[key]['sources']=[]
                variants[key]['sources'].append(dict(sheet=sheet.title,cell='J'+str(item['row'])))
    finally:wb.close()
    entries=[]
    for index,entry in enumerate(variants.values(),1):entries.append(dict(id='harga-'+str(index),**entry))
    return dict(version=1,source=Path(path).name,sheets=sheets,entries=entries,items=all_items,failures=failures)

@lru_cache(maxsize=4)
def _catalog(path,mtime):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def catalog():
    if not CATALOG.is_file():raise ValueError('Referensi harga belum tersedia. Jalankan analisis_harga.py terlebih dahulu.')
    return _catalog(str(CATALOG),CATALOG.stat().st_mtime_ns)

def grids(path,tab):
    with ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>300*1024**2:raise ValueError('Excel terlalu besar.')
    result=[]
    for data_only in (True,False):
        wb=load_workbook(path,read_only=True,data_only=data_only,keep_links=False)
        try:
            sheet=wb[tab]
            result.append([list(r) for r in sheet.iter_rows(max_row=min(sheet.max_row,5000),max_col=11,values_only=True)])
        finally:wb.close()
    return result

class FinancialFormulas:
    """Evaluate local arithmetic on K, keeping original I/J precision and volumes.

    No eval, macros, external links, or general Excel execution. Unsupported formulas
    stop the proposed correction; the user can still retain the original BOQ.
    """
    def __init__(self,values,formulas,overrides=None):
        self.values=values;self.formulas=formulas;self.overrides=overrides or {}
        self.cache={};self.active=set();self.dependencies=defaultdict(set)

    def raw(self,grid,address):
        col,row,_,_=range_boundaries(address)
        if not 1<=row<=len(grid) or not 1<=col<=11:raise ValueError('Referensi rumus di luar tabel biaya: '+address)
        return grid[row-1][col-1]

    def cell(self,address):
        address=address.replace('$','').upper()
        if address in self.overrides:return angka(self.overrides[address])
        if address in self.cache:return self.cache[address]
        if address in self.active:raise ValueError('Rumus berputar pada '+address)
        raw=self.raw(self.values,address);formula=self.raw(self.formulas,address)
        if address.startswith('K') and isinstance(formula,str) and formula.startswith('='):
            self.active.add(address)
            try:value=self.formula(formula,address)
            finally:self.active.remove(address)
        else:
            value=Decimal(0) if raw is None or isinstance(raw,str) and not raw.strip() else angka(raw)
        self.cache[address]=value
        return value

    def formula(self,formula,address):
        if len(formula)>4000:raise ValueError('Rumus terlalu panjang pada '+address)
        parts=[]
        for token in Tokenizer(formula).items:
            if token.type=='WHITE-SPACE':continue
            if token.type=='OPERAND' and token.subtype=='RANGE':
                ref=token.value.replace('$','').upper()
                if not re.fullmatch(r'[A-K][1-9]\d{0,3}(?::[A-K][1-9]\d{0,3})?',ref):
                    raise ValueError('Referensi rumus tidak didukung pada '+address+': '+ref)
                parts.append('REF('+repr(ref)+')')
            elif token.type=='OPERAND' and token.subtype=='NUMBER':parts.append(token.value)
            elif token.type in ('OPERATOR-INFIX','OPERATOR-PREFIX') and token.value in ('+','-','*','/'):parts.append(token.value)
            elif token.type=='OPERATOR-POSTFIX' and token.value=='%' and parts and not parts[-1].endswith(')'):
                parts[-1]='('+parts[-1]+'/100)'
            elif token.type=='PAREN':parts.append(token.value)
            elif token.type=='SEP' and token.subtype=='ARG':parts.append(',')
            elif token.type=='FUNC' and (token.subtype=='CLOSE' or token.value.upper() in ('SUM(','ROUND(','ROUNDDOWN(','ROUNDUP(')):parts.append(token.value.upper())
            else:raise ValueError('Rumus tidak didukung pada '+address+': '+formula)
        try:tree=ast.parse(''.join(parts),mode='eval')
        except SyntaxError:raise ValueError('Rumus tidak dikenali pada '+address) from None
        def walk(node):
            if isinstance(node,ast.Constant) and type(node.value) in (int,float):return Decimal(str(node.value))
            if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
                value=walk(node.operand);return value if isinstance(node.op,ast.UAdd) else -value
            if isinstance(node,ast.BinOp):
                left,right=walk(node.left),walk(node.right)
                if isinstance(node.op,ast.Add):return left+right
                if isinstance(node.op,ast.Sub):return left-right
                if isinstance(node.op,ast.Mult):return left*right
                if isinstance(node.op,ast.Div):return left/right
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and not node.keywords:
                name=node.func.id
                if name=='REF' and len(node.args)==1 and isinstance(node.args[0],ast.Constant):
                    ref=node.args[0].value
                    c1,r1,c2,r2=range_boundaries(ref)
                    if (r2-r1+1)*(c2-c1+1)>10000:raise ValueError('Rentang rumus terlalu besar.')
                    values=[]
                    for row in range(r1,r2+1):
                        for col in range(c1,c2+1):
                            cell=f'{get_column_letter(col)}{row}'
                            self.dependencies[address].add(cell)
                            value=self.raw(self.values,cell)
                            if ':' in ref and isinstance(value,str) and not value.startswith('='):
                                try:angka(value)
                                except ValueError:continue
                            values.append(self.cell(cell))
                    return values if ':' in ref else values[0]
                args=[walk(arg) for arg in node.args]
                if name=='SUM':return sum((sum(a,Decimal(0)) if isinstance(a,list) else a for a in args),Decimal(0))
                if name in ('ROUND','ROUNDDOWN','ROUNDUP') and len(args)==2 and args[1]==int(args[1]) and abs(args[1])<=12:
                    return args[0].quantize(Decimal(1).scaleb(int(-args[1])),rounding={'ROUND':ROUND_HALF_UP,'ROUNDDOWN':ROUND_DOWN,'ROUNDUP':ROUND_UP}[name])
            raise ValueError('Rumus tidak didukung pada '+address)
        try:return walk(tree.body)
        except (ArithmeticError,TypeError,RecursionError):raise ValueError('Perhitungan gagal pada '+address) from None

    def ancestors(self,address):
        result=set();pending=[address]
        while pending:
            current=pending.pop()
            for ref in self.dependencies[current]-result:result.add(ref);pending.append(ref)
        return result

def prepare_subtotals(base,values,formulas):
    """Repair only a demonstrably shortened, contiguous SUM on a private grid."""
    if not base['subtotal_issues']:return base,values,formulas
    try:
        updated=deepcopy(values);patched=deepcopy(formulas)
        repairs=[];fixed=set()
        for issue in base['subtotal_issues']:
            n,items=issue['row'],issue['items']
            formula=clean(formulas[n-1][10]).replace('$','').replace(' ','').upper()
            m=re.fullmatch(r'=SUM\(K(\d+):K(\d+)\)',formula)
            if not m or not items or items!=list(range(items[0],n)):
                raise ValueError(f'Periksa rumus subtotal K{n} di Excel.')
            start,end=map(int,m.groups())
            if not items[0]<=start<=end<=items[-1] or (start,end)==(items[0],items[-1]):
                raise ValueError(f'Periksa rentang atau nilai tersimpan di K{n}.')
            skipped=[k for k in items if k<start or k>end]
            new=f'=SUM(K{items[0]}:K{items[-1]})'
            patched[n-1][10]=new
            fixed.add(f'K{n}')
            labels=[f"K{r['row']} {r['uraian']}" for r in base['raw_rows'] if r and r['row'] in skipped]
            repairs.append(dict(cell=f'K{n}',label=issue['label'],before=formula,after=new,
                                items=labels,previous=idr(values[n-1][10])))
        before=FinancialFormulas(values,formulas)
        after=FinancialFormulas(values,patched)
        grand=total=None
        for row,n in zip(base['rows'],base['source_rows']):
            if row[0] not in ('item','sub','total'):continue
            address=f'K{n}'
            value=angka(values[n-1][10])
            if row[0]=='item':
                if abs(angka(values[n-1][8])*angka(values[n-1][9])-value)>Decimal('.02'):
                    raise ValueError(f'Periksa volume dan harga di baris {n}.')
                # Use the original precision of every line, never the printed cents.
                before.cache[address]=after.cache[address]=value
                continue
            if abs(before.cell(address)-value)>Decimal('.01'):
                raise ValueError(f'Nilai tersimpan {address} berbeda dari rumus Excel.')
            updated[n-1][10]=after.cell(address)
            label=clean(row[2]).upper()
            if 'KESELURUHAN' in label:grand=address
            if label=='TOTAL':total=address
            if re.match(r'^(PPN|PPH)\b',label) and grand not in after.ancestors(address):
                raise ValueError(f'Pajak {address} tidak mengikuti total biaya.')
        if not grand or not total or not fixed<=after.ancestors(grand) or grand not in after.ancestors(total):
            raise ValueError('Periksa hubungan subtotal, total biaya dan TOTAL di Excel.')
        result=baca_baris(updated)
        if result['sum_errors']:raise ValueError(result['sum_errors'][0])
        for repair,issue in zip(repairs,base['subtotal_issues']):
            repair['corrected']=idr(updated[issue['row']-1][10])
        result['asli']=base['asli']
        result['subtotal_repairs']=repairs
        return result,updated,patched
    except (ValueError,ArithmeticError,RecursionError) as err:
        base['warn'].append('Subtotal belum dapat dikoreksi. '+str(err))
        return base,values,formulas


def recalculate(values,formulas,changes):
    base=baca_baris(values);updated=deepcopy(values);overrides={}
    for number,entry in changes.items():
        row=updated[number-1]
        row[4:7]=[entry['name'],entry['spec'],entry['material']]
        row[9]=Decimal(entry['price']);overrides['J'+str(number)]=row[9]
    before=FinancialFormulas(values,formulas)
    after=FinancialFormulas(values,formulas,overrides)
    changed_prices={address for address,value in overrides.items() if value!=angka(before.raw(values,address))}
    total_row=None
    for row,number in zip(base['rows'],base['source_rows']):
        if row[0] not in ('item','sub','total'):continue
        address='K'+str(number)
        original=angka(values[number-1][10]);checked=before.cell(address)
        if abs(checked-original)>Decimal('.02'):
            raise ValueError(f'Nilai tersimpan {address} berbeda dari rumus. Hitung dan simpan ulang Excel sebelum menerapkan koreksi.')
        if row[0]=='item' and abs(angka(values[number-1][8])*angka(values[number-1][9])-original)>Decimal('.02'):
            raise ValueError(f'Jumlah biaya {address} tidak sama dengan volume × harga. Periksa Excel dahulu.')
        if not (before.ancestors(address)&changed_prices):after.cache[address]=original
        value=after.cell(address)
        if number in changes and not isinstance(formulas[number-1][10],str):
            raise ValueError(f'{address} tidak memiliki rumus volume × harga. Koreksi otomatis memerlukan rumus biaya.')
        updated[number-1][10]=value
        if row[0]=='total' and clean(row[2]).upper()=='TOTAL':total_row=number
    dependencies=before.ancestors('K'+str(total_row))
    for number,entry in changes.items():
        if Decimal(entry['price'])!=angka(values[number-1][9]) and 'J'+str(number) not in dependencies:
            raise ValueError(f'Baris {number} tidak terhubung ke rumus TOTAL. Periksa subtotal Excel dahulu.')
    result=baca_baris(updated)
    result['asli']=base['asli']
    return result

def inspect(path,tab,title,choices=None,rename=False,current_name=None,reference=None):
    title=clean(title)
    if not title:raise ValueError('Isi judul pekerjaan sesuai SPK atau pilih baris SIGAP.')
    values,formulas=grids(path,tab);base,items=extract(values)
    base,values,formulas=prepare_subtotals(base,values,formulas)
    if current_name is not None:base['nama']=clean(current_name)
    book=reference or catalog();entries=book['entries'];target_d=diameter(title);target_m=material(title)
    notes=['Harga referensi berasal dari '+book['source']+'. Variasi harga harus dipilih dan dikonfirmasi; frekuensi bukan jaminan harga benar.',
           'Volume tetap mengikuti RAB. Material Rp0 tetap Rp0; biaya pengadaan dan pemasangan dibedakan.',
           'Pemeriksaan membandingkan judul dan spesifikasi yang terbaca; tidak membuktikan seluruh isi SPK sudah sesuai.']
    if not target_d or not target_m:notes.append('Diameter/material tunggal tidak terbaca dari judul SPK. Usulan penggantian spesifikasi dibatasi; periksa rincian secara manual.')
    if any(r[0]=='lokasi' for r in base['rows']):notes.append('BOQ memuat beberapa lokasi. Pilih hanya baris yang memang tercakup SPK ini.')
    issues=[];allowed={}
    for item in items:
        reasons=[];wanted=dict(item);d=diameter(item['spec'])
        arithmetic_bad=abs(Decimal(item['volume'])*Decimal(item['price'])-Decimal(item['amount']))>Decimal('.02')
        if arithmetic_bad:reasons.append('Jumlah biaya tidak sama dengan volume × harga; periksa rumus Excel secara manual')
        direct=norm(item['name']) in ('pipa','pemotongan pipa','penempatan pipa')
        mismatch=bool(target_d and d and d!=target_d)
        material_mismatch=bool(direct and target_m and material(item['material']) and material(item['material'])!=target_m)
        if mismatch:reasons.append('Diameter BOQ Ø'+d+' berbeda dari SPK Ø'+target_d)
        if material_mismatch:reasons.append('Material pipa berbeda dari SPK '+target_m)
        if item['spec'] and not d and target_d:
            reasons.append('Ukuran aksesori majemuk/inci: periksa manual, jangan disamakan otomatis dengan diameter pipa utama')
        spec_change=mismatch or material_mismatch
        if mismatch:wanted['spec']='Ø'+target_d
        if material_mismatch:
            # Preserve the connection/pressure class; do not invent equivalence.
            if clean(item['material']).upper() in ('PVC','HDPE','PE','GI','STEEL','DIP','AC'):wanted['material']=target_m
            else:reasons.append('Material memiliki spesifikasi sambungan; penggantian material perlu pemeriksaan manual')
        same=[e for e in entries if identity(e)==identity(item)]
        units={e['unit'] for e in entries if identity(e)[:-1]==identity(item)[:-1]}
        if len(units)>1:reasons.append('Satuan bervariasi dalam referensi ('+', '.join(sorted(units))+'); periksa satuan dan volume secara manual')
        prices={price_key(e['price']) for e in same}
        if len(prices)>1:reasons.append('Ada beberapa harga referensi untuk spesifikasi yang sama')
        elif same and price_key(item['price']) not in prices:reasons.append('Harga berbeda dari referensi untuk spesifikasi yang sama')
        elif not same:reasons.append('Spesifikasi/harga belum ada dalam referensi')
        if not reasons:continue
        candidates=[e for e in entries if identity(e)==identity(wanted)] if item['structured'] else []
        # Never convert free supplied material into a paid purchase, or vice versa.
        candidates=[e for e in candidates if (Decimal(e['price'])==0)==(Decimal(item['price'])==0)]
        if not spec_change:candidates=[e for e in candidates if price_key(e['price'])!=price_key(item['price'])]
        if item['spec'] and not d:candidates=[]
        if arithmetic_bad:candidates=[]
        if spec_change and not (target_d and target_m):candidates=[]
        if material_mismatch and wanted['material']==item['material']:candidates=[]
        if spec_change and not candidates:reasons.append('Tidak ada padanan harga yang cukup pasti; pertahankan baris ini atau perbaiki Excel manual')
        allowed[str(item['row'])]={e['id']:e for e in candidates}
        issues.append(dict(row=item['row'],label=item['label'],group=item['group'],location=item['location'],
                           unit=item['unit'],volume=item['volume'],price=idr(Decimal(item['price'])),amount=idr(Decimal(item['amount'])),
                           reasons=reasons,options=[dict(id=e['id'],label=clean(' '.join([e['name'],e['spec'],e['material']])),
                                                       price=idr(Decimal(e['price'])),sources=e['sources'],count=len(e['sources'])) for e in candidates]))
    choices=choices or {}
    if not isinstance(choices,dict):raise ValueError('Pilihan koreksi tidak valid.')
    selected={}
    for number,option in choices.items():
        if not option:continue
        if not isinstance(option,str) or option not in allowed.get(str(number),{}):raise ValueError('Pilihan harga tidak berlaku. Periksa ulang kesesuaian SPK.')
        selected[int(number)]=allowed[str(number)][option]
    proposal=None;error=''
    try:
        proposal=recalculate(values,formulas,selected) if selected else deepcopy(base)
        proposal['asli']=base['asli']
        proposal['subtotal_repairs']=base['subtotal_repairs']
        if proposal['sum_errors']:raise ValueError(proposal['sum_errors'][0])
        proposal['nama']=title if rename else base['nama']
    except ValueError as exc:proposal=None;error=str(exc)
    changes=[]
    for number,entry in selected.items():
        old=next(item for item in items if item['row']==number)
        changes.append(dict(row=number,before=old['label'],after=clean(' '.join([entry['name'],entry['spec'],entry['material']])),
                            unit=old['unit'],volume=format(Decimal(old['volume']),'f').replace('.',','),price_before=idr(Decimal(old['price'])),price_after=idr(Decimal(entry['price'])),
                            amount_before=idr(Decimal(old['amount'])),amount_after=idr(Decimal(old['volume'])*Decimal(entry['price'])),sources=entry['sources']))
    report=dict(source=book['source'],sheet_count=len(book['sheets']),title_before=base['nama'],title_after=title,
                title_diff=norm(base['nama'])!=norm(title),diameter=target_d,material=target_m,notes=notes,issues=issues,
                changes=changes,amount_before=base['amount'],amount_after=proposal['amount'] if proposal else None,
                error=error,renamed=bool(rename),choices=choices)
    report['totals']=[dict(label=before[2],before=before[6],after=after[6]) for before,after in zip(base['rows'],proposal['rows']) if before[0] in ('sub','total')] if proposal else []
    return dict(original=base,proposal=proposal,report=report)
