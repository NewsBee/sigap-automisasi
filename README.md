# SIGAP Automisasi

Aplikasi untuk mengelola SPK Belum DED, RAB, BOQ, berkas pekerjaan, surat penawaran, dan PDF gabungan. Versi desktop Windows dan versi uji Docker memakai FastAPI dan MySQL 8.4. Admin mengimpor daftar SPK dan mencatat hasil input SIGAP secara manual.

Untuk instalasi pertama di Ubuntu 24.04, ikuti [panduan VPS dari awal](VPS.md). Lihat juga [panduan Docker, pemeriksaan cetakan dan cadangan](SERVER.md). Database dan berkas uji terpisah dari data desktop.

## Persiapan Windows

1. Pasang Python 3.12 dan MySQL 8.4. Arahkan `BII_MYSQL_HOME` ke direktori yang memuat `bin/mysqld.exe`. Baca [panduan MySQL](MYSQL-LOKAL.md) untuk pengaturan dan pencadangan.
2. Salin `bii.example.json` menjadi `bii.local.json`. Sesuaikan nama penandatangan dan lokasi hasil gabungan. Untuk integrasi register, isi `sheet_id` dengan ID spreadsheet dan `sheet_gid` dengan angka ID tab. Lihat [pengaturan Google Sheets](SETUP-SHEETS.txt).
3. Siapkan katalog awal `harga_rab_oktober.json` sebelum membuka database baru. Gunakan salinan internal atau buat dari Excel RAB yang sesuai dengan format aplikasi menggunakan perintah di bawah.
4. Untuk penerbitan surat, siapkan templat internal `Surat-BII.docx` dan `Surat-AA.docx` di folder aplikasi. Ekspor PDF surat memerlukan Word desktop atau LibreOffice.
5. Jalankan `JALANKAN.bat`, buat akun Super Admin, lalu impor daftar SPK lewat menu **SPK Belum DED**. Baca [panduan pengguna](BACA-DULU.txt).

### Membuat katalog awal dari Excel

Jalankan di PowerShell dari folder proyek. Ganti jalur Excel sesuai lokasi berkas sumber.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe analisis_harga.py "D:\Data\RAB.xlsx"
```

## Data lokal

Repositori publik ini hanya berisi kode, contoh konfigurasi, pengujian, dan panduan. Simpan konfigurasi lokal, data pelanggan, arsip, harga kantor, templat surat, dan cadangan di tempat privat. Cadangkan `bii.local.json` secara terpisah bersama templat. Jangan menyimpan kunci Apps Script di Git.
