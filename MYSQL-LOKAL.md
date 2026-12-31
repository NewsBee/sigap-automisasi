# Penyimpanan BII dan Abhinaya

Pembaruan lokal 31 Desember 2026. Jalankan melalui JALANKAN.bat. Aplikasi HTTP dan MySQL khusus BII mendengarkan di 127.0.0.1. Keduanya memakai port masing-masing. Aplikasi menjalankan MySQL bila belum aktif. MySQL dapat tetap berjalan setelah terminal ditutup. Gunakan akun Windows yang dipercaya. Izin aplikasi tidak membatasi akses Windows ke folder, terminal atau ZIP. Jangan membuka port ini ke internet.

## Data utama

- Basis data **bii_dokumen** di MySQL 8.4 menyimpan perusahaan, SPK, riwayat impor, satu Master Harga bersama beserta versinya, pekerjaan, kelompok hasil, berkas, versi dan item RAB serta indeks berkas lama. Aplikasi memakai akun bii_app. Rahasia koneksi lokal dilindungi oleh Windows untuk pengguna yang bersangkutan.
- JALANKAN.bat memakai SQLAlchemy dan menjalankan migrasi Alembic saat aplikasi dimulai. Jika MySQL gagal, periksa pesan terminal dan log di %LOCALAPPDATA%\BII-Dokumen\mysql-bii\mysql.log. Jangan inisialisasi ulang direktori yang sudah memiliki data.
- spk_bii.csv dan data harga lama digunakan saat inisialisasi. Setelah itu gunakan halaman SPK Belum DED dan Master Harga. Berkas di Hasil serta Penawaran Awal Abhinaya tetap dibaca untuk tautan unduhan dan revisi. Daftar SPK tidak mengambil data langsung dari SIGAP. Google Sheets tetap menjadi register nomor surat bersama.
- Impor menggunakan CV dan nomor lengkap SPK sebagai kunci. ID SIGAP yang bertentangan ditolak. Pratinjau diikat ke versi daftar. Perbarui pratinjau setelah admin lain menyimpan. Mode daftar lengkap hanya menyembunyikan data dari daftar aktif CV terpilih. Perubahan tanggal, pekerjaan, atau lokasi menonaktifkan RAB terkait untuk diperiksa.
- Untuk hasil baru yang cocok, menyimpan RAB final atau membuat surat dari Excel memperbarui satu penunjuk RAB aktif. Draf dan versi lama tetap tersimpan. Status aktif tidak menyatakan persetujuan input SIGAP.

## Arsip

### Halaman Pekerjaan

Pembaruan 31 Desember 2026 menggunakan ID internal SPK pada halaman Pekerjaan. Aplikasi membuka versi melalui relasi projects, batches dan documents serta memeriksa SHA-256 sebelum membaca isi arsip. Draf RAB dan susunan berkas dapat dibuka di editor setelah aplikasi dimulai ulang. Foto dan bon yang disertakan dalam draf paket disalin ke arsip bersama urutan dan caption di Susunan berkas.json. Desain DWG atau DXF disimpan untuk diunduh. Cetakan menggunakan hasil ekspor desain dari AutoCAD.

Migrasi 002 menambahkan project_input_events untuk mencatat konfirmasi manual dan pembatalan per versi PDF gabungan. Hasil impor SPK tetap mencerminkan daftar terakhir dari admin. Perubahan catatan tidak memanggil SIGAP, SIGAP-Bot atau Google Sheets.

Migrasi 003 menambahkan users, assignments, version_notes, approvals dan activity. Jika users kosong, aplikasi menyiapkan pendaftaran satu Super Admin lokal dengan kode di terminal. Tidak ada akun bawaan. Kata sandi disimpan sebagai hash Argon2id. Sesi disimpan di memori dan berakhir saat aplikasi ditutup. Perubahan akun mencabut sesi sebelumnya pada permintaan berikutnya. Setelah pemulihan dari cadangan yang sudah berisi akun, gunakan akun dari tanggal cadangan.

Setiap akun memiliki satu peran dan cakupan CV. Penugasan Designer mengikuti SPK. Ikuti BACA-DULU.txt untuk pengelolaan pengguna dan pencatatan input. Pekerjaan dan hitungan SPK di Dashboard mengikuti daftar Belum DED aktif (listed=1) sesuai akses pengguna. Impor daftar lengkap hanya mengarsipkan SPK yang hilang untuk CV terkait. Riwayat aktivitas dan berkas tetap tersimpan. Status Gabungan tersedia menandakan PDF sesuai versi aktif. Admin mengonfirmasi pencatatan input langsung pada versi tersebut. Validasi memeriksa berkas, teks PDF dan rincian terlampir. Foto, hasil pindai dan kesesuaian fisik tetap diperiksa admin. Riwayat lama tidak diberi persetujuan otomatis.

Halaman proyek memeriksa versi data sebelum menyimpan. Saat dua tab menyunting SPK yang sama, muat ulang tab yang tertinggal dan tinjau perubahan. Jalankan satu instans aplikasi lokal. UJI_MYSQL.py mencakup pemisahan antar-CV, pemulihan draf dan paket, pergantian versi gabungan, serta catatan input manual.

### Susunan direktori

Contoh jalur yang dibuat menurut identitas internal tetap

    storage/BII/2026/12/SPK-0000001/
        01-spk/Identitas.json
        02-desain/
        03-lapangan/
        04-pekerjaan/
        05-rab/
        06-penawaran/
        07-gabungan/

Setiap penyimpanan menghasilkan subfolder versi berdasarkan waktu dan kode sumber. Dokumen dicatat dengan SHA-256. Identitas.json dan Inventaris.csv dibuat ulang dari MySQL. Gunakan menu aplikasi untuk memperbarui data. File kerja di folder keluaran lama dan salinan arsip berdiri sendiri. Perubahan manual pada isi folder hasil yang sudah diindeks tidak menimpa versi arsip. Buat revisi baru lewat aplikasi.

Pada migrasi awal, 33 SPK BII dan 173 item harga masuk ke MySQL. Dari 64 kelompok hasil dengan 228 berkas, 17 kelompok terhubung berdasarkan kecocokan dokumen. Sisanya berada di Perlu-Diperiksa. Tidak ada hasil lama yang dipilih sebagai RAB aktif secara otomatis. Tinjau kembali terutama BOQ surat 156, lokasi yang berbeda dan pasangan CV yang tidak sesuai. Aplikasi tidak menautkan ulang arsip lama secara otomatis setelah daftar SPK diperbarui.

Inventaris juga mencatat 254 berkas tambahan, 30 salinan gabungan dan satu arsip revisi di jalur lama. Isi berkas tambahan ini tetap di sumbernya. Bila arsip hasil gagal setelah surat sudah terbit, jangan mengambil nomor lagi. Pertahankan sumber unggahan, tutup Inventaris.csv, periksa ruang disk dan sambungan, lalu buka ulang aplikasi. Saat mulai, aplikasi mencoba mengindeks folder hasil yang belum tercatat. Unggahan sementara yang tidak lagi ada di folder hasil perlu disediakan kembali jika pengarsipan awal gagal.

## Pencadangan dan pemulihan

1. Tutup aplikasi sebelum menjalankan CADANGKAN.bat. Setiap ZIP lokal memuat dump SQL, berkas yang tercatat dalam documents, identitas SPK dan inventaris. Semua hash dokumen diperiksa sebelum ZIP diterbitkan. Simpan salinan terpisah yang terlindungi di kantor. Cadangkan juga Hasil, Penawaran Awal Abhinaya, template serta aplikasi. Konfigurasi Google Sheets di akun Windows lama perlu disiapkan ulang jika pindah mesin.
2. Untuk uji pulih, ekstrak ZIP ke folder baru di lokasi terpisah. Buat database MySQL 8.4 kosong dengan karakter utf8mb4 dan kolasi utf8mb4_0900_as_cs. Pastikan nama database uji berbeda dari database aktif. Impor bii.sql memakai klien mysql pada database kosong itu. Dump dapat membuat ulang tabel.
3. Cocokkan jumlah spk, price_items, batches, documents dan rab_items. Bandingkan setiap SHA-256 dengan berkas hasil ekstraksi pada jalur storage di kolom documents.path. Untuk cadangan awal, 33 SPK, 173 harga, 64 kelompok, 228 berkas dan 483 baris rincian sudah diuji pulih.
4. Untuk membuka salinan uji, sediakan salinan aplikasi dan folder storage hasil ekstraksi. Sesuaikan lokasi Hasil dan JOIN_ROOT agar terpisah dari pekerjaan aktif. Konfigurasi BII_DATABASE_URL hanya untuk proses uji dan arahkan ke database hasil pemulihan menggunakan driver mysql+pymysql. Jangan menyimpan kata sandi dalam kode atau membagikan URL. Aplikasi menjalankan migrasi dan pemindaian saat mulai. Uji tanpa memanggil register ataupun SIGAP. Pastikan data dan arsip benar sebelum mempertimbangkan peralihan.

UJI_MYSQL.py dan UJI_AKSES.py membuat database uji sementara dengan nama acak di instans lokal dan menghapus database uji itu setelah selesai. Pengujian menggunakan data contoh, folder sementara dan simulasi ekspor surat. UJI_AKSES.py juga memeriksa login, pencabutan sesi, isolasi CV, akses HTTP per peran dan contoh kesalahan pada rincian.
