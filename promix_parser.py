from __future__ import annotations
import re
import io
from collections import defaultdict
import pdfplumber

NUM = r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?"

def to_number(value: str) -> float:
    value = value.strip().replace('.', '').replace(',', '.')
    try: return float(value)
    except ValueError: return 0.0

def fmt_int(n):
    try: return f"{int(round(float(n))):,}".replace(',', '.')
    except Exception: return str(n)


def packaging_breakdown(sold_items: dict) -> list[dict]:
    """Return component quantities from POS packaging subtotal rows.

    CUP is the subtotal for cup sizes 12/14/16; STYROFOAM is the subtotal
    for Styrofoam Mie/Dimsum. 14 OZ, 16 OZ and MIE are component rows.
    The residual is assigned to Cup 12 and Styrofoam Dimsum respectively.
    """
    def qty(names, mode):
        wanted={re.sub(r'[^A-Z0-9]+',' ',n.upper()).strip() for n in names}
        return sum(float(v.get(mode,0) or 0) for k,v in sold_items.items()
                   if re.sub(r'[^A-Z0-9]+',' ',k.upper()).strip() in wanted)
    rows=[]
    for label, aliases, fn in (
        ('Cup 12', None, lambda mode: max(0, qty(['CUP'],mode)-qty(['14 OZ'],mode)-qty(['16 OZ'],mode))),
        ('Cup 14', None, lambda mode: qty(['14 OZ'],mode)),
        ('Cup 16', None, lambda mode: qty(['16 OZ'],mode)),
        ('Styrofoam Mie', None, lambda mode: qty(['MIE'],mode)),
        ('Styrofoam Dimsum', None, lambda mode: max(0, qty(['STYROFOAM'],mode)-qty(['MIE'],mode))),
    ):
        di=int(round(fn('DINE IN'))); ta=int(round(fn('TAKE AWAY')))
        rows.append({'Menu':label,'Dine In':di,'Take Away':ta,'Total':di+ta})
    cup_di=int(round(qty(['CUP'],'DINE IN'))); cup_ta=int(round(qty(['CUP'],'TAKE AWAY')))
    foam_di=int(round(qty(['STYROFOAM'],'DINE IN'))); foam_ta=int(round(qty(['STYROFOAM'],'TAKE AWAY')))
    # Subtotals from the source PDF are validation values, not additional sales.
    # Show only components plus one overall packaging total in the dashboard.
    component_rows=list(rows)
    rows.append({'Menu':'TOTAL PACKAGING',
                 'Dine In':sum(r['Dine In'] for r in component_rows),
                 'Take Away':sum(r['Take Away'] for r in component_rows),
                 'Total':sum(r['Total'] for r in component_rows)})
    return rows


def extract_pdf(file_bytes: bytes) -> dict:
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        pages = [p.extract_text(layout=False) or '' for p in pdf.pages]
    text = '\n'.join(pages)
    flat = re.sub(r'\s+', ' ', text)
    def find_money(label):
        m = re.search(rf'{re.escape(label)}\s+({NUM})', flat, re.I)
        return to_number(m.group(1)) if m else 0
    pax = find_money('Pax Total')
    outlet_match = re.search(r'\b(\d{4}\.[A-Z0-9_-]+)\b', text, re.I)
    outlet = outlet_match.group(1).upper() if outlet_match else ''
    sales = find_money('Sales Total')
    net = find_money('Net Sales')
    gross = find_money('Gross Sales')
    # Payment recap is informational; Void/Cancel totals are not subtracted again
    # because POS has already removed those products from Sales By Menu.
    payments = {}
    payment_section = re.search(r'Sales Payment Recapitulation\s+Payment Method\s+Payment Amount(.*?)(?:\nTOTAL\s+' + NUM + r')', text, re.I | re.S)
    if payment_section:
        for payment_line in payment_section.group(1).splitlines():
            line = re.sub(r'\s+', ' ', payment_line).strip()
            pm = re.match(rf'^(.*?)\s+({NUM})\s*$', line)
            if pm:
                method = pm.group(1).strip()
                if method and method.upper() != 'TOTAL':
                    payments[method] = to_number(pm.group(2))
    # Shift closing information
    closing_date = ''
    m = re.search(r'(\d{2}-\d{2}-\d{4})\s+\d{2}:\d{2}:\d{2}', text)
    if m: closing_date = m.group(1)
    # Find Sales By Menu region, stopping before Non Sales By Menu.
    start = text.lower().find('sales by menu')
    end = text.lower().find('non sales by menu', start + 1)
    section = text[start:end if end > start else len(text)] if start >= 0 else ''
    sold = defaultdict(lambda: {'DINE IN': 0.0, 'TAKE AWAY': 0.0})
    current_mode = None
    current_parent = None
    in_beverage_options = False
    # Product records are lines ending in Qty and Value; totals and headings are skipped.
    for raw in section.splitlines():
        line = re.sub(r'\s+', ' ', raw).strip()
        if not line: continue
        upper = line.upper()
        # Complimentary sections are not paid sales; their items must not
        # leak into the previous channel's sold-item quantity.
        if 'COMPLIMENT' in upper:
            current_mode = None; current_parent = None; in_beverage_options = False; continue
        if upper.startswith('BEVERAGES ISIAN'):
            in_beverage_options = True; current_parent = None; continue
        if upper.startswith('MIE ISIAN'):
            in_beverage_options = False; current_parent = None; continue
        if upper in {'DIMSUM','ES BUAH','MIE','PACKAGING','PAKET','BEVERAGES','BEVERAGES ICE.','BEVERAGES ICE'}:
            in_beverage_options = False; current_parent = None; continue
        if 'DINE IN' in upper:
            current_mode = 'DINE IN'
            head = re.sub(r'\s+DINE IN.*$', '', upper).strip()
            if head and head not in {'BEVERAGES','DIMSUM','ES BUAH','MIE','PACKAGING','PAKET'}: current_parent = head
            continue
        if 'TAKE AWAY' in upper or re.search(r'\bTA\s*$', upper):
            current_mode = 'TAKE AWAY'
            head = re.sub(r'\s+(TAKE AWAY|TA)\s*$', '', upper).strip()
            if head and head not in {'BEVERAGES','DIMSUM','ES BUAH','MIE','PACKAGING','PAKET'}: current_parent = head
            continue
        if upper.startswith('TOTAL') or upper in {'DESCRIPTION QTY VALUE','SALES BY MENU'}:
            continue
        if current_mode is None: continue
        # Extract trailing qty and value; first number is qty, last number is value.
        m = re.match(rf'^(.*?)\s+({NUM})\s+({NUM})\s*$', line)
        if not m: continue
        name = m.group(1).strip(' .-').upper()
        if name.startswith('LEVEL ') and current_parent:
            name = current_parent + ' ' + name
        if in_beverage_options and name in {'HOT','ICED'} and current_parent:
            name = current_parent + ' ' + ('ICE' if name == 'ICED' else 'HOT')
        if not name or name.startswith('TOTAL') or name in {'DESCRIPTION','QTY','VALUE'}: continue
        # Filter likely option/variant lines for the sales dashboard.
        qty = to_number(m.group(2))
        if qty <= 0: continue
        sold[name][current_mode] += qty
    # Category mapping based on the report's Sales By Menu headings and supplied menu grouping.
    categories = {
      'Mie': ['MIE GACOAN','MIE HOMPIMPA','MIE SUIT'],
      'Paket': ['GACOAN COMBAT A','GACOAN COMBAT B','PAKET FEST C'],
      'Dimsum': ['LUMPIA UDANG','PANGSIT GORENG','SIOMAY','UDANG KEJU','UDANG RAMBUTAN'],
      'Beverages': ['AIR MINERAL'],
      'Beverages Nestle': ['LEMON TEA','MILO','ORANGE','TEA','TEH TARIK','THAI GREEN TEA','THAI TEA'],
      'Beverages Forest - AW': ['VANILLA LATTE'],
      'Packaging': ['14 OZ','16 OZ','CUP','DIMSUM','MIE','STYROFOAM','STYROFOAM MIE','STYROFOAM DIMSUM']
    }
    rekap = {c:{'Dine In':0,'Take Away':0,'Total':0} for c in categories}
    for name, modes in sold.items():
        for cat, names in categories.items():
            if name in names:
                rekap[cat]['Dine In'] += modes['DINE IN']
                rekap[cat]['Take Away'] += modes['TAKE AWAY']
                break
    for v in rekap.values(): v['Total']=v['Dine In']+v['Take Away']
    # Porsi mie dihitung dari subtotal kategori POS yang berdiri sendiri:
    # 'Total - MIE' + 'Total - MIE.' (Dine In dan Take Away).
    # Jangan gunakan 'MIE ISIAN' karena itu hanya rincian level/varian,
    # dan jangan gunakan item 'MIE' pada kategori Packaging.
    mie_portions = 0.0
    for line in text.splitlines():
        m = re.match(rf'^\s*Total\s*-\s*MIE(\.)?\s+(?:DINE IN|TAKE AWAY)\s+({NUM})(?:\s|$)', line, re.I)
        if m:
            mie_portions += to_number(m.group(2))
    # Channel mix from POS category subtotals. This avoids double-counting
    # beverage hot/ice option rows and menu-level parent/detail rows. Packaging
    # is intentionally excluded because it is not a food/drink sale.
    channel_qty = {'DINE IN': 0.0, 'TAKE AWAY': 0.0}
    channel_categories = ('BEVERAGES','DIMSUM','ES BUAH','MIE','GACOAN COMBAT','PAKET FEST')
    for category in channel_categories:
        for mode in channel_qty:
            matches = re.findall(rf'Total\s*-\s*{re.escape(category)}\s+{re.escape(mode)}\s+({NUM})', text, re.I)
            # MIE has a separate POS subcategory (MIE.) in addition to the main MIE group.
            # Both subtotals represent sold noodle portions and are included.
            if matches:
                channel_qty[mode] += sum(to_number(x) for x in matches)
    return {'outlet':outlet,'mie_portions':mie_portions,'channel_qty':channel_qty,'pax_total':pax,'sales_total':sales,'net_sales':net,'gross_sales':gross,'payments':payments,
            'closing_date':closing_date,'sold_items':{k:dict(v) for k,v in sold.items()},'rekap':rekap,
            'pages':len(pages),'raw_text':text}
