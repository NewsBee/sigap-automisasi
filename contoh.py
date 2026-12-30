# Salinan teks dua contoh pada tangkapan layar, hanya untuk demonstrasi.
def demo(pulau=True):
    def row(a='',b='',c='',d='',e='',f='',g='',h='',i='',j='',k=''):
        return [a,b,c,d,e,f,g,h,i,j,k]
    def sub(n,amt):return row(j='sub total B. '+str(n),k=amt)
    def item(text,diam,spec,unit,v,price,total):
        return row(d='-',e=text,f=diam,g=spec,h=unit,i=v,j=price,k=total)
    def total(t,v):return row(c=t,k=v)
    def job(n,t):return row(c=str(n)+'.',d=t)
    def prep(n,t,v):return row(b=str(n)+'.',c=t,h='ls',i=1,j=v,k=v)
    rows=[row('NO. RAB',c=':'),row('PEKERJAAN',c=':',d='Perbaikan Pipa Bocor PVC Ø 50 MM' if pulau else 'PERBAIKAN ALIRAN PIPA PVC Ø 50 MM'),
        row('LOKASI',c=':',d='Jl. Contoh Satu (Depan SA. 0000001)' if pulau else 'WILAYAH PONTIANAK SELATAN'),
        row('PERUMDA AIR MINUM TIRTA KHATULISTIWA KOTA PONTIANAK'),
        row('NO.','URAIAN PEKERJAAN.',h='SATUAN.',i='VOLUME.',j='HARGA SATUAN. (Rp.)',k='JUMLAH BIAYA. (Rp.)'),
        row('A.','PEKERJAAN PERSIAPAN'),prep(1,'Mobilisasi Alat Dan Bahan',250000)]
    if not pulau:rows.append(prep(2,'Pompa + Genset',100000))
    rows += [prep(2 if pulau else 3,'Laporan Dan Dokumentasi',150000), total('TOTAL BIAYA - A',400000 if pulau else 500000),
        row('B.','PEKERJAAN PENGADAAN & PEMASANGAN PIPA DAN ACCESSORIES PIPA')]
    if not pulau:rows.append(row(b='B1',c='Lokasi Jl. Contoh Dua Depan SA. 0000002'))
    rows += [job(1,'Pengadaan Pipa Dan Accessories')]
    if pulau:rows+=[item('Giboult Joint','Ø50','CI/MJ','buah',1,0,0)]
    else:rows+=[item('Pipa','Ø90','HDPE','meter',2,0,0),item('Staright Coupling','Ø90','HDPE','buah',2,0,0)]
    rows += [sub(1,0),job(2,'Pekerjaan Galian & Pemasangan Pipa')]
    if pulau:rows.append(item('Pemotongan Pipa','Ø50','PVC','titik',2,1100,2200))
    else:rows += [item('Galian Tanah','','','m³',0.86,123024,105493.08),item('Urugan Tanah','','','m³',0.86,81950,70272.13),
        item('Penempatan Pipa','Ø90','HDPE',"m'",2,3232.17,6464.33),item('Pemotongan Pipa','Ø90','HDPE','titik',2,16040,32080)]
    rows += [sub(2,2200 if pulau else 214309.54),job(3,'Pekerjaan Pemasangan Accesories Pipa'),
             item('Giboult Joint','Ø50','CI/MJ','buah',1,95595.50,95595.50) if pulau else item('Straight Coupling','Ø90','HDPE','buah',2,95595.50,191191),
             sub(3,95595.50 if pulau else 191191)]
    amounts=[97795.50,497795.50,54757.51,552553.01,552553] if pulau else [405500.54,905500.54,99605.06,1005105.60,1005000]
    return rows+[total(t,a) for t,a in zip(['TOTAL BIAYA - B1','TOTAL BIAYA -KESELURUHAN A+B','PPN 11%','TOTAL','DIBULATKAN'],amounts)]
