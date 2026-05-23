# YouTube Downloader

Aplikasi GUI Python untuk mengunduh satu atau banyak URL YouTube, membersihkan daftar URL, memilih resolusi, melakukan fallback format dengan `yt-dlp`, lalu remux/kompres hasil ke MP4 menggunakan FFmpeg.

## Fitur

- Download satu URL langsung ke folder yang dipilih.
- Download banyak URL ke folder `bulk_download_<timestamp>`.
- Validasi dan pembersihan URL YouTube.
- Dukungan URL YouTube reguler, Shorts, `youtu.be`, dan playlist URL.
- Pilihan resolusi dari 144p sampai 2160p.
- Remux otomatis ke MP4.
- Kompresi FFmpeg untuk file besar dengan kontrol CRF.
- Log download, daftar URL gagal, dan daftar URL tidak valid.

## Kebutuhan

- Python 3.10 atau lebih baru.
- FFmpeg terpasang dan bisa dipanggil dari terminal dengan perintah `ffmpeg`.
- Koneksi internet.

Tkinter biasanya sudah termasuk dalam instalasi Python di Windows. Jika memakai distribusi Python tertentu yang tidak menyertakan Tkinter, install paket Tkinter sesuai distribusi tersebut.

## Instalasi

1. Masuk ke folder proyek:

```powershell
cd C:\Users\acer\Downloads\ytdownload
```

2. Buat virtual environment:

```powershell
python -m venv .venv
```

3. Aktifkan virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

4. Install dependency Python:

```powershell
pip install -r requirements.txt
```

5. Pastikan FFmpeg tersedia:

```powershell
ffmpeg -version
```

Jika perintah FFmpeg belum dikenali, install FFmpeg lalu tambahkan folder `bin` FFmpeg ke `PATH`.

## Cara Menjalankan

```powershell
python yt.py
```

Setelah aplikasi terbuka:

1. Paste satu atau banyak URL YouTube.
2. Klik `Bersihkan URL` jika perlu.
3. Pilih resolusi dan nilai CRF.
4. Klik `Mulai Bulk Download & Kompres`.
5. Pilih folder penyimpanan.

Untuk satu URL, file disimpan langsung di folder pilihan. Untuk banyak URL, aplikasi membuat folder `bulk_download_<timestamp>` di dalam folder pilihan.

## Output

- Video hasil download dan kompresi.
- `log_download_single_<timestamp>.txt` untuk download satu URL.
- `log_download_bulk.txt` untuk download banyak URL.
- `failed_urls.txt` jika ada URL yang gagal diunduh.
- `invalid_urls.txt` jika ada URL tidak valid yang diabaikan.

## Catatan CRF

Nilai CRF lebih kecil berarti kualitas lebih tinggi dan ukuran file lebih besar. Nilai CRF lebih besar berarti ukuran file lebih kecil, tetapi kualitas bisa menurun. Default aplikasi memakai CRF `28`.


## Troubleshooting

- Jika download gagal, cek `log_download_single_<timestamp>.txt` atau `log_download_bulk.txt`.
- Jika kompresi gagal, pastikan FFmpeg sudah terinstall dan tersedia di `PATH`.
- Jika URL Shorts bermasalah, gunakan tombol `Bersihkan URL` agar URL dinormalisasi.
- Jika video private, dihapus, terkena copyright, atau dibatasi region, aplikasi mungkin tidak bisa mengunduhnya.
