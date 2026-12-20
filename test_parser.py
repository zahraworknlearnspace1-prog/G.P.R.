"""Tes parser terhadap PDF PROMIX terbaru."""
from pathlib import Path
from promix_parser import extract_pdf

sample = Path(__file__).parent / 'data' / 'CONTOH_LAPORAN_PROMIX_16-12-2026.pdf'
report = extract_pdf(sample.read_bytes())
print(f"Outlet       : {report['outlet']}")
print(f"Tanggal      : {report['closing_date']}")
print(f"Porsi mie    : {report['mie_portions']:,.0f}")
print(f"TC           : {report['pax_total']:,.0f}")
assert report['mie_portions'] == 1459, 'Porsi mie harus 1.459; void/cancel tidak dikurangi manual.'
assert report['gross_sales'] == 36423020
assert report['net_sales'] == 33090472
assert report['pax_total'] == 598
assert sum(report['payments'].values()) == report['gross_sales']
assert report['payments']['CASH'] == 14780000
print('TES BERHASIL')
