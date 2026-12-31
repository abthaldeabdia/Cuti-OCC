import sqlite3, io, re, shutil, subprocess, tempfile, datetime as dt
from pathlib import Path
from flask import Flask, request, redirect, send_file, abort, render_template_string, g
from doc import isi, BULAN, daftar, rentang, teks_tanggal

DIR = Path(__file__).parent
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024

def q(sql, *a):
    if "db" not in g:
        g.db = sqlite3.connect(DIR / "cuti.db"); g.db.row_factory = sqlite3.Row
        g.db.executescript((DIR / "schema.sql").read_text())
        if "tanggal" not in [r["name"] for r in g.db.execute("PRAGMA table_info(cuti)")]:
            g.db.execute("ALTER TABLE cuti ADD COLUMN tanggal TEXT")
    with g.db: return g.db.execute(sql, a).fetchall()

@app.teardown_appcontext
def tutup(e):
    if "db" in g: g.db.close()

@app.before_request
def asal():
    o = request.headers.get("Origin")
    if request.method == "POST" and o and o != request.host_url.rstrip("/"): abort(403)

def png(nama="ttd"):
    f = request.files.get(nama)
    b = f.read() if f else b""
    if b and not b.startswith(b"\x89PNG"): abort(400, "Tanda tangan harus file PNG")
    return b

def terpakai(uid, tahun, sebelum=10**12):
    return q("SELECT COALESCE(SUM(hari),0) n FROM cuti WHERE user_id=? AND jenis='Tahunan' AND substr(mulai,1,4)=? AND id<?", uid, str(tahun), sebelum)[0]["n"]

def per_bulan(uid, tahun):
    """Hari cuti tahunan per bulan; totalnya sama dengan kolom Terpakai."""
    bulan = [0] * 12
    for c in q("SELECT * FROM cuti WHERE user_id=? AND jenis='Tahunan' AND substr(mulai,1,4)=?", uid, str(tahun)):
        a = dt.date.fromisoformat(c["mulai"])
        kerja = [d for d in daftar(c) if d.weekday() < 5][:c["hari"]]
        for d in kerja: bulan[d.month-1 if d.year == a.year else 11] += 1
        bulan[a.month-1] += c["hari"] - len(kerja)
    return bulan

@app.get("/")
def home():
    ini = dt.date.today().year
    th = request.args.get("th", ini, type=int)
    tahun = sorted({ini, ini+1, th} | {int(r["t"]) for r in q("SELECT DISTINCT substr(mulai,1,4) t FROM cuti")})
    users = q("SELECT * FROM users WHERE aktif=1 ORDER BY nama")
    edit = next((u for u in users if str(u["id"]) == request.args.get("edit")), None)
    return render_template_string((DIR / "index.html").read_text(encoding="utf-8"), users=users, edit=edit, th=th,
        tahun=tahun, bulan={u["id"]: per_bulan(u["id"], th) for u in users},
        pakai={u["id"]: terpakai(u["id"], th) for u in users},
        pejabat={r["peran"]: r for r in q("SELECT * FROM pejabat")},
        cuti=[dict(c, teks=teks_tanggal(daftar(c))) for c in q("SELECT c.*, u.nama FROM cuti c JOIN users u ON u.id=c.user_id ORDER BY c.id DESC")])

@app.get("/ttd/<jenis>/<kunci>")
def lihat_ttd(jenis, kunci):
    sql = {"user": "SELECT ttd FROM users WHERE id=?", "pejabat": "SELECT ttd FROM pejabat WHERE peran=?"}.get(jenis)
    r = q(sql, kunci) if sql else None
    if not r or not r[0]["ttd"]: abort(404)
    return send_file(io.BytesIO(r[0]["ttd"]), mimetype="image/png", max_age=0)

@app.post("/user")
def user():
    f, ttd = request.form, png()
    data = [f[k].strip() for k in ("nama","nik","alamat","hp","divisi","jatah")]
    if not all(data): abort(400, "Data belum lengkap")
    try:
        if f.get("id"):
            q("UPDATE users SET nama=?,nik=?,alamat=?,hp=?,divisi=?,jatah=? WHERE id=?", *data, f["id"])
            if ttd: q("UPDATE users SET ttd=? WHERE id=?", ttd, f["id"])
        else:
            if not ttd: abort(400, "Upload tanda tangan dulu")
            q("INSERT INTO users(nama,nik,alamat,hp,divisi,jatah,ttd) VALUES(?,?,?,?,?,?,?)", *data, ttd)
    except sqlite3.IntegrityError: abort(400, "NIK sudah dipakai")
    return redirect("/")

@app.post("/user/<int:i>/hapus")
def hapus_user(i):
    q("UPDATE users SET aktif=0 WHERE id=?", i); return redirect("/")

def simpan_pejabat():
    for peran in ("leader", "atasan"):
        nama, ttd = request.form["nama_" + peran].strip(), png("ttd_" + peran)
        if not nama: abort(400, "Isi nama " + peran)
        if ttd: q("INSERT OR REPLACE INTO pejabat VALUES(?,?,?)", peran, nama, ttd)
        elif q("SELECT 1 FROM pejabat WHERE peran=?", peran): q("UPDATE pejabat SET nama=? WHERE peran=?", nama, peran)
        else: abort(400, "Upload tanda tangan " + peran)

@app.post("/cuti")
def ajukan():
    simpan_pejabat()
    f = request.form
    pilih = set()
    for m, n in zip(f.getlist("mulai"), f.getlist("sampai")):
        a = dt.date.fromisoformat(m); b = dt.date.fromisoformat(n or m)
        if b < a or (b - a).days > 366: abort(400, "Cek tanggalnya")
        pilih.update(rentang(a, b))
    if not pilih: abort(400, "Isi tanggal cuti")
    pilih = sorted(pilih)
    if pilih[0].year != pilih[-1].year: abort(400, "Beda tahun, buat form terpisah")
    hari = int(f["hari"] or sum(d.weekday() < 5 for d in pilih))
    u = q("SELECT * FROM users WHERE id=? AND aktif=1", f["user_id"])
    if not u or hari < 1: abort(400, "Cek karyawan dan tanggalnya")
    if any(set(pilih) & set(daftar(c)) for c in q("SELECT * FROM cuti WHERE user_id=?", u[0]["id"])):
        abort(400, "Tanggal bentrok dengan cuti yang sudah ada")
    if f["jenis"] == "Tahunan" and terpakai(u[0]["id"], pilih[0].year) + hari > u[0]["jatah"]:
        abort(400, "Sisa cuti tidak cukup")
    q("INSERT INTO cuti(user_id,jenis,mulai,sampai,hari,keperluan,tanggal) VALUES(?,?,?,?,?,?,?)",
      u[0]["id"], f["jenis"], pilih[0].isoformat(), pilih[-1].isoformat(), hari, f["keperluan"].strip(),
      ",".join(d.isoformat() for d in pilih))
    return redirect("/#riwayat")

@app.post("/cuti/<int:i>/hapus")
def hapus_cuti(i):
    q("DELETE FROM cuti WHERE id=?", i); return redirect("/#riwayat")

def nama_file(nama, mulai, ext):
    d = dt.date.fromisoformat(mulai)
    bersih = re.sub(r"[^A-Za-z0-9.]+", "_", nama).strip("_")
    return f"FORM_CUTI_{BULAN[d.month-1]}_{d.year}_{bersih}.{ext}"

@app.get("/cuti/<int:i>.<ext>")
def unduh(i, ext):
    r = q("SELECT * FROM cuti WHERE id=?", i)
    if not r or ext not in ("docx", "pdf"): abort(404)
    c = r[0]
    u = q("SELECT * FROM users WHERE id=?", c["user_id"])[0]
    p = {r["peran"]: r for r in q("SELECT * FROM pejabat")}
    if len(p) < 2: abort(400, "Isi data Leader dan Atasan dulu")
    if not (u["alamat"] and u["hp"] and u["ttd"]): abort(400, "Lengkapi alamat, nomor HP, dan tanda tangan user ini dulu (tab User, klik Edit)")
    sudah = terpakai(u["id"], c["mulai"][:4], i)
    sisa = u["jatah"] - sudah - (c["hari"] if c["jenis"] == "Tahunan" else 0)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "cuti.docx"
        isi(DIR / "template.docx", u, c, p, sudah, sisa, d)
        if ext == "pdf":
            so = shutil.which("soffice") or shutil.which("libreoffice")
            for x in (r"C:\Program Files\LibreOffice\program\soffice.exe", "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
                if not so and Path(x).exists(): so = x
            try:
                if so: subprocess.run([so, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(d)], check=True, timeout=90)
                else:
                    from docx2pdf import convert
                    convert(str(d), str(d.with_suffix(".pdf")))
            except Exception: abort(500, "PDF gagal. Install LibreOffice atau Microsoft Word.")
        data = d.with_suffix("." + ext).read_bytes()
    return send_file(io.BytesIO(data), as_attachment=True, download_name=nama_file(u["nama"], c["mulai"], ext))

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
