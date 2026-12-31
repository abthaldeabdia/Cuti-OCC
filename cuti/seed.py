import sqlite3
from pathlib import Path

DIR = Path(__file__).parent
DATA = """B0221459,Abthal Deabdia Auzan
B02251148,Irfan Setiawan
B0221369,Ryan Kamarullah
B0226314,Refaldi
B02251149,Abdul Rahman Sudirman
B02251260,Jonathan Jeremia Valentino Vici Sitohang
B0223088,Muhammad Anzar Kurniawan
B0224467,Elmanuela Sigalingging
B0226432,Diki
B02251150,Siti Khairiyah
B0223247,Abdul Aziz
B0221553,Fergiane Putri
B0221676,Sofyang
B0226787,Akmalsyah Demas Zikri
B0221495,Shofi Kholili Rohman
B0222510,M.Rizky Haldyana"""

KONTAK = """081280901381|Jl. Rawajati Gg. Porti RT 08 / 001 No. 23 Rawajati, Kalibata, Jakarta Selatan 12750
081288819916|Ciledug Indah 2 Tangerang
081212382013|Jl. Kalibaru Timur IV no. 44 RT 006 RW 013, Cilincing
089662280625|Jl. Assyafiiyah Gg. Haji Mus Rt.005 / Rw.03 No. 115 Kel. Cilangkap Kec. Cipayung Jakarta Timur 13870
081283091438|Jl.Kayu manis No.6 Rt.01/Rw.02 Kel.Pondok Cabe Udik Kec.Pamulang
082262699106|Jl. Salam Raya No 21H, Kebon Jeruk, Jakarta Barat
081280802011|Cijujung RT 01 / 02 Kec. Sukaraja Kab. Bogor
081218369797|Pondok Ungu Permai blok AK 23/18 Jl. Kenanga II, Bekasi Utara
085872501437|Gg. Haji Sobari No.76, RT.03/RW.01, Karangmekar, Kec. Cimahi Tengah, Kota Cimahi, Jawa Barat 40523
087776566101|Jalan Tanjung Duren Dalam V gang 5 no.8
082114837586|Jl. Assyafiiyah Gang. Haji Mus Rt.005 / Rw.03 Kel. Cilangkap Kec. Cipayung Jakarta Timur 13870
085156180431|Pondok Damai H6/16 Cileungsi
085299252276|Jl Nipa nipa lrg 3 no 9 kel/kec Antang manggala Makassar
081394378259|Jl. Rawajati Gg. Porti RT 08 / 001 No. 23 Rawajati, Kalibata, Jakarta Selatan 12750
081313125821|Jl. Cinusa Hilir, Kp. Cinusa RT/RW 003/002, Kec. Cisayong, Kab. Tasikmalaya, Jawa Barat.
087794220221|Jl. Pegangsaan Dua RT 005 / 01 No 19 Kel. Pegangsaan Dua Kec. Kelapa Gading Jakarta Utara""".splitlines()

db = sqlite3.connect(DIR / "cuti.db")
db.executescript((DIR / "schema.sql").read_text())
baru = 0
with db:
    for baris in DATA.splitlines():
        nik, nama = baris.split(",")
        if db.execute("UPDATE users SET nik=? WHERE nama=?", (nik, nama)).rowcount:
            continue
        db.execute("INSERT INTO users(nama,nik,alamat,hp,divisi,ttd) VALUES(?,?,'','','OCC Team LinkAja',x'')", (nama, nik))
        baru += 1
with db:
    for baris, kontak in zip(DATA.splitlines(), KONTAK):
        hp, alamat = kontak.split("|")
        db.execute("UPDATE users SET hp=?, alamat=? WHERE nama=?", (hp, alamat, baris.split(",")[1]))
    db.execute("UPDATE users SET divisi='OCC Team LinkAja' WHERE divisi='OCC Team Linkaja'")
print(baru, "user baru, total", db.execute("SELECT COUNT(*) FROM users WHERE aktif=1").fetchone()[0])
db.close()
