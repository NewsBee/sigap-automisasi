'use strict';
const $=id=>document.getElementById(id),first=window.BII_CONFIG.setup;
if(first){
 $('setup').value=new URLSearchParams(location.hash.slice(1)).get('setup')||'';
 history.replaceState(null,'','/login');
 $('title').textContent='Buat Super Admin';
 $('tip').textContent='Akun pertama mengatur kedua CV. Gunakan kata sandi minimal 12 karakter.'+(!$('setup').value?(window.BII_CONFIG.desktop?' Lihat kode penyiapan di terminal BII.':' Minta kode penyiapan dari pengelola server.'):'');
 $('nameLabel').hidden=$('repeatLabel').hidden=false;
 $('setupLabel').hidden=!!$('setup').value;
 $('name').required=$('repeat').required=true;
 $('password').autocomplete='new-password';
 $('password').minLength=12;
 $('submit').textContent='Buat akun dan masuk';
}
$('login').onsubmit=async e=>{
 e.preventDefault();$('error').textContent='';$('submit').disabled=true;
 try{
  if(first&&$('password').value!==$('repeat').value)throw Error('Kedua kata sandi belum sama.');
  const res=await fetch('/login',{method:'POST',headers:{'X-BII':window.BII_TOKEN},body:JSON.stringify(
   Object.fromEntries(['username','name','password','setup'].map(k=>[k,$(k).value])))});
  if(!res.ok)throw Error((await res.json()).error||'Muat ulang halaman.');
  location.replace('/dashboard');
 }catch(err){$('error').textContent=err.message;if(first)$('setupLabel').hidden=false;}
 finally{$('submit').disabled=false;}
};
