'use strict';
const ui=(()=>{
 const by=id=>document.getElementById(id),prep=document.body.dataset.page==='prepare',archive=['history','spk','projects','dashboard','akun'].includes(document.body.dataset.page);
 const user=window.BII_CONFIG.user;
 document.body.dataset.role=user.role;
 for(const id of ['spkCV','cv','companyFilter','dashboardCV']){
  if(by(id))for(const option of [...by(id).options])if(option.value&&!user.cvs.includes(option.value))option.remove();
 }
 if(user.cvs.length===1&&by('cvToggle'))by('cvToggle').hidden=true;
 const paths={
  spk:'M5 3h14v18H5zM8 8l1 1 2-2m2 1h3m-8 5 1 1 2-2m2 1h3M8 17h8',
  history:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2',
  search:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0Zm-2 6 6 6',
  refresh:'M3 10a9 9 0 0 1 15-5l3 3M21 3v5h-5M21 14a9 9 0 0 1-15 5l-3-3M3 21v-5h5',
  rab:'M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM8 7h8M8 11h1m3 0h1m3 0h.1M8 15h1m3 0h1m3 0h.1M8 18h1m3 0h1m3 0h.1',
  folder:'M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Zm0 3h18',
  letter:'M3 5h18v14H3zM3 6l9 7 9-7',
  merge:'M13 3h5l3 3v10h-4M18 3v4h3M3 8h8l4 4v9H3zM11 8v4h4M6.5 16h5',
  master:'M3 4h18v16H3zM3 9h18M3 14.5h18M10 9v11',
  register:'M9 4H6a2 2 0 0 0-2 2v14h16V6a2 2 0 0 0-2-2h-3M9 2h6v5H9zM8 12h8M8 16h6',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 4.7 2.5Q12 12.4 12 14m0 3h.1',
  info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6M12 7h.01',
  pin:'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 0-6 0 3 3 0 1 0 6 0',
  copy:'M8 8h12v13H8zM4 16V3h11',down:'M6 9l6 6 6-6',right:'M9 6l6 6-6 6',close:'M6 6l12 12M6 18 18 6',
  upload:'M12 16V3m-5 5 5-5 5 5M4 14v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5',
  shield:'M12 2 3.5 5v6q0 7 8.5 11 8.5-4 8.5-11V5zM8 12l3 3 5-6',
  plus:'M12 5v14M5 12h14',menu:'M3 6h18M3 12h18M3 18h18',
  building:'M4 21V4l10-2v19M2 21h20M14 9h6v12M8 7h2M8 11h2M8 15h2',
  check:'M4 12l5 5L20 6',home:'M3 10 12 3l9 7v11h-7v-7h-4v7H3z',
  pen:'M3 21l5-1L21 7l-4-4L4 16zM14 6l4 4',
  sort:'M8 4v16m-4-4 4 4 4-4M16 20V4l4 4m-4-4-4 4'
 };
 const icon=k=>'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="'+paths[k]+'"/></svg>';
 const pages={
  dashboard:['Dashboard','Pantau progres pekerjaan dan tindak lanjut setiap SPK.','home'],
  akun:[user.role==='super'?'Pengguna & akses':'Akun saya','Kelola akun dan keamanan akses aplikasi.','register'],
  projects:['Pekerjaan','Daftar ini mengikuti SPK Belum DED. Pilih SPK untuk melanjutkan pekerjaan.','folder'],
  spk:['SPK Belum DED','Kelola daftar terbaru dan pilih SPK untuk membuat berkas pekerjaan.','spk'],
  history:['Riwayat berkas','Temukan dan buka kembali dokumen yang sudah dibuat.','history'],
  rab:['Editor RAB','Susun rincian biaya dan hitung volume pekerjaan.','rab'],
  paket:['Berkas pekerjaan','Satukan desain, dokumentasi lapangan, dan bon ke dalam satu PDF.','folder'],
  excel:['Surat penawaran','Siapkan BOQ dan surat penawaran dari berkas pekerjaan.','letter'],
  gabung:['Gabung PDF','Gabungkan berkas pekerjaan, surat penawaran, dan BOQ menjadi satu PDF.','merge'],
  master:['Master Harga','Kelola daftar harga satuan untuk penyusunan RAB.','master']
 };
 const nav=(id,key,href)=>'<a id="'+id+'" href="'+href+'">'+icon(pages[key][2])+pages[key][0]+'</a>';
 document.body.insertAdjacentHTML('afterbegin',`
 <div id="veil" hidden></div>
 <aside id="side" aria-label="Menu utama">
  <a class="brand" href="/"><svg width="37" height="37" viewBox="0 0 40 40" aria-hidden="true"><path fill="#5aebc4" d="M3 11 20 2l17 9-17 9z"/><path fill="#22c9aa" d="M3 17l17 9 17-9v6l-17 9-17-9z"/><path fill="#92ffe2" d="M3 27l17 9 17-9v4l-17 9-17-9z"/></svg><span>BII<span> Dokumen</span></span></a>
  <div class="nav-set"><small>Ruang kerja</small>
   ${nav('tabDashboard','dashboard','/dashboard')}
   ${nav('tabSpk','spk','/spk')}
   ${nav('tabProjects','projects','/pekerjaan')}
   ${nav('tabRab','rab','/persiapan#rab')}${nav('tabPaket','paket','/persiapan#paket')}${nav('tabSurat','excel','/#excel')}${nav('tabGabung','gabung','/#gabung')}
  </div>
  <div class="nav-set"><small>Pengelolaan</small>
   ${nav('tabHistory','history','/riwayat')}
   ${nav('tabMaster','master','/persiapan#master')}
   ${nav('tabAkun','akun','/akun')}
   <a id="openRegister" href="/#register">${icon('register')}Register surat</a>
  </div>
  <div class="scape" aria-hidden="true">
  <svg viewBox="0 0 260 180" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linejoin="round">
   <path opacity=".42" d="M0 113h15V96h12v17h8V80h16v36h23v-12h9V79h16v35h6V94h8V73h10v43h12V90h14v25h9V74h12V65h12v38h10V82h18v25h13V90h19v16h18M2 130h257M20 136h50m50 3h61m20 1h45M39 148h110m18 5h44M14 159h39m3 10h63m100-13h25"/>
   <circle cx="142" cy="72" r="46" opacity=".35"/><path d="M-8 115Q90 107 268 122v6Q102 113-8 121zM67 111 72 22h4l4 89M196 117l6-80h4l4 81M65 119v12h16v-12m115 6v9h15v-8"/>
   <path stroke-width=".9" d="m72 28-80 87m79-74-63 72m62-59-44 59m44-46-28 45m28-30-12 29m18-83 74 87M77 42l55 71M77 56l39 57M78 71l23 41m-22-25 10 25m113-71-59 73m58-60-42 61m41-47-28 47m27-33-14 34m21-75 58 82m-57-67 44 65m-43-48 28 47m-28-31 14 30"/>
  </svg></div>
  <div class="local"></div>
 </aside>
 <dialog id="helpDialog"><div class="dialog-title"><h2>Panduan singkat</h2><button class="icon-button" data-close aria-label="Tutup">${icon('close')}</button></div><ol id="helpText"></ol></dialog>`);
 const currentProject=new URLSearchParams(location.search).get('project');
 if(currentProject&&/^[0-9]+$/.test(currentProject)){
  by('tabRab').href='/persiapan?project='+currentProject+'#rab';
  by('tabPaket').href='/persiapan?project='+currentProject+'#paket';
  by('tabSurat').href='/?project='+currentProject+'#excel';
 }
 document.querySelector('.brand').href='/dashboard';
 const local=document.querySelector('#side .local');
 local.replaceChildren();
 const me=document.createElement('a');me.href='/akun';me.textContent=user.name;
 me.title=user.username+' · '+user.cvs.join(', ');
 const logout=document.createElement('button');logout.textContent='Keluar';
 logout.onclick=async()=>{
  if(!confirm('Keluar dari aplikasi? Pastikan perubahan sudah disimpan.'))return;
  const r=await fetch('/logout',{method:'POST',headers:{'X-BII':window.BII_TOKEN},body:'{}'});
  if(r.ok||r.status===401)location.replace('/login');
 };
 local.append(me,logout);
 const nativeFetch=window.fetch.bind(window);
 window.fetch=async(...args)=>{
  const r=await nativeFetch(...args);
  if(r.status===401)location.replace('/login');
  return r;
 };
 window.addEventListener('pageshow',e=>{if(e.persisted)location.reload();});
 const top=by('topbar');
 top.insertAdjacentHTML('afterbegin','<button id="menuBtn" aria-label="Buka menu" aria-expanded="false">'+icon('menu')+'</button><span class="crumb">'+icon('home')+'<span id="parentTitle"></span>'+icon('right')+'<b id="here"></b></span>');
 const menu=visible=>{
  by('side').classList.toggle('visible',visible);by('veil').hidden=!visible;
  by('menuBtn').setAttribute('aria-expanded',String(visible));
  if(visible)by('side').querySelector('.brand').focus();
 };
 by('menuBtn').onclick=()=>menu(true);by('veil').onclick=()=>menu(false);
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){menu(false);if(by('company'))by('company').open=false;}});
 by('side').addEventListener('click',()=>menu(false));
 document.addEventListener('click',e=>{if(by('company')&&!e.target.closest('#company'))by('company').open=false;});
 document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
 document.querySelectorAll('[data-close]').forEach(el=>el.onclick=()=>el.closest('dialog').close());
 let browser;
 async function openFolder(route,data={}){
  const response=await fetch('/'+route,{method:'POST',headers:{'X-BII':window.BII_TOKEN},body:JSON.stringify(data)});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'Gagal membaca folder.');
  if(!result.entries)return;
  if(!browser){
   browser=document.createElement('dialog');browser.id='fileBrowser';
   browser.innerHTML='<div class="dialog-title"><h2>Berkas</h2><button>Tutup</button></div><div class="folder-bar"><button>↑ Naik</button><b></b></div><input type="search" placeholder="Cari dalam folder ini" aria-label="Cari dalam folder"><p class="hint" role="status"></p><div class="folder-list"></div>';
   document.body.append(browser);browser.querySelector('button').onclick=()=>browser.close();
  }
  const parent=browser.querySelector('.folder-bar button'),query=browser.querySelector('input');
  const status=browser.querySelector('p'),list=browser.querySelector('.folder-list');
  async function visit(path){
   browser.inert=true;
   try{await openFolder('berkas/folder',{area:result.area,path});}
   catch(e){status.textContent=e.message;}finally{browser.inert=false;}
  }
  parent.hidden=result.parent===null;parent.onclick=()=>visit(result.parent);
  browser.querySelector('b').textContent=({arsip:'Arsip SPK',hasil:'Hasil','siap-print':'Gabungan'})[result.area]+(result.path?' / '+result.path:'');
  function show(){
   const matches=result.entries.filter(e=>e.name.toLowerCase().includes(query.value.trim().toLowerCase()));
   status.textContent=matches.length+' entri';list.replaceChildren();
   for(const entry of matches){
    const row=document.createElement('div'),name=document.createElement(entry.url?'a':'button');
    name.textContent=entry.name;row.append(name);
    if(entry.url){
     name.href=entry.url;name.target='_blank';name.rel='noopener';
     const save=document.createElement('a');save.href=entry.url;save.download=entry.name;
     save.textContent='Unduh · '+Math.ceil(entry.size/1024).toLocaleString('id-ID')+' KB';row.append(save);
    }else{
     name.onclick=()=>visit(entry.path);name.insertAdjacentHTML('afterbegin',icon('folder'));
    }
    list.append(row);
   }
  }
  query.value='';query.oninput=show;show();list.scrollTop=0;
  if(!browser.open)browser.showModal();
 }
 document.querySelectorAll('[data-collection]').forEach(button=>button.onclick=async()=>{
  const status=by('collectionStatus');
  try{
   await openFolder('gabungan/folder');
   status.textContent='';
  }catch(error){status.textContent=error.message;}
 });
 if(prep||archive){by('openRegister').target='_blank';by('openRegister').rel='noopener';}
 else{
  by('openRegister').onclick=e=>{e.preventDefault();by('register').showModal();};
  if(location.hash==='#register')by('register').showModal();
  by('register').onclose=()=>{if(location.hash==='#register')history.replaceState(null,'','/');};
  by('copyPath').onclick=async()=>{
   try{await navigator.clipboard.writeText(by('folderPath').innerText);by('copyPath').innerHTML=icon('check');setTimeout(()=>by('copyPath').innerHTML=icon('copy'),1800);}
   catch{window.getSelection().selectAllChildren(by('folderPath'));}
  };
  by('mergeLokasi').addEventListener('input',e=>{
   const name=e.target.value.trim().replace(/[<>:"/\\|?*]/g,' ').replace(/\s+/g,' ').replace(/^[. ]+|[. ]+$/g,'').slice(0,120).trimEnd().replace(/[. ]+$/g,'');
   const safe=/^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(\.|$)/i.test(name)?'Lokasi '+name:/^(pekerjaan|1|boq)$/i.test(name)?name+' - Gabungan':name;
   by('nameHint').textContent=safe?'Hasil gabungan · '+safe+'.pdf':'Nama PDF gabungan mengikuti lokasi ini.';
  });
 }
 const guides={
  dashboard:['Pilih CV atau tekan angka untuk melihat SPK terkait.','Periksa gabungan sebelum menyetujui. Catatan input SIGAP diisi manual untuk setiap versi.'],
  akun:['Gunakan akun masing-masing. Ubah kata sandi dari halaman ini.','Super Admin dapat memilih CV, menugaskan Designer dan menonaktifkan akun.'],
  projects:['Pilih satu SPK untuk melihat berkas, RAB, surat dan gabungannya.','Simpan draf sebelum keluar dari editor. Tombol langkah berikutnya mengikuti berkas yang sudah tersimpan.','Buka riwayat versi untuk melihat berkas sebelumnya. Status input SIGAP tetap perlu diperiksa di SIGAP.'],
  spk:['Pilih CV lalu klik Perbarui SPK. Unggah daftar.csv dari SIGAP-Bot, tempel tabel, atau ketik satu SPK.','Periksa perubahan lalu simpan. Centang daftar lengkap hanya jika semua halaman Belum DED sudah berhasil diambil. SPK yang tidak tercantum akan disembunyikan dari daftar aktif. Dokumen tetap ada.','Cari nomor SPK, SA, nama pekerjaan atau alamat. Pilih Buat RAB atau Gabung PDF untuk memakai data tersebut.'],
  history:['Hasil di folder Hasil dan Penawaran Awal Abhinaya dikelompokkan per proses. Folder sementara tidak ditampilkan.','Cari nama berkas, pekerjaan, lokasi, atau nomor SPK jika tersedia. Filter Gabung PDF juga mencakup gabungan yang dibuat lewat Surat penawaran.','Klik nama PDF untuk membukanya atau nama berkas lain untuk mengunduh. Klik Buka folder untuk melihat semua berkas di komputer. Gunakan Muat ulang setelah memindahkan atau membuat berkas.'],
  gabung:['Pilih atau seret satu PDF ke setiap kotak sesuai judulnya. Urutan berkas tetap sama meskipun dipilih secara acak.','Isi lokasi pekerjaan untuk memberi nama PDF gabungan.','Klik Gabungkan PDF. Folder baru memuat tiga berkas sumber dan satu hasil gabungan.'],
  excel:['Pilih sumber RAB Excel atau BOQ PDF. Tambahkan PDF pekerjaan jika ingin sekaligus membuat gabungan.','Periksa rincian biaya, lokasi, CV, serta nomor dan tanggal SPK.','Untuk surat baru, atur koneksi Google Sheets di Register surat. Cetak ulang menggunakan nomor lama.'],
  paket:['Pilih desain, foto atau bon sesuai kebutuhan. Setiap bagian bersifat opsional. Ekspor gambar AutoCAD ke PDF dahulu.','Untuk foto dokumentasi, pilih atau ketik judul tebal lalu tambahkan subjudul bila perlu. Atur ukuran untuk semua foto atau buka Ukuran khusus pada satu foto.','Klik Pratinjau dokumentasi untuk memeriksa bingkai dan teks sebelum membuat Pekerjaan.pdf.'],
  master:['Cari item dengan nama, diameter, atau material. Gunakan filter kelompok untuk membedakan pengadaan dan pemasangan.','Gunakan Ubah harga atau Item baru. Harga lama pada draf tidak ikut berubah.','Di Editor RAB, klik Tambah baris lalu ketik uraian. Pilih saran untuk mengisi satuan dan harga. Untuk item baru, pilih Tambah ke Master Harga di bawah uraian.']
 };
 function mode(name){
  const key=['pdf','contoh'].includes(name)?'excel':name;
  const [title,description]=pages[key];document.title=title+' · BII Dokumen';
  document.body.dataset.mode=name;by('pageTitle').textContent=by('here').textContent=title;
  by('parentTitle').textContent=key==='master'||key==='history'?'Pengelolaan':'Ruang kerja';
  by('subtitle').textContent=description;
  for(const [id,k] of [['tabDashboard','dashboard'],['tabAkun','akun']])by(id).classList.toggle('active',key===k);
  for(const [id,page] of Object.entries({tabSpk:'spk',tabProjects:'projects',tabRab:'rab',tabPaket:'paket',tabMaster:'master',tabGabung:'gabung',tabSurat:'excel',tabHistory:'history'})){
   const a=by(id);a.classList.toggle('active',page===key);
   if(page===key)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
  }
  const help=document.querySelector('[data-help]');help.hidden=key==='rab';
  help.onclick=()=>{
   by('helpText').replaceChildren(...guides[key].map(t=>{const li=document.createElement('li');li.textContent=t;return li;}));
   by('helpDialog').showModal();
  };
  if(archive)return;
  if(prep){by('rabActions').hidden=key!=='rab';return;}
  by('sourceModes').hidden=key!=='excel';
  by('sourceTip').hidden=key!=='gabung';
  by('step').textContent=name==='contoh'?'Pilih contoh':key==='excel'?'1 · Berkas sumber':'Berkas sumber';
  by('nameHint').textContent='Nama PDF gabungan mengikuti lokasi ini.';
 }
 function onSpkChange(reload){
  if(window.BroadcastChannel){
   const channel=new BroadcastChannel('spk');
   channel.onmessage=event=>{if(user.cvs.includes(event.data))reload();};
  }else{
   document.addEventListener('visibilitychange',()=>{if(!document.hidden)reload();});
  }
 }
 if(archive)return {mode,icon,onSpkChange,openFolder};
 function artwork(i){
  const [c,pale]=[['#4280ed','#dfedff'],['#ed8953','#ffeadb'],['#11a98a','#d4f6ee']][i];
  const drawings=[
   '<path d="M37 50V24h7l7 4 7-4 7 4v22l-7-4-7 4-7-4-7 4zm7-26v22m14-22v22" stroke-opacity=".48"/><path d="m38 41 7-6 6 3 11-8" stroke-width="2.5"/><circle cx="51" cy="38" r="2.3" fill="white"/>',
   '<path d="M37 26h13M37 32h23M37 38h18M37 52h25" stroke-width="2.4"/><path d="M41 49q10-14 5-3t6-1q2 6 7 0"/>',
   '<rect x="36" y="26" rx="1" width="28" height="24"/><path d="M36 32h28M36 38h28M36 44h28M45 32v18M55 32v18"/><path d="M36 29h28" stroke-width="5"/>'
  ][i];
  return `<svg class="art" viewBox="0 0 100 76" aria-hidden="true" fill="none" stroke="${c}" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.7">
   <ellipse cx="50" cy="41" rx="42" ry="29" fill="${pale}" stroke="none"/>
   <path d="M12 23h7m-3.5-3.5v7M80 53h8m-4-4v8" opacity=".72"/><circle cx="84" cy="25" r="2" opacity=".5"/>
   <rect x="26" y="14" width="43" height="52" rx="5" fill="${pale}" transform="rotate(-12 47 40)"/>
   <path d="M34 8h23l15 15v35a5 5 0 0 1-5 5H34a5 5 0 0 1-5-5V13a5 5 0 0 1 5-5Z" fill="white" stroke-width="2"/>
   <path d="M57 8v11q0 4 4 4h11Z" fill="${pale}"/>${drawings}</svg>`;
 }
 const inputs=prep?['designFiles','documentationFiles','voucherFiles']:['job','letter','file'];
 inputs.forEach((id,i)=>{
  const input=by(id),label=input.parentElement;label.classList.add('drop');
  const text=label.querySelector('span');text.classList.add('drop-title');
  input.setAttribute('aria-label',text.textContent);
  label.insertAdjacentHTML('afterbegin','<span class="order">0'+(i+1)+'</span>'+artwork(i));
  label.insertAdjacentHTML('beforeend','<span class="file-name"></span><span class="prompt"><strong>Pilih berkas</strong> atau seret ke sini</span><small class="types">'+(prep?'PDF, JPG, PNG':'PDF')+'</small>');
  const remove=document.createElement('button');remove.className='remove icon-button';remove.innerHTML=icon('close');remove.hidden=true;remove.setAttribute('aria-label','Hapus '+text.textContent);
  remove.onclick=e=>{e.preventDefault();input.value='';input.dispatchEvent(new Event('change',{bubbles:true}));};
  label.append(remove);
  label.ondragover=e=>{e.preventDefault();if(!input.disabled)label.classList.add('over');};
  label.ondragleave=()=>label.classList.remove('over');
  label.ondrop=e=>{
   e.preventDefault();label.classList.remove('over');
   if(input.disabled)return;
   const f=e.dataTransfer.files;if(!f.length)return;
   if(!input.multiple&&f.length!==1){by('message').textContent='Seret satu berkas ke setiap kotak.';return;}
   input.files=f;input.dispatchEvent(new Event('change',{bubbles:true}));
  };
 });
 function files(current,name){
  for(const id of inputs){
   const input=by(id),box=input.parentElement,ready=!!current[id];
   box.classList.toggle('ready',ready);box.querySelector('.remove').hidden=!ready;
   box.querySelector('.file-name').textContent=ready?(input.files[0]?.name||(id==='file'?(name==='excel'?'RAB.xlsx':'BOQ.pdf'):id==='letter'?'1.pdf':'Pekerjaan.pdf')):'';
   box.querySelector('.types').textContent=ready?'Klik untuk mengganti':id==='file'&&name==='excel'?'XLSX, XLSM':'PDF';
   box.querySelector('.order').textContent=ready?'✓':(id==='file'&&name!=='gabung'?'02':'0'+(inputs.indexOf(id)+1));
   input.setAttribute('aria-label',box.querySelector('.drop-title').textContent);
  }
  const n=inputs.filter(id=>current[id]).length;
  by('progress').hidden=name!=='gabung';
  by('progress').innerHTML='<span>'+n+' dari 3 berkas</span>'+'<i class="filled"></i>'.repeat(n)+'<i></i>'.repeat(3-n);
 }
 async function confirmReview(result){
  const dlg=document.createElement('dialog');
  dlg.innerHTML='<h2>Periksa sebelum menyimpan</h2><div class="review-body"></div><label>Alasan revisi atau konfirmasi<textarea rows="3" maxlength="1000" required placeholder="Jelaskan perubahan atau hasil pemeriksaan"></textarea></label><div class="action-row"><button>Kembali</button><button class="primary">Konfirmasi dan lanjutkan</button></div>';
  const box=dlg.querySelector('.review-body'),note=dlg.querySelector('textarea');
  for(const t of [...result.warnings,...result.changes]){const p=document.createElement('p');p.textContent=t;box.append(p);}
  if(!box.children.length)box.textContent='Versi lama tetap tersimpan. Catat alasan revisi ini.';
  document.body.append(dlg);
  return new Promise((resolve,reject)=>{
   dlg.querySelector('button').onclick=()=>dlg.close();
   dlg.querySelector('.primary').onclick=()=>{
    note.setCustomValidity(note.value.trim().length<5?'Tuliskan alasan minimal 5 karakter.':'');
    if(note.reportValidity())dlg.close('ok');
   };
   dlg.onclose=()=>{dlg.remove();if(dlg.returnValue==='ok')resolve({confirmation:result.signature,reason:note.value.trim()});else reject(Error('Penyimpanan dibatalkan. Isian Anda tetap ada.'));};
   dlg.showModal();
  });
 }
 function workbookHeaders(file,cv){
  if(!(file instanceof File)||!/[.](xlsx|xlsm)$/i.test(file.name))return {};
  return {'X-BII-CV':cv,'X-BII-Workbook':encodeURIComponent(file.name)};
 }
 function rememberWorkbook(file,cv,saved){
  if(file instanceof File&&saved.tabs?.length)window.BII_CONFIG.workbooks[cv]={...saved,name:file.name};
 }
 return {mode,files,icon,confirmReview,openFolder,workbookHeaders,rememberWorkbook};
})();
