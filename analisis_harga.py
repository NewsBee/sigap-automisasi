"""Bangun referensi dan laporan dari seluruh sheet RAB, tanpa mengubah sumber."""
import argparse
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from koreksi import build_catalog, identity, price_key, diameter, material, extract, FinancialFormulas
from dokumen import angka, idr

def analyse(source,catalog_path,report_path):
    catalog=build_catalog(source)
    prices=defaultdict(list)
    for entry in catalog['entries']:prices[identity(entry)].append(entry)
    conflicts={key:entries for key,entries in prices.items() if len(entries)>1}
    unit_groups=defaultdict(list)
    for entry in catalog['entries']:unit_groups[identity(entry)[:-1]].append(entry)
    unit_conflicts=[group for group in unit_groups.values() if len({e['unit'] for e in group})>1]
    findings=[];formula_errors=[]
    cached=load_workbook(source,read_only=True,data_only=True,keep_links=False)
    formulas=load_workbook(source,read_only=True,data_only=False,keep_links=False)
    try:
        for sheet in cached:
            values=[list(r) for r in sheet.iter_rows(max_row=min(sheet.max_row,5000),max_col=11,values_only=True)]
            try:data,items=extract(values)
            except ValueError:continue
            raw=[list(r) for r in formulas[sheet.title].iter_rows(max_row=len(values),max_col=11,values_only=True)]
            calc=FinancialFormulas(values,raw)
            for row,number in zip(data['rows'],data['source_rows']):
                if row[0] not in ('item','sub','total'):continue
                try:
                    evaluated=calc.cell('K'+str(number))
                    if abs(evaluated-angka(values[number-1][10]))>Decimal('.02'):
                        findings.append([sheet.title,number,'Rumus vs nilai tersimpan',row[2],idr(values[number-1][10]),idr(evaluated)])
                except ValueError as error:
                    formula_errors.append([sheet.title,number,str(error)])
            for item in items:
                if abs(Decimal(item['volume'])*Decimal(item['price'])-Decimal(item['amount']))>Decimal('.02'):
                    findings.append([sheet.title,item['row'],'Volume × harga vs jumlah',item['label'],idr(Decimal(item['amount'])),idr(Decimal(item['volume'])*Decimal(item['price']))])
                d=diameter(item['spec']);title_d=diameter(data['nama'])
                if d and title_d and d!=title_d:
                    findings.append([sheet.title,item['row'],'Diameter rincian vs judul RAB (perlu SPK)',item['label'],'Ø'+d,'Ø'+title_d])
                if item['name'].casefold() in ('pipa','pemotongan pipa','penempatan pipa'):
                    a,b=material(item['material']),material(data['nama'])
                    if a and b and a!=b:findings.append([sheet.title,item['row'],'Material rincian vs judul RAB (perlu SPK)',item['label'],a,b])
    finally:cached.close();formulas.close()
    catalog_path.write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    wb=Workbook();wb.remove(wb.active)
    def table(name,headers,rows,widths):
        sheet=wb.create_sheet(name);sheet.append(headers)
        for row in rows:sheet.append(row)
        sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
        for cell in sheet[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='086D68')
        for col,width in zip(sheet.iter_cols(),widths):
            sheet.column_dimensions[col[0].column_letter].width=width
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment=Alignment(vertical='top',wrap_text=True)
                if isinstance(cell.value,float):cell.number_format='#,##0.00'
                elif isinstance(cell.value,str) and cell.value.startswith('='):cell.data_type='s'
        return sheet
    table('Baca dulu',['Topik','Keterangan'],[
        ['Sumber',source.name],['Cakupan',f"{len(catalog['sheets'])} sheet terbaca; {len(catalog['items'])} baris biaya; {len(catalog['entries'])} varian harga; {len(conflicts)} spesifikasi memiliki variasi harga."],
        ['Arti harga','Harga historis pada RAB, bukan penetapan harga resmi atau harga terbaru. Frekuensi bukan bukti kebenaran.'],
        ['Pengelompokan','Kelompok pekerjaan, nama item, diameter, material, satuan. Pengadaan dan pemasangan dipisahkan.'],
        ['Nilai nol','Harga Rp0 dipertahankan. Jangan mengganti material yang disediakan dengan biaya pembelian tanpa dasar.'],
        ['Temuan spesifikasi','Perbedaan terhadap judul RAB adalah sinyal pemeriksaan, bukan kesalahan SPK yang sudah terbukti. Sheet berisi beberapa diameter/lokasi bisa sah.'],
        ['Pembulatan','126 sheet sumber memakai ROUNDDOWN(TOTAL,-3). Aplikasi mempertahankan kebiasaan sebelumnya: TOTAL dibulatkan ke bawah per rupiah.'],
        ['Koreksi','Hanya diterapkan setelah konfirmasi; volume asli dan ketelitian harga dipertahankan. Jumlah biaya, subtotal, pajak sesuai rumus sumber, total dan terbilang diperbarui.'],
        ['Keterbatasan','Judul tidak menentukan volume, jumlah aksesori, ukuran cabang/reducer atau lokasi. Rumus tidak didukung dan referensi yang tidak tersedia memerlukan pemeriksaan manual.'],
        ['Rumus tak terbaca',str(len(formula_errors))],['Sheet gagal dibaca',str(len(catalog['failures']))]
    ],[26,115])
    table('Ringkasan Sheet',['Sheet','Status','Judul RAB','Lokasi','Jumlah item','Total aplikasi (Rp)','Pembulatan sumber (Rp)'],
          [[s[k] for k in ('sheet','state','title','location','items','amount','rounded')] for s in catalog['sheets']],[36,12,65,70,16,24,25])
    headers=['Kelompok','Item','Ukuran','Material','Satuan','Harga satuan (Rp)','Jumlah kemunculan','Sheet & sel sumber']
    def entry_row(entry):return [entry['group'],entry['name'],entry['spec'],entry['material'],entry['unit'],float(entry['price']),len(entry['sources']),'; '.join(s['sheet']+'!'+s['cell'] for s in entry['sources'])]
    table('Daftar Harga',headers,[entry_row(e) for e in catalog['entries']],[48,36,22,18,14,23,20,110])
    table('Variasi Harga',headers,[entry_row(e) for group in conflicts.values() for e in group],[48,36,22,18,14,23,20,110])
    table('Variasi Satuan',headers,[entry_row(e) for group in unit_conflicts for e in group],[48,36,22,18,14,23,20,110])
    table('Seluruh Item',['Sheet','Baris','Kelompok','Item','Ukuran','Material','Satuan','Volume asli','Harga satuan (Rp)','Jumlah biaya (Rp)'],
          [[i['sheet'],i['row'],i['group'],i['name'],i['spec'],i['material'],i['unit'],float(i['volume']),float(i['price']),float(i['amount'])] for i in catalog['items']],[36,10,48,36,22,18,14,20,23,25])
    table('Temuan',['Sheet','Baris','Pemeriksaan','Item','Nilai rincian / tersimpan','Pembanding'],findings,[36,10,52,65,28,28])
    table('Tidak Terbaca',['Sheet','Baris','Pesan'],formula_errors+[[s['sheet'],'',s['error']] for s in catalog['failures']],[40,10,110])
    wb.save(report_path)
    summary={'sheets':len(catalog['sheets']),'items':len(catalog['items']),'variants':len(catalog['entries']),
             'conflicts':len(conflicts),'unit_conflicts':len(unit_conflicts),'findings':len(findings),'formula_errors':len(formula_errors),'failed_sheets':len(catalog['failures'])}
    return catalog,summary

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--catalog',type=Path,default=Path(__file__).with_name('harga_rab_oktober.json'))
    parser.add_argument('--report',type=Path,default=Path(__file__).with_name('Analisis Harga RAB Oktober.xlsx'))
    args=parser.parse_args()
    _,summary=analyse(args.source,args.catalog,args.report)
    print(json.dumps(summary));print(args.report)
