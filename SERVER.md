# Server uji BII dan Abhinaya

Versi Windows tetap dijalankan dengan `JALANKAN.bat`. Panduan ini untuk simulasi tahap 8–9 pada komputer Linux yang memiliki Docker Engine, Compose v2 atau lebih baru, Python 3.12, venv dan Bash. Gunakan salinan kode bersih dan port lokal 8080 yang kosong. Pengujian di VPS dengan domain, HTTPS dan Nginx masuk tahap 10.

## 1. Coba dengan data contoh

Buka terminal di folder proyek. Gunakan folder baru dan proyek Compose tersendiri untuk setiap lingkungan. Nama bawaan `bii-uji` menentukan volume yang dipakai. Periksa `docker compose ls -a` dan `docker volume ls` sebelum percobaan pertama agar nama ini belum dipakai lingkungan lain.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python siapkan_server.py --demo
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
docker compose exec -T app cat /data/.setup
```

1. Buka [aplikasi lokal](http://127.0.0.1:8080) pada komputer Docker. Masukkan kode terakhir di kolom penyiapan, lalu buat akun Super Admin. Jangan bagikan kode itu. Kode berganti saat layanan dimulai ulang dan dihapus setelah pendaftaran pertama.
2. Periksa satu SPK contoh di Dashboard, SPK Belum DED dan Pekerjaan. Buka RAB baru dan periksa saran harga. Mode demo menggunakan templat simulasi, katalog contoh dan register yang belum dihubungkan. Jangan gunakan hasilnya untuk penagihan.
3. Coba unggah PDF dan buat hasil. Buka Riwayat, navigasikan folder sebagai Super Admin, lalu unduh hasil. Akun lain mengikuti peran, CV dan penugasan. Periksa bahwa tautan unduh meminta login setelah keluar.
4. Jalankan `docker compose restart app` lalu `docker compose up -d --wait`. Masuk kembali dan periksa SPK dan hasil tadi. Sesi dan unggahan sementara hilang setelah restart. Simpan draf sebelum menghentikan layanan.

Periksa `docker compose logs --tail 60 app db` jika layanan gagal. Endpoint `/healthz` memeriksa koneksi MySQL. Hentikan dengan `docker compose down` dan pertahankan volume. **Hindari opsi `-v` karena data akan terhapus.** Menjalankan ulang cukup dengan `docker compose up -d --build --wait`. Jangan membuat kunci baru untuk volume lama.

## 2. Periksa dokumen dua CV

```bash
docker compose exec -T app python UJI_DOKUMEN.py
```

Uji memakai SPK fiktif, memeriksa nomor surat dan SPK, nominal Rp552.553, surat satu halaman, jumlah halaman gabungan dan lampiran autoinput. Uji ini berjalan di direktori sementara dan memblokir panggilan register.

Untuk memeriksa hasil cetak kantor, gunakan **templat dan konfigurasi penandatangan yang sama** pada Windows dan lingkungan uji privat. DOCX demo sederhana tidak memiliki blok tanda tangan kantor. Gunakan folder keluaran baru pada tiap pengujian.

Di PowerShell Windows buat acuan dengan ekspor desktop standar. Aplikasi mencoba Word dan memakai LibreOffice jika Word gagal.

```powershell
.\.venv\Scripts\python.exe UJI_DOKUMEN.py --desktop --simpan server-local\acuan-windows
```

Salin folder `acuan-windows` melalui jalur privat ke `server-local/config/acuan-windows` di host Linux uji. Jalankan dari host tersebut.

```bash
docker compose exec -T app python UJI_DOKUMEN.py --simpan /tmp/cetak-linux --bandingkan /config/acuan-windows
docker compose cp app:/tmp/cetak-linux ./server-local/cetak-linux
```

Bandingkan kedua set PDF secara visual, terutama kop, batas tabel, pemenggalan kalimat, ruang tanda tangan, cap dan nama direktur. Pemeriksaan otomatis memberi peringatan jika penanda teks tidak terbaca dan menghentikan uji bila posisi teks bergeser lebih dari 6 point. Angka ini ambang awal untuk pemeriksaan tata letak. Gambar tanda tangan perlu dilihat langsung. Jalankan uji ini sebelum menyetujui pemakaian cetakan Linux.

## 3. Penyimpanan dan konfigurasi

| Lokasi | Isi |
| --- | --- |
| Volume `mysql` | MySQL 8.4, database `bii_dokumen`, akun, SPK, harga dan versi dokumen |
| Volume `data` di `/data` | `storage`, `Hasil`, `Gabungan`, `cadangan` dan konfigurasi register terenkripsi |
| `/data/.sementara` | Unggahan per sesi, dibersihkan saat keluar, saat sesi kedaluwarsa atau saat layanan dimulai ulang |
| `server-local/config` di host | Templat, konfigurasi, katalog, data awal dan font. Dibaca dari `/config` |
| `server-local/secrets` di host | Kata sandi database dan kunci enkripsi. Simpan salinannya di tempat privat yang terpisah |

Untuk lingkungan privat baru, gunakan folder dan nama proyek Compose berbeda, misalnya `export COMPOSE_PROJECT_NAME=bii-validasi` pada setiap terminal. Hentikan simulasi jika memakai port yang sama. Jalankan `siapkan_server.py` tanpa `--demo` dan lengkapi `server-local/config` sebelum memulai layanan.

- Sediakan `bii.local.json` berdasarkan `bii.example.json`, `harga_rab_oktober.json`, `Surat-BII.docx` dan `Surat-AA.docx`. Perhatikan huruf besar dan kecil. Pastikan pengguna kontainer UID 10001 bisa membaca berkas. Jalur `join_root` desktop diabaikan di server.
- Bila diperlukan, tambahkan `spk_bii.csv` sebelum impor pertama atau gunakan menu impor. Impor untuk Abhinaya dilakukan melalui menu SPK.
- Dokumen menggunakan LibreOffice tanpa antarmuka dan font Liberation atau Carlito. Jika lisensi mengizinkan, taruh font kantor di `config/fonts` di dalam `server-local`. Untuk BOQ gunakan pasangan `ARIALN.TTF` dan `ARIALNB.TTF`. Restart aplikasi setelah mengganti font atau konfigurasi.
- Sambungkan ulang register melalui akun Super Admin hanya pada lingkungan yang dituju. Pengaturan desktop terenkripsi oleh Windows. Server memakai `/data/secrets/sheets.dat` dan kunci `vault`. Gunakan register simulasi selama pengujian.

FastAPI berjalan dalam **satu proses** karena sesi, pratinjau dan penguncian arsip masih tersimpan di memori. Jangan menjalankan dua aplikasi pada volume yang sama. MySQL berada di jaringan internal. Port aplikasi terikat ke `127.0.0.1:8080`. Untuk tahap 10, isi `BII_ORIGIN` dengan alamat HTTPS sebenarnya tanpa garis miring akhir dan pertahankan header Host melalui reverse proxy. Batas unggahan aplikasi 150 MiB per berkas.

## 4. Cadangan Linux

Jadwalkan waktu tanpa penyuntingan. Periksa ruang disk untuk dump, ZIP, dan salinannya. Jalankan perintah berikut di host proyek yang benar, dengan layanan database tetap aktif.

```bash
docker compose stop app
bash cadangkan-server.sh
docker compose up -d --wait
```

Jika pencadangan gagal, periksa penyebabnya dan hidupkan kembali aplikasi saat aman. Skrip memeriksa akhir dump, isi arsip terdaftar dan integritas ZIP. ZIP berada di `/data/cadangan` dan disalin ke `cadangan-server/` di host. Isinya mencakup `bii.sql`, berkas arsip terdaftar, identitas proyek, inventaris yang tersedia, Hasil dan Gabungan.

ZIP memuat data sensitif dan tidak dienkripsi. Pindahkan salinan ke penyimpanan kantor yang terlindungi. Cadangkan `server-local/config`, kunci dan pengaturan Sheets secara terpisah. Untuk mengambil konfigurasi register yang sudah terhubung, gunakan `docker compose cp app:/data/secrets/sheets.dat ./server-local/sheets.dat`. Uji pemulihan pada volume terpisah sebelum peralihan. Penjadwalan cadangan dan pemindahan data kerja termasuk tahap berikutnya.
