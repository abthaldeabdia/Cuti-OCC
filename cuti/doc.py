import io, re, datetime as dt
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt, Inches
from docx.enum.text import WD_TAB_LEADER
BULAN = "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split()

def tgl(s):
    d = dt.date.fromisoformat(s)
    return f"{d.day} {BULAN[d.month-1]} {d.year}"

def rentang(a, b):
    return [a + dt.timedelta(n) for n in range((b - a).days + 1)]

def daftar(c):
    """Semua tanggal dalam satu pengajuan (data lama cuma punya mulai-sampai)."""
    if "tanggal" in c.keys() and c["tanggal"]:
        return [dt.date.fromisoformat(x) for x in c["tanggal"].split(",")]
    return rentang(dt.date.fromisoformat(c["mulai"]), dt.date.fromisoformat(c["sampai"]))

def teks_tanggal(hari_cuti):
    """Gabungkan tanggal berurutan: '2 s/d 3 Desember 2026, 10 Desember 2026'."""
    grup = []
    for x in sorted(hari_cuti):
        if grup and (x - grup[-1][1]).days == 1: grup[-1][1] = x
        else: grup.append([x, x])
    return ", ".join(tgl(a.isoformat()) + ("" if a == b else " s/d " + tgl(b.isoformat())) for a, b in grup)

def ganti(p, pola, baru):
    """Ganti teks yang terpecah di beberapa run tanpa merusak format/gambar."""
    runs = p.runs
    m = re.search(pola, "".join(r.text for r in runs))
    if not m: return
    pos, sudah = 0, False
    for r in runs:
        t = r.text; a, b = pos, pos + len(t); pos = b
        if b <= m.start() or a >= m.end(): continue
        r.text = t[:max(m.start()-a, 0)] + ("" if sudah else baru) + t[max(m.end()-a, 0):]
        sudah = True

def pasang_ttd(doc, cell, png):
    for d in cell._tc.iter(qn("w:drawing")):
        blip = next(d.iter(qn("a:blip")), None)
        if blip is None: continue
        rid, img = doc.part.get_or_add_image(io.BytesIO(png))
        blip.set(qn("r:embed"), rid)
        ext = next(d.iter(qn("wp:extent")))
        w, h = int(ext.get("cx")), int(ext.get("cy"))
        k = min(w / img.px_width, h / img.px_height)
        size = (str(int(img.px_width*k)), str(int(img.px_height*k)))
        for e in [ext, *d.iter(qn("a:ext"))]:
            if e.get("cx"): e.set("cx", size[0]); e.set("cy", size[1])

def badan(cell, u, c, sudah, sisa):
    """Susun ulang isi form dengan kolom tetap, supaya teks panjang turun sejajar."""
    contoh = next(r for p in cell.paragraphs for r in p.runs if r.text.strip())
    font, ukuran = contoh.font.name or "Arial", contoh.font.size or Pt(9)
    lebar = cell.width or Inches(6.3)
    for e in list(cell._tc):
        if e.tag != qn("w:tcPr"): cell._tc.remove(e)

    def atur(p, teks, kiri=.3, gantung=0, tabs=(), jarak=5):
        f = p.paragraph_format
        f.space_before, f.space_after, f.line_spacing = Pt(0), Pt(jarak), 1.0
        f.left_indent, f.first_line_indent = Inches(kiri + gantung), Inches(-gantung)
        for t in tabs:
            pos, titik = t if isinstance(t, tuple) else (t, False)
            f.tab_stops.add_tab_stop(Inches(pos), leader=WD_TAB_LEADER.DOTS if titik else WD_TAB_LEADER.SPACES)
        r = p.add_run(teks); r.font.name, r.font.size = font, ukuran

    def baris(teks, **k):
        atur(cell.add_paragraph(), teks, **k)

    tanggal = teks_tanggal(daftar(c))
    jenis = ["☒" if c["jenis"] == x else "☐" for x in ("Tahunan", "Bersalin", "Alasan Penting")]
    baris("")
    baris("Kepada\t: Divisi SDM", tabs=[1.65])

    # Dari dan Divisi berdampingan, masing-masing turun di kolomnya sendiri
    tb = cell.add_table(rows=1, cols=3)
    cell._tc.remove(cell.paragraphs[-1]._p)  # buang baris kosong otomatis
    tb.autofit = False
    kolom = (1.65, 3.25, 1.65)
    for g, w in zip(tb._tbl.tblGrid.findall(qn("w:gridCol")), kolom):
        g.set(qn("w:w"), str(int(w * 1440)))
    for sel, w, teks, kiri, gantung in zip(tb.rows[0].cells, kolom,
            ("Dari", f": {u['nama']} / {u['nik']}", f"Divisi : {u['divisi']}"), (.22, 0, 0), (0, .09, .48)):
        sel.width = Inches(w)
        atur(sel.paragraphs[0], teks, kiri=kiri, gantung=gantung)

    atur(cell.add_paragraph(), "Dengan ini mengajukan untuk melaksanakan cuti")
    baris(f"- Tanggal\t: {tanggal}", kiri=1.35, gantung=1.0, tabs=[2.35])
    baris(f"- Selama\t: {c['hari']} Hari", kiri=1.35, gantung=1.0, tabs=[2.35])
    baris(f"Keperluan\t- {c['keperluan']}", gantung=1.2, tabs=[1.5])
    baris("-", kiri=1.5); baris("-", kiri=1.5)
    baris(f"Jenis Cuti\t{jenis[0]} Tahunan\t{jenis[1]} Bersalin\t{jenis[2]} Alasan Penting\t* Beri tanda silang",
          tabs=[1.5, 2.65, 3.65, 5.1])
    baris(f"Alamat cuti / Telp\t1. {u['alamat']} / {u['hp']} \t", gantung=1.2, tabs=[1.5, (6.35, True)])
    baris("2. \t", kiri=1.5, tabs=[(6.35, True)])
    baris("Periode Hak Cuti :")
    for label, n in (("Cuti Yang Akan Diambil", c["hari"]), ("Cuti Yang Sudah Diambil", sudah), ("Sisa Hak Cuti", sisa)):
        baris(f"–  {label}\t:\t {n} \tHari", kiri=1.55, tabs=[3.15, (3.6, True), (4.3, True)])
    baris("Demikian permohonan cuti saya ajukan untuk dapat dipertimbangkan sebagaimana mestinya.", kiri=.22)

def isi(template, u, c, pejabat, sudah, sisa, out):
    doc = Document(template)
    t = doc.tables[0]
    badan(t.rows[1].cells[0], u, c, sudah, sisa)
    orang = [(pejabat["leader"], "Irfan Setiawan"), (pejabat["atasan"], "Masud Bayu Sadewo"), (u, "Abthal Deabdia Auzan")]
    for cell, (o, contoh) in zip(t.rows[2].cells, orang):
        for par in cell.paragraphs:
            ganti(par, r"\$t\w*[._]\w+", "")
            ganti(par, r" ?\(\$name\)", "")
            ganti(par, contoh, o["nama"])
            if len(o["nama"]) > 24 and o["nama"] in par.text:
                for r in par.runs: r.font.size = Pt(max(7, 9 * 30 / len(o["nama"])))
        pasang_ttd(doc, cell, o["ttd"])
    doc.save(out)
