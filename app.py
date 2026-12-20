import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import re, json, sqlite3, time, uuid, hashlib
from pathlib import Path
from promix_parser import extract_pdf, fmt_int, packaging_breakdown
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title='GACOAN PROMIX READER', page_icon='🍜', layout='wide', initial_sidebar_state='expanded')

# Theme-aware colors: rely on Streamlit's active theme variables instead of forcing
# dark text on a light background (or vice versa).
CSS = '''<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Roboto+Mono:wght@400;500;600&display=swap');
:root{--promix-accent:#167f7a;--promix-maroon:#641b32;}
html,body,[class*="css"]{font-family:Inter,sans-serif}
.stApp{background:var(--background-color);color:var(--text-color)}
h1,h2,h3{letter-spacing:-.025em}
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#58162c,#70233d);border-right:0}
section[data-testid="stSidebar"] *{color:#fff}
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{font-weight:700;letter-spacing:.07em;font-size:12px;color:#f3dce4}
section[data-testid="stSidebar"] .stButton>button{background:#168b87;color:#fff;border:0;border-radius:9px;font-weight:700}
section[data-testid="stSidebar"] .stButton>button:hover{background:#20a19b;color:#fff}
.hero{background:linear-gradient(120deg,#641b32,#87324d);padding:24px 27px;border-radius:16px;color:#fff;margin-bottom:18px;box-shadow:0 8px 24px #4a15251c}
.hero h1{color:#fff!important;margin:0;font-size:28px}.hero p{color:#f7e8ed!important;margin:6px 0 0}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:12px 0 22px}
.kpi-card{background:var(--secondary-background-color);color:var(--text-color);border:1px solid var(--border-color);border-radius:13px;padding:16px;min-width:0;box-shadow:0 3px 12px #00000008}
.kpi-label{font-size:12px;font-weight:700;color:var(--text-color);opacity:.78;letter-spacing:.025em}
.kpi-value{font-size:clamp(17px,2vw,25px);font-weight:800;color:var(--text-color);margin-top:8px;overflow-wrap:anywhere}
.kpi-sub{font-size:11px;color:var(--text-color);opacity:.68;margin-top:4px}
.report-card{background:var(--secondary-background-color);color:var(--text-color);border:1px solid var(--border-color);border-radius:14px;padding:20px 22px;margin:10px 0}
.report-title{font-weight:800;letter-spacing:.04em;margin-bottom:12px;color:var(--text-color)}
.report-pre{font-family:'Roboto Mono',monospace;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.65;font-size:13px;color:var(--text-color);margin:0}
.category-title{background:#f3b900;color:#211b0b!important;padding:9px 13px;border-radius:8px;font-weight:800;letter-spacing:.04em;margin:24px 0 10px}
.copy-status{font-size:12px;color:var(--text-color);opacity:.8;margin-top:5px}
.footer-note{color:var(--text-color);opacity:.62;text-align:center;font-size:11px;padding:24px 0 12px;border-top:1px solid var(--border-color);margin-top:32px}
.stButton>button{border-radius:9px;font-weight:700}
div[data-testid="stDataFrame"]{border-radius:10px;overflow:hidden}
div[data-testid="stTextArea"] textarea{font-family:'Roboto Mono',monospace!important;line-height:1.6;white-space:pre;tab-size:4}
@media(max-width:700px){.hero{padding:19px}.report-card{padding:15px}.report-pre{font-size:12px}}
</style>'''
st.markdown(CSS, unsafe_allow_html=True)

for key, default in [('report', None), ('file_name', ''), ('visitor_id', str(uuid.uuid4())), ('active_section', 'dashboard')]:
    if key not in st.session_state: st.session_state[key] = default

# Heartbeat-based active sessions, not a sales-derived or static visitor number.
# This counts sessions on the current Streamlit application instance.
VISITOR_DB = Path('/tmp/promix_active_visitors.sqlite3')
def active_visitors():
    now = time.time()
    conn = sqlite3.connect(VISITOR_DB, timeout=10)
    conn.execute('CREATE TABLE IF NOT EXISTS visitors (session_id TEXT PRIMARY KEY, last_seen REAL NOT NULL)')
    conn.execute('INSERT INTO visitors(session_id,last_seen) VALUES(?,?) ON CONFLICT(session_id) DO UPDATE SET last_seen=excluded.last_seen', (st.session_state.visitor_id, now))
    conn.execute('DELETE FROM visitors WHERE last_seen < ?', (now-45,))
    count = conn.execute('SELECT COUNT(*) FROM visitors').fetchone()[0]
    conn.commit(); conn.close()
    return count
st_autorefresh(interval=15000, limit=None, key='promix_live_visitor_refresh')
visitor_count = active_visitors()

# Category and product order follows the user's reference screenshot.
CATEGORIES = {
 'MIE': [('Mie Suit',['MIE SUIT']), *[(f'Mie Gacoan Level {n}',[f'MIE GACOAN LEVEL {n}',f'MIE GACOAN LV{n}']) for n in (0,1,2,3,4,6,8)], *[(f'Mie Hompimpa Level {n}',[f'MIE HOMPIMPA LEVEL {n}',f'MIE HOMPIMPA LV{n}']) for n in (1,2,3,4,6,8)]],
 'DIMSUM': [(x,[x.upper()]) for x in ['Udang Keju','Udang Keju Frozen','Udang Rambutan','Siomay','Lumpia Udang','Pangsit Goreng']],
 'BEVERAGES': [('Air Mineral',['AIR MINERAL'])],
 'BEVERAGES NESTLE': [('Lemon Tea Hot',['LEMON TEA HOT']),('Lemon Tea Ice',['LEMON TEA ICE','LEMON TEA - ICED']),('Orange Hot',['ORANGE HOT']),('Orange Ice',['ORANGE ICE']),('Tea Tarik Hot',['TEH TARIK HOT','TEA TARIK HOT']),('Tea Tarik Ice',['TEH TARIK ICE','TEA TARIK ICE']),('Milo Hot',['MILO HOT']),('Milo Ice',['MILO ICE'])],
 'ES BUAH': [('Es Gobak Sodor',['ES GOBAK SODOR']),('Es Teklek',['ES TEKLEK']),('Es Petak Umpet',['ES PETAK UMPET']),('Es Sluku Bathok',['ES SLUKU BATHOK']),('Tea Hot',['TEA HOT']),('Tea Ice',['TEA ICE']),('Thai Tea Ori',['THAI TEA ICE','THAI TEA ORI']),('Green Thai Tea',['THAI GREEN TEA ICE','GREEN THAI TEA'])],
 'ES KRIM': [(x,[x.upper()]) for x in ['Hazelnut Choco Sundae','Mango Kellogg’s Sundae','Cookies & Cream Sundae','Vanilla Sundae','Bubble Gum Sundae','Blueberry Cheesecake Sundae','Pistachio Kunafa Sundae']],
 'PACKAGING': [
    ('Cup 12',['CUP 12']), ('Cup 14',['14 OZ']), ('Cup 16',['16 OZ']),
    ('Styrofoam Mie',['MIE']), ('Styrofoam Dimsum',['DIMSUM']),
 ],
 'PAKET': [(f'Paket Fest {c}',[f'PAKET FEST {c}']) for c in 'ABC'] + [(f'Gacoan Combat {c}',[f'GACOAN COMBAT {c}']) for c in 'ABCDEF'],
}
CATEGORY_ORDER = ['MIE','DIMSUM','BEVERAGES','BEVERAGES NESTLE','ES BUAH','BEVERAGES FOREST - AW','ES KRIM','PACKAGING','PAKET']


def norm(s): return re.sub(r'[^A-Z0-9]+',' ',str(s or '').upper()).strip()
def hero(title, desc): st.markdown(f'<div class="hero"><h1>{title}</h1><p>{desc}</p></div>', unsafe_allow_html=True)
def money(n): return 'Rp ' + fmt_int(n)
def fmt_usage(x): return f'{x:,.3f}'.rstrip('0').rstrip('.').replace(',','X').replace('.',',').replace('X','.')
def qty_for(sold, aliases, mode):
    wanted={norm(a) for a in aliases}
    return sum(float(v.get(mode,0) or 0) for n,v in sold.items() if norm(n) in wanted)
def make_rows(items,sold):
    out=[]
    for label,aliases in items:
        di=qty_for(sold,aliases,'DINE IN'); ta=qty_for(sold,aliases,'TAKE AWAY')
        out.append({'Menu':label,'Dine In':int(round(di)),'Take Away':int(round(ta)),'Total':int(round(di+ta))})
    return out


def copy_buttons(buttons, key):
    items = list(buttons.items()) if isinstance(buttons, dict) else list(buttons)
    payload = json.dumps(
        [{'label': str(label), 'value': str(value)} for label, value in items],
        ensure_ascii=False,
    ).replace('</', '<\\/')
    safe_key = re.sub(r'[^a-zA-Z0-9_-]', '-', str(key))
    html = f'<div id=\"copy-{safe_key}\" style=\"display:flex;gap:8px;flex-wrap:wrap;font-family:Arial,sans-serif\">'
    for i, (label, _value) in enumerate(items):
        safe_label = str(label).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        html += f'<button type=\"button\" data-copy-index=\"{i}\" style=\"flex:1;min-width:125px;background:#167f7a;color:#fff;border:0;border-radius:9px;padding:11px 13px;font-weight:700;cursor:pointer\">{safe_label}</button>'
    html += '<span class=\"copy-status\" style=\"width:100%;font-size:12px\" aria-live=\"polite\"></span></div>'
    html += f'''<script>
    (() => {{
      const payload = {payload};
      const root = document.getElementById('copy-{safe_key}');
      if (!root || root.dataset.bound === '1') return;
      root.dataset.bound = '1';
      const status = root.querySelector('.copy-status');
      root.querySelectorAll('button[data-copy-index]').forEach((button) => {{
        button.addEventListener('click', async () => {{
          const item = payload[Number(button.dataset.copyIndex)];
          const value = item && typeof item.value === 'string' ? item.value : '';
          if (!value) {{ status.textContent = 'Tidak ada teks untuk disalin.'; return; }}
          try {{
            if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(value);
            else throw new Error('Clipboard API tidak tersedia');
            status.textContent = 'Berhasil disalin.';
          }} catch (error) {{
            const area = document.createElement('textarea');
            area.value = value;
            area.setAttribute('readonly', '');
            area.style.position = 'fixed';
            area.style.opacity = '0';
            document.body.appendChild(area);
            area.select();
            area.setSelectionRange(0, area.value.length);
            let copied = false;
            try {{ copied = document.execCommand('copy'); }} catch (e) {{ copied = false; }}
            area.remove();
            status.textContent = copied ? 'Berhasil disalin.' : 'Gagal menyalin. Izinkan akses clipboard pada browser.';
          }}
        }});
      }});
    }})();
    </script>'''
    components.html(html, height=66, scrolling=False)

def category_copy_payload(title, rows, mode):
    return f'{title}\n' + mode.upper() + '\nMENU | QTY\n' + '\n'.join(f"{r['Menu']} | {fmt_int(r[mode])}" for r in rows)

def get_aw_products(sold):
    """Dashboard-only AW/NP list; aliases match PROMIX option-row naming."""
    return [
        ('Lemon Tea Hot NP', ['LEMON TEA HOT NP', 'LEMON TEA HOT - NP', 'LEMON TEA NP HOT']),
        ('Lemon Tea Ice NP', ['LEMON TEA ICE NP', 'LEMON TEA ICE - NP', 'LEMON TEA NP ICE']),
        ('Orange Hot NP', ['ORANGE HOT NP', 'ORANGE HOT - NP', 'ORANGE NP HOT']),
        ('Orange Ice NP', ['ORANGE ICE NP', 'ORANGE ICE - NP', 'ORANGE NP ICE']),
        ('Teh Tarik Hot NP', ['TEH TARIK HOT NP', 'TEA TARIK HOT NP', 'TEH TARIK HOT - NP', 'TEH TARIK NP HOT', 'TEA TARIK NP HOT']),
        ('Teh Tarik Ice NP', ['TEH TARIK ICE NP', 'TEA TARIK ICE NP', 'TEH TARIK ICE - NP', 'TEH TARIK NP ICE', 'TEA TARIK NP ICE']),
        ('Vanilla Latte Hot NP', ['VANILLA LATTE HOT NP', 'VANILLA LATTE HOT - NP', 'VANILLA LATTE NP HOT']),
        ('Vanilla Latte Ice NP', ['VANILLA LATTE ICE NP', 'VANILLA LATTE ICE - NP', 'VANILLA LATTE NP ICE']),
    ]



# Lightweight static package recipes for the Dashboard only.
# This is intentionally independent from the BOM / ingredient-usage engine.
PACKAGE_CONTENTS = {
    'PAKET FEST A': [
        ('Mie Gacoan Level 1', 1), ('Lumpia Udang', 1), ('Es Orange', 1),
    ],
    'PAKET FEST B': [
        ('Mie Gacoan Level 1', 1), ('Udang Rambutan', 1), ('Es Milo', 1),
    ],
    'PAKET FEST C': [
        ('Mie Gacoan Level 1', 1), ('Udang Keju', 1), ('Es Lemon Tea', 1),
    ],
    'GACOAN COMBAT A': [
        ('Mie Gacoan Level 1', 2), ('Udang Keju', 1),
        ('Udang Rambutan', 1), ('Lemon Tea', 2),
    ],
    'GACOAN COMBAT B': [
        ('Mie Gacoan Level 0', 1), ('Mie Gacoan Level 1', 1),
        ('Udang Keju', 1), ('Udang Rambutan', 1), ('Lemon Tea', 2),
    ],
    'GACOAN COMBAT C': [
        ('Mie Hompimpa Level 1', 2), ('Udang Keju', 1),
        ('Udang Rambutan', 1), ('Lemon Tea', 2),
    ],
    'GACOAN COMBAT D': [
        ('Mie Suit', 1), ('Mie Gacoan Level 1', 1),
        ('Udang Keju', 1), ('Udang Rambutan', 1), ('Lemon Tea', 2),
    ],
    'GACOAN COMBAT E': [
        ('Mie Gacoan Level 0', 2), ('Udang Keju', 1),
        ('Udang Rambutan', 1), ('Lemon Tea', 2),
    ],
    'GACOAN COMBAT F': [
        ('Mie Hompimpa Level 1', 2), ('Udang Keju', 1),
        ('Udang Rambutan', 1), ('Lemon Tea', 2),
    ],
}

def package_breakdown_rows(sold_items):
    """Expand sold package quantities into their menu components (no BOM math)."""
    rows = []
    for package_name, components_list in PACKAGE_CONTENTS.items():
        package_qty = next(
            (float(v.get('DINE IN', 0) or 0) + float(v.get('TAKE AWAY', 0) or 0)
             for name, v in sold_items.items() if norm(name) == norm(package_name)),
            0.0,
        )
        if package_qty <= 0:
            continue
        for component, qty_per_package in components_list:
            rows.append({
                'Paket': package_name.title(),
                'Komponen': component,
                'Qty per Paket': qty_per_package,
                'Jumlah Paket Terjual': int(round(package_qty)),
                'Total Komponen': int(round(package_qty * qty_per_package)),
            })
    return rows


def render_category(category, rows, idx):
    st.markdown(f'<div class="category-title">[ {category} ]</div>', unsafe_allow_html=True)
    copy_map={label:category_copy_payload(category,rows,label) for label in ['Dine In','Take Away','Total']}
    copy_buttons(copy_map,'category'+str(idx))
    if rows: st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
    else: st.info('Belum ada produk pada kategori ini.')

with st.sidebar:
    st.markdown('<div style="text-align:center;padding:18px 0 24px"><div style="font-size:36px">🍜</div><div style="font-size:21px;font-weight:800">GACOAN PROMIX READER</div><div style="font-size:10px;letter-spacing:2px;color:#f3dce4">---------------------</div></div>',unsafe_allow_html=True)
    st.markdown('PROMIX')
    if st.button('Dashboard',use_container_width=True,key='go_dashboard'):
        st.session_state.active_section='dashboard'
    st.markdown('<div style="position:fixed;bottom:14px;left:16px;color:#f7e8ed;font-size:10px;font-weight:600;letter-spacing:.02em">Developed By Fatimah</div>',unsafe_allow_html=True)

report=st.session_state.report
hero('Dashboard','Ringkasan laporan operasional dari file PROMIX yang Anda unggah.')
st.markdown('### Upload PDF PROMIX')
uploaded=st.file_uploader('Pilih file PDF PROMIX',type=['pdf'],accept_multiple_files=False,key='dashboard_pdf_upload')
if uploaded:
    pdf_bytes=uploaded.getvalue()
    upload_signature=hashlib.sha256(pdf_bytes).hexdigest()
    if st.session_state.get('processed_upload_signature') != upload_signature:
        try:
            with st.spinner('PDF terdeteksi — membaca laporan secara otomatis...'):
                data=extract_pdf(pdf_bytes)
            st.session_state.report=data
            st.session_state.file_name=uploaded.name
            st.session_state.processed_upload_signature=upload_signature
            st.session_state.active_section='dashboard'
            st.session_state.pop('closing_report_file', None)
            st.success('PDF berhasil dibaca otomatis.')
        except Exception as e:
            st.error(f'PDF gagal dibaca: {e}')
            st.session_state.pop('processed_upload_signature', None)
st.caption('PDF akan langsung dibaca setelah diunggah. Aplikasi ini hanya memproses Dashboard; fitur BOM dan penggunaan bahan tidak disertakan.')
report=st.session_state.report

if report:
    st.markdown('---')
    kpis=[('TOTAL PAX / TC',fmt_int(report['pax_total']),'Sama dengan Total TC'),('PENGGUNA WEBSITE AKTIF',str(visitor_count),'Sesi aktif · pembaruan 15 detik'),('SALES TOTAL',money(report['sales_total']),'Penjualan sebelum diskon'),('NET SALES',money(report['net_sales']),'Penjualan bersih'),('GROSS SALES',money(report['gross_sales']),'Penjualan kotor')]
    kpi_html='<div class="kpi-grid">'+''.join(f'<div class="kpi-card"><div class="kpi-label">{a}</div><div class="kpi-value">{b}</div><div class="kpi-sub">{c}</div></div>' for a,b,c in kpis)+'</div>'
    st.markdown(kpi_html,unsafe_allow_html=True)
    info=st.columns(3)
    info[0].write('**Nama file**'); info[0].write(st.session_state.file_name)
    info[1].write('**Tanggal closing dari PDF**'); info[1].write(report.get('closing_date') or 'Tidak terbaca')
    info[2].write('**Jumlah halaman**'); info[2].write(str(report['pages']))

    st.markdown('---')
    st.markdown('## Report Closing + Review Operasional')
    st.caption('Format laporan ringkas mengikuti referensi Anda. Outlet, tanggal, sales, porsi mie, dan TC dibaca otomatis.')
    channels=report.get('channel_qty',{})
    di=float(channels.get('DINE IN',0)); ta=float(channels.get('TAKE AWAY',0)); total=di+ta
    di_pct=di/total*100 if total else 0; ta_pct=ta/total*100 if total else 0
    ac=float(report.get('net_sales',0))/float(report.get('pax_total',0) or 1)
    closing_text=(
        f"REPORT CLOSING\nOUTLET       : {report.get('outlet') or 'Tidak terbaca'}\nTANGGAL      : {report.get('closing_date') or 'Tidak terbaca'}\n\n"
        f"SALES GROSS  : {money(report.get('gross_sales',0))}\nSALES NET    : {money(report.get('net_sales',0))}\n"
        f"PORSI MIE    : {fmt_int(report.get('mie_portions',0))}\nTC           : {fmt_int(report.get('pax_total',0))}\nAC           : {money(ac)}\n\n"
        f"RASIO DINE IN / TAKE AWAY\nDINE IN      : {di_pct:.1f}%\nTAKE AWAY    : {ta_pct:.1f}%\n\n"
        f"LAPORAN KEUANGAN - PAYMENT RECAP\n"
        + (''.join(f'{method:<22}: {money(amount)}\n' for method, amount in report.get('payments', {}).items()) or 'Belum ada data pembayaran\n')
        + f"TOTAL PAYMENT          : {money(sum(report.get('payments', {}).values()))}\n\n"
        f"REVIEW OPERASIONAL\n"
        f"1.\n2.\n3."
    )
    st.caption('Teks laporan dapat diedit langsung. Isi Review Operasional 1–3 secara manual, lalu salin seluruh laporan.')
    if st.session_state.get('closing_report_file') != st.session_state.get('file_name'):
        st.session_state.closing_report_editor = closing_text
        st.session_state.closing_report_file = st.session_state.get('file_name')
    elif 'closing_report_editor' not in st.session_state:
        st.session_state.closing_report_editor = closing_text
    st.text_area(
        'REPORT CLOSING + REVIEW OPERASIONAL (bisa diedit)',
        key='closing_report_editor',
        height=390,
        label_visibility='collapsed',
    )
    copy_buttons({'SALIN LAPORAN': st.session_state.closing_report_editor}, 'closing-report')
    st.markdown('### Rasio Dine In / Take Away')
    if total:
        di_angle=di_pct*3.6
        pie_html=f'''<div style="display:flex;align-items:center;gap:22px;flex-wrap:wrap;padding:10px 0;color:var(--text-color)">
        <div style="width:150px;height:150px;border-radius:50%;background:conic-gradient(#2878c8 0 {di_angle:.2f}deg,#e7a83e {di_angle:.2f}deg 360deg);display:grid;place-items:center;flex:none"><div style="width:88px;height:88px;border-radius:50%;background:var(--secondary-background-color);display:grid;place-items:center;font-weight:800;color:var(--text-color)">MIX</div></div>
        <div style="display:grid;gap:10px"><div><span style="display:inline-block;width:11px;height:11px;border-radius:3px;background:#2878c8;margin-right:8px"></span><b>Dine In</b> · {fmt_int(di)} porsi · {di_pct:.1f}%</div><div><span style="display:inline-block;width:11px;height:11px;border-radius:3px;background:#e7a83e;margin-right:8px"></span><b>Take Away</b> · {fmt_int(ta)} porsi · {ta_pct:.1f}%</div></div></div>'''
        st.markdown(pie_html,unsafe_allow_html=True)
    else: st.info('Data transaksi Dine In dan Take Away tidak tersedia untuk dibuatkan diagram.')

    st.markdown('---')
    st.markdown('## Rekap Qty per Kategori')
    st.caption('Urutan kategori: Mie, Dimsum, Beverages, Beverages Nestle, Es Buah, Beverage Forest - AW, Es Krim, Packaging, lalu Paket.')
    sold=report['sold_items']
    for idx,category in enumerate(CATEGORY_ORDER):
        if category=='BEVERAGES FOREST - AW':
            rows=make_rows(get_aw_products(sold),sold)
        else:
            rows=packaging_breakdown(sold) if category=='PACKAGING' else make_rows(CATEGORIES[category],sold)
        render_category(category,rows,idx)
        if category == 'PAKET':
            st.markdown('#### Breakdown Isi Paket')
            package_rows = package_breakdown_rows(sold)
            if package_rows:
                st.dataframe(pd.DataFrame(package_rows), use_container_width=True, hide_index=True)
                st.caption('Isi paket dihitung dari jumlah paket terjual dikalikan komponen per paket. Ini hanya rincian menu penyusun, bukan perhitungan Usage Bahan atau BOM.')
            else:
                st.info('Tidak ada penjualan Paket Fest atau Gacoan Combat pada PDF ini.')
else:
    st.info('Belum ada laporan. Unggah PDF PROMIX di atas untuk menampilkan seluruh ringkasan dan rekap dalam satu halaman panjang.')

st.markdown('<div class="footer-note">PROMIX PDF READER · Developed By Fatimah</div>',unsafe_allow_html=True)
