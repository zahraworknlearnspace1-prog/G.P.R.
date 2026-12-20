# PROMIX PDF READER — Dashboard Only

Versi ringan PROMIX PDF READER yang hanya berisi Dashboard operasional. Seluruh fitur, modul, dan data terkait Usage Bahan serta BOM telah dihapus.

## Fitur Dashboard
- Upload dan pembacaan otomatis PDF laporan PROMIX (tanpa tombol baca manual).
- KPI: Total PAX/TC, pengguna website aktif, Sales Total, Net Sales, dan Gross Sales.
- Informasi outlet, tanggal closing, dan jumlah halaman PDF.
- Report Closing + Review Operasional yang dapat diedit dan disalin.
- Ringkasan AC, porsi mie, rasio Dine In / Take Away, dan laporan keuangan/payment recap.
- Diagram rasio Dine In / Take Away.
- Rekap Qty per Kategori: Mie, Dimsum, Beverages, Beverages Nestle, Es Buah, Beverage Forest - AW, Es Krim, Packaging, dan Paket.
- Tombol salin untuk rekap Dine In, Take Away, dan Total.
- Tema maroon dan footer “Depeloved By Fatimah”.

## Yang dihilangkan
- Semua perhitungan dan halaman Usage Bahan.
- Semua referensi, database, workbook, dan konfigurasi BOM.
- Master bahan Raw Material dan Packaging.
- Modul dan perhitungan Usage Bahan/BOM.\n\n## Breakdown isi paket\nDashboard tetap menampilkan rincian menu penyusun Paket Fest A-C dan Gacoan Combat A-F berdasarkan komposisi paket statis. Rincian ini hanya mengalikan jumlah paket terjual dengan jumlah menu penyusun; tidak menjalankan atau menyertakan database maupun mesin BOM/Usage Bahan.
- Modul dan pengujian khusus Usage/BOM.

Kategori Paket pada Dashboard tetap menampilkan qty penjualan paket dari PDF POS, tanpa menghitung komposisi bahan. Kategori Beverage Forest - AW tetap menampilkan daftar produk NP sebagai daftar dashboard statis, tanpa membaca resep atau BOM.

## Menjalankan di komputer
1. Ekstrak ZIP.
2. Instal Python 3.10 atau lebih baru.
3. Buka Terminal / Command Prompt di folder proyek.
4. Buat dan aktifkan virtual environment:

   ```bash
   python -m venv .venv
   # Windows: .venv\\Scripts\\activate
   # macOS/Linux: source .venv/bin/activate
   ```

5. Instal dependensi:

   ```bash
   pip install -r requirements.txt
   ```

6. Jalankan:

   ```bash
   streamlit run app.py
   ```

## Deploy ke Streamlit Community Cloud
Unggah isi folder proyek ke root repository GitHub, lalu pilih `app.py` sebagai Main file pada Streamlit Community Cloud.

## Pengujian
Jalankan:

```bash
python test_parser.py
```

PDF contoh disediakan di `data/CONTOH_LAPORAN_PROMIX_16-12-2026.pdf`.
