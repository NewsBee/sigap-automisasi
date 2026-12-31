# Memasang SIGAP Automisasi di VPS Ubuntu 24.04

Mulai dengan simulasi melalui SSH. Cara ini bisa dipakai sebelum domain siap. Setelah simulasi berhasil, siapkan lingkungan terpisah untuk memeriksa templat kantor. Pemindahan riwayat Windows dan integrasi SIGAP-Bot merupakan pekerjaan tersendiri.

## 1. Persiapan VPS

Siapkan alamat IPv4 VPS, akun SSH dengan akses sudo dan kunci SSH. Contoh memakai port SSH 22. Ganti `USER_VPS` dan `IP_VPS` sesuai akun Anda. Di PowerShell Windows jalankan perintah berikut.

```powershell
ssh USER_VPS@IP_VPS
```

Periksa sidik jari host saat pertama kali terhubung. Di terminal Ubuntu, periksa ruang disk dan perangkat lunak yang sudah ada.

```bash
df -h /
free -h
sudo apt update
sudo apt install -y git python3-venv curl ca-certificates
sudo docker version
sudo docker compose version
```

Jika Docker belum tersedia, ikuti bagian [Install using the apt repository untuk Ubuntu](https://docs.docker.com/engine/install/ubuntu/#install-using-the-apt-repository) sampai Docker Engine, Buildx dan plugin Compose terpasang. Cek ulang dua perintah terakhir. Pada VPS yang sudah dipakai layanan lain, periksa instalasi dan port sebelum mengubah paket.

Compose akan menjalankan FastAPI, LibreOffice dan MySQL 8.4. Biarkan port 8080 dan 3306 tertutup dari internet. Pastikan akses SSH tetap tersedia. Untuk simulasi, gunakan terminal Ubuntu dengan akun yang sama dari awal sampai akhir.

## 2. Uji tanpa data kantor

Periksa dahulu `sudo docker compose ls -a`, `sudo docker volume ls` dan `sudo ss -ltn`. Gunakan nama proyek baru dan pastikan port 8080 kosong. Perintah berikut untuk instalasi pertama.

```bash
git clone https://github.com/NewsBee/sigap-automisasi.git ~/sigap-uji
cd ~/sigap-uji
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python siapkan_server.py --demo
sudo docker compose config --quiet
sudo docker compose up -d --build --wait
sudo docker compose ps
curl -fsS http://127.0.0.1:8080/healthz
sudo docker compose exec -T app python UJI_DOKUMEN.py
sudo docker compose exec -T app cat /data/.setup
```

Kedua layanan harus berstatus `healthy`. Pemeriksaan kesehatan harus mengembalikan `{"ok":true}`. Baris terakhir menampilkan kode pembuatan Super Admin. Simpan kode ini secara privat. Setelah akun pertama dibuat, berkas kode dihapus. Jika layanan dimulai ulang sebelum pendaftaran, baca kode terbaru.

Buka PowerShell kedua di Windows. Pertahankan jendela ini selama pengujian.

```powershell
ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 USER_VPS@IP_VPS
```

Buka [http://127.0.0.1:8080](http://127.0.0.1:8080) di laptop. Ketik alamat tersebut persis agar pemeriksaan Host sesuai. Buat Super Admin, periksa SPK contoh, buat RAB dan unduh PDF. Ikuti [pemeriksaan dua CV](SERVER.md#2-periksa-dokumen-dua-cv). Jangan hubungkan register kantor pada simulasi.

Jika gagal, jalankan `sudo docker compose logs --tail 60 app db` dari folder proyek. Setelah selesai, hentikan simulasi agar port tersedia untuk lingkungan berikutnya.

```bash
cd ~/sigap-uji
sudo docker compose down
```

Jangan tambahkan `-v` karena opsi tersebut menghapus volume.

## 3. Siapkan templat kantor pada database baru

Gunakan nama proyek berbeda agar MySQL dan arsip simulasi tetap terpisah. Pastikan nama `sigap-kantor` belum digunakan. Jalankan di Ubuntu.

```bash
git clone https://github.com/NewsBee/sigap-automisasi.git ~/sigap-kantor
cd ~/sigap-kantor
printf '%s\n' 'COMPOSE_PROJECT_NAME=sigap-kantor' > .env
python3 siapkan_server.py
```

Skrip membuat `server-local/config/` dan `server-local/secrets/`. Simpan cadangan privat folder kunci. Jangan membuat kunci pengganti untuk volume lama. Tanpa opsi `--demo`, skrip persiapan hanya memerlukan Python bawaan.

| Berkas di laptop | Kegunaan |
| --- | --- |
| `bii.local.json` | Nama direktur untuk dua CV dan pengaturan register. Contoh strukturnya ada di `bii.example.json`. |
| `harga_rab_oktober.json` | Katalog awal untuk Master Harga dan koreksi. Perubahan harga di MySQL lama memerlukan migrasi. |
| `Surat-BII.docx` | Templat surat BII dengan penanda asli. |
| `Surat-AA.docx` | Templat surat Abhinaya dengan penanda asli. |

Jalankan PowerShell dari folder aplikasi di laptop. Kirim hanya empat berkas ini.

```powershell
scp .\bii.local.json .\harga_rab_oktober.json .\Surat-BII.docx .\Surat-AA.docx USER_VPS@IP_VPS:sigap-kantor/server-local/config/
```

Opsional, `spk_bii.csv` bisa dipakai untuk mengisi daftar BII pertama. Untuk memakai data terbaru, impor daftar masing-masing CV dari menu SPK. Bila lisensi mengizinkan, pasang `ARIALN.TTF` dan `ARIALNB.TTF` di `server-local/config/fonts/`. Jangan mengirim folder virtual Python, kunci Windows, direktori mentah MySQL atau seluruh folder kerja.

Di Ubuntu jalankan pemeriksaan dan mulai aplikasi.

```bash
cd ~/sigap-kantor
chmod 700 server-local server-local/secrets
chmod 644 server-local/config/{bii.local.json,harga_rab_oktober.json,Surat-BII.docx,Surat-AA.docx}
sudo docker compose config --quiet
sudo docker compose up -d --build --wait
sudo docker compose exec -T app python UJI_DOKUMEN.py
sudo docker compose exec -T app cat /data/.setup
```

Buka lewat terowongan SSH seperti langkah 2. Pada database baru, buat akun pertama yang berbeda dari simulasi. Jika hendak memindahkan data lama, lakukan pengujian pada lingkungan terpisah dan rencanakan pemulihan sebelum tim mulai memasukkan pekerjaan. Periksa ulang kop, tabel BOQ, posisi tanda tangan dan lampiran sesuai [panduan cetak](SERVER.md). Jangan gunakan dua sistem untuk menerbitkan nomor surat yang sama.

## 4. Aktifkan domain dan HTTPS setelah uji privat

Contoh berikut untuk VPS dengan Nginx di host. Ganti semua `rab.example.com` dengan subdomain pilihan kantor. Arahkan DNS A subdomain itu ke IPv4 VPS, pastikan tidak ada AAAA yang mengarah ke server lain, lalu izinkan TCP 80 dan 443 pada firewall. Pertahankan akses SSH. Jangan mengubah domain utama yang dipakai situs lain.

Untuk Ubuntu baru tanpa instalasi Certbot, gunakan [petunjuk Certbot untuk Nginx](https://certbot.eff.org/instructions?os=snap&ws=nginx). Jika sudah terpasang, gunakan instalasi yang ada.

```bash
sudo apt install -y nginx snapd
sudo snap install --classic certbot
sudo nano /etc/nginx/sites-available/sigap-kantor
```

Isi berkas awal berikut agar aplikasi tetap privat selama pembuatan sertifikat.

```nginx
server {
    listen 80;
    server_name rab.example.com;
    location / { return 404; }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/sigap-kantor /etc/nginx/sites-enabled/sigap-kantor
sudo nginx -t && sudo systemctl reload nginx
sudo /snap/bin/certbot --nginx --redirect -d rab.example.com
sudo /snap/bin/certbot renew --dry-run
```

Di `~/sigap-kantor/.env`, pertahankan nama proyek dan tambahkan alamat HTTPS tanpa garis miring akhir.

```dotenv
COMPOSE_PROJECT_NAME=sigap-kantor
BII_ORIGIN=https://rab.example.com
```

Sesudah mengatur akun pertama dan SSL, ubah hanya bagian `location /` di blok HTTPS port 443 hasil Certbot. Pertahankan pengalihan HTTP ke HTTPS.

```nginx
location / {
    client_max_body_size 150m;
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 300s;
}
```

Konfigurasi [reverse proxy Nginx](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_set_header) harus meneruskan nama domain yang sama dengan `BII_ORIGIN`.

```bash
cd ~/sigap-kantor
sudo docker compose up -d --wait
sudo nginx -t && sudo systemctl reload nginx
curl -fsS https://rab.example.com/healthz
```

Sekarang gunakan alamat HTTPS. Bila muncul 403, cocokkan nama domain, protokol dan header Host. Bila muncul 502, periksa status `app` dan log Compose.

## 5. Sebelum digunakan tim

Instalasi baru tidak membawa akun, revisi, harga hasil edit, arsip atau status pekerjaan sebelumnya. Cadangkan MySQL Windows beserta berkas `storage`, `Hasil`, lokasi gabungan sesuai `join_root` dan konfigurasi privat. Uji pemulihan di lingkungan terpisah dan cocokkan jumlah SPK, versi aktif serta isi berkas. Gunakan [panduan cadangan Linux](SERVER.md#4-cadangan-linux) setelah instalasi. Jika Docker perlu sudo, gunakan `sudo bash cadangkan-server.sh` serta awali perintah Docker dengan `sudo`.

Hubungkan ulang Google Sheets melalui Super Admin setelah memeriksa register uji. Simpan salinan cadangan di kantor, pantau kapasitas disk dan uji beberapa unggahan serentak. SIGAP-Bot masih terpisah dari layanan ini.
