"""KantongPlan: planner keuangan dan jatah ojol mahasiswa (satu file).

Jalankan: streamlit run app.py   (harga_ojol.py harus satu folder dengan file ini)
"""
import matplotlib.pyplot as plt
import streamlit as st

from harga_ojol import estimasi_harga, muat_model_harga

# ===================== TAHAP 1: PENGATURAN =====================
DANA_DARURAT_DEFAULT = 0.10  # 10% uang bulanan (bisa diubah pengguna)
BATAS_AMAN = 0.20            # sisa >= 20% uang bulanan = "Aman"
MINGGU_PER_BULAN = 4
BATAS_JALAN_KM = 2.0         # jalan kaki dianggap layak jika jarak <= 2 km
KECEPATAN_JALAN = 5.0        # km/jam
SKOR_DASAR_PULANG = 1        # setiap perjalanan pulang bernilai minimal 1
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]

# Proporsi bawaan dari uang bulanan (asumsi awal; ganti dengan rata-rata survei jika ada)
PROPORSI_DEFAULT = {"makan": 0.30, "tempat_tinggal": 0.25, "kuliah": 0.08,
                    "jajan": 0.07, "kebutuhan_pribadi": 0.05, "lainnya": 0.05}
LABEL = {"makan": "Makan", "tempat_tinggal": "Tempat tinggal", "kuliah": "Kuliah/buku",
         "jajan": "Jajan", "kebutuhan_pribadi": "Kebutuhan pribadi", "lainnya": "Lainnya"}

# Kondisi yang membuat ojol layak dipakai. kunci: (label, skor_berangkat, skor_pulang)
KONDISI = {
    "pagi":  ("Berangkat sebelum 07.00", 2, 0),
    "telat": ("Rawan bangun telat", 3, 0),
    "ujian": ("Ada ujian/presentasi (tidak boleh telat)", 3, 0),
    "malam": ("Pulang malam", 0, 3),
    "padat": ("Jadwal padat/capek", 2, 2),
    "hujan": ("Cuaca hujan", 2, 2),
}


def rupiah(x):
    """Format angka ke Rupiah, contoh 1500000 -> 'Rp 1.500.000'."""
    return "Rp " + f"{x:,.0f}".replace(",", ".")


def ribu(x):
    """Format angka ke 'ribu', contoh 337500 -> 'Rp 338 ribu'."""
    return "Rp " + f"{x / 1000:,.0f}".replace(",", ".") + " ribu"


# ===================== TAHAP 2: ALOKASI OTOMATIS DAN VALIDASI =====================
def alokasi_otomatis(uang_bulanan, proporsi=None):
    """Membagi uang bulanan ke tiap kategori sesuai proporsi bawaan.

    Parameter: uang_bulanan (float), proporsi (dict {kategori: 0-1}, opsional).
    Return: dict {kategori: Rp}, dibulatkan ke ribuan.
    Error: ValueError jika uang bulanan <= 0.
    """
    if uang_bulanan is None or uang_bulanan <= 0:
        raise ValueError("Uang bulanan harus lebih dari 0.")
    proporsi = proporsi or PROPORSI_DEFAULT
    return {k: int(round(uang_bulanan * p / 1000)) * 1000 for k, p in proporsi.items()}


def periksa_alokasi(uang_bulanan, alokasi, persen_darurat=DANA_DARURAT_DEFAULT):
    """Memeriksa apakah alokasi (yang mungkin sudah diedit pengguna) masih wajar.

    Return: dict total_alokasi, dana_darurat, sisa_bebas, melebihi_uang (alokasi > uang),
    kelebihan (Rp), darurat_terganggu (alokasi muat, tapi dana darurat tidak cukup).
    """
    total = sum(alokasi.values())
    darurat = persen_darurat * uang_bulanan
    sisa_bebas = uang_bulanan - total - darurat
    return {"total_alokasi": total, "dana_darurat": darurat, "sisa_bebas": sisa_bebas,
            "melebihi_uang": total > uang_bulanan,
            "kelebihan": max(0, total - uang_bulanan),
            "darurat_terganggu": total <= uang_bulanan and sisa_bebas < 0}


def validasi_input(uang_bulanan, alokasi, hari_kuliah, kondisi_hari, harga_ojol, jarak_km, persen_darurat):
    """Memeriksa input pengguna.

    Parameter:
        uang_bulanan (float), alokasi (dict {kategori: Rp}), hari_kuliah (list[str]),
        kondisi_hari (dict {kunci_kondisi: [hari]}), harga_ojol (Rp), jarak_km,
        persen_darurat (0 sampai 0.5).
    Error: ValueError jika ada input yang tidak masuk akal.
    """
    if uang_bulanan is None or uang_bulanan <= 0:
        raise ValueError("Uang bulanan harus lebih dari 0.")
    for nama, nilai in alokasi.items():
        if nilai < 0:
            raise ValueError(f"Alokasi '{nama}' tidak boleh negatif.")
    if not (0 <= persen_darurat <= 0.5):
        raise ValueError("Dana darurat harus antara 0% dan 50%.")
    if len(hari_kuliah) == 0:
        raise ValueError("Pilih minimal 1 hari kuliah.")
    if harga_ojol is None or harga_ojol <= 0:
        raise ValueError("Harga ojol harus lebih dari 0.")
    if jarak_km is None or jarak_km <= 0:
        raise ValueError("Jarak harus lebih dari 0 km.")
    for kunci, daftar in kondisi_hari.items():
        if kunci not in KONDISI:
            raise ValueError(f"Kondisi '{kunci}' tidak dikenal.")
        for h in daftar:
            if h not in hari_kuliah:
                raise ValueError(f"Hari '{h}' ({KONDISI[kunci][0]}) tidak ada di daftar hari kuliah.")


def hitung_anggaran(uang_bulanan, alokasi, persen_darurat):
    """Menghitung sisa uang dan dana yang boleh dipakai untuk ojol.

    Rumus:
        total_wajib  = jumlah semua alokasi
        sisa         = uang_bulanan - total_wajib
        dana_darurat = persen_darurat x uang_bulanan
        dana_ojol    = max(0, sisa - dana_darurat)
    Return: dict berisi total_wajib, sisa, dana_darurat, dana_ojol.
    """
    total_wajib = sum(alokasi.values())
    sisa = uang_bulanan - total_wajib
    dana_darurat = persen_darurat * uang_bulanan
    dana_ojol = max(0.0, sisa - dana_darurat)
    return {"total_wajib": total_wajib, "sisa": sisa,
            "dana_darurat": dana_darurat, "dana_ojol": dana_ojol}


# ===================== TAHAP 3: SKOR PERJALANAN DAN SORTING =====================
def buat_perjalanan(hari_kuliah, kondisi_hari):
    """Membuat daftar perjalanan 1 minggu beserta skor prioritasnya.

    Skor berangkat = jumlah skor kondisi yang berlaku di hari itu.
    Skor pulang    = SKOR_DASAR_PULANG + jumlah skor kondisi yang berlaku.
    Return: list of dict {"hari", "arah", "skor", "urutan", "alasan"}.
    """
    daftar = []
    for i, h in enumerate(HARI):                 # loop menjaga urutan Senin..Sabtu
        if h not in hari_kuliah:
            continue
        skor_b, skor_p = 0, SKOR_DASAR_PULANG
        alasan_b, alasan_p = [], []
        for kunci, (label, sb, sp) in KONDISI.items():
            if h in kondisi_hari.get(kunci, []):
                skor_b += sb
                skor_p += sp
                if sb > 0:
                    alasan_b.append(label.lower())
                if sp > 0:
                    alasan_p.append(label.lower())
        daftar.append({"hari": h, "arah": "berangkat", "skor": skor_b,
                       "urutan": i * 2, "alasan": alasan_b})
        daftar.append({"hari": h, "arah": "pulang", "skor": skor_p,
                       "urutan": i * 2 + 1, "alasan": alasan_p})
    return daftar


def lebih_prioritas(a, b):
    """True jika perjalanan a harus berada di depan b (skor lebih besar; jika sama, hari lebih awal)."""
    if a["skor"] != b["skor"]:
        return a["skor"] > b["skor"]
    return a["urutan"] < b["urutan"]


def urutkan_perjalanan(daftar):
    """Mengurutkan perjalanan dari prioritas tertinggi (insertion sort buatan sendiri).

    Parameter: daftar (list of dict). Return: list baru yang sudah terurut.
    """
    hasil = list(daftar)
    for i in range(1, len(hasil)):
        kunci = hasil[i]
        j = i - 1
        while j >= 0 and lebih_prioritas(kunci, hasil[j]):
            hasil[j + 1] = hasil[j]
            j -= 1
        hasil[j + 1] = kunci
    return hasil


# ===================== TAHAP 4: KUOTA, JADWAL, STATUS, SARAN =====================
def hitung_kuota(dana_ojol, perjalanan_per_minggu, harga_ojol):
    """Kuota naik ojol per bulan = dana_ojol // harga_ojol, dibatasi jumlah perjalanan sebulan."""
    kuota_dana = int(dana_ojol // harga_ojol)
    kuota_maks = perjalanan_per_minggu * MINGGU_PER_BULAN
    return min(kuota_dana, kuota_maks)


def susun_jadwal(perjalanan_urut, kuota):
    """Membagi kuota bulanan menjadi jadwal mingguan.

    jatah per minggu = kuota // 4 -> diambil dari urutan teratas.
    sisa (kuota % 4) = tambahan di minggu mana saja, kandidatnya perjalanan peringkat berikutnya.
    Return: dict {"per_minggu", "jadwal_mingguan", "ekstra", "kandidat_ekstra"}.
    """
    per_minggu = kuota // MINGGU_PER_BULAN
    ekstra = kuota % MINGGU_PER_BULAN
    jadwal = perjalanan_urut[:per_minggu]
    kandidat = perjalanan_urut[per_minggu] if ekstra > 0 and per_minggu < len(perjalanan_urut) else None
    return {"per_minggu": per_minggu, "jadwal_mingguan": jadwal,
            "ekstra": ekstra, "kandidat_ekstra": kandidat}


def tentukan_status(uang_bulanan, sisa):
    """Status keuangan: Defisit (sisa < 0), Waspada (sisa < 20% uang), selain itu Aman."""
    if sisa < 0:
        return "Defisit"
    if sisa < BATAS_AMAN * uang_bulanan:
        return "Waspada"
    return "Aman"


def hitung_mingguan(uang_bulanan, anggaran, kuota, harga_ojol):
    """Ringkasan pengeluaran per minggu supaya uang aman sampai akhir bulan.

    Return: dict berisi wajib_mingguan, ojol_mingguan, total_mingguan,
    batas_aman_mingguan, ojol_per_minggu (rata-rata), sisa_akhir_bulan, aman_akhir_bulan.
    """
    biaya_ojol = kuota * harga_ojol
    sisa_akhir = anggaran["sisa"] - biaya_ojol
    return {"wajib_mingguan": anggaran["total_wajib"] / MINGGU_PER_BULAN,
            "ojol_mingguan": biaya_ojol / MINGGU_PER_BULAN,
            "total_mingguan": (anggaran["total_wajib"] + biaya_ojol) / MINGGU_PER_BULAN,
            "batas_aman_mingguan": (uang_bulanan - anggaran["dana_darurat"]) / MINGGU_PER_BULAN,
            "ojol_per_minggu": kuota / MINGGU_PER_BULAN,
            "sisa_akhir_bulan": sisa_akhir,
            "aman_akhir_bulan": sisa_akhir >= anggaran["dana_darurat"]}


def analisis_jarak(jarak_km, harga_ojol):
    """Informasi jarak: waktu jalan kaki, harga per km, dan apakah jalan kaki layak."""
    return {"menit_jalan": jarak_km / KECEPATAN_JALAN * 60,
            "harga_per_km": harga_ojol / jarak_km,
            "jalan_kaki_layak": jarak_km <= BATAS_JALAN_KM}


def buat_saran(uang, alokasi, anggaran, kuota, jadwal, status, harga_ojol,
               jarak_km, info_jarak, persen_darurat, dana_tak_terpakai):
    """Menyusun saran yang menjelaskan hasil perhitungan dengan angka-angkanya.

    Return: list of str (teks saran).
    """
    saran = []
    if kuota > 0:
        saran.append(
            f"Jatah ojolmu {rupiah(anggaran['dana_ojol'])} didapat dari uang bulanan {rupiah(uang)} "
            f"dikurangi alokasi {rupiah(anggaran['total_wajib'])} dan dana darurat "
            f"{rupiah(anggaran['dana_darurat'])} ({persen_darurat * 100:.0f}%). Dengan harga "
            f"{rupiah(harga_ojol)} sekali naik, kamu bisa naik ojol {kuota} kali sebulan, "
            f"sekitar {kuota / MINGGU_PER_BULAN:.1f} kali per minggu.")
    else:
        saran.append(
            f"Belum ada jatah ojol: setelah alokasi dan dana darurat, dana yang tersisa "
            f"{rupiah(anggaran['dana_ojol'])}, sedangkan sekali naik butuh {rupiah(harga_ojol)}.")

    terbesar = max(alokasi, key=alokasi.get)
    porsi = alokasi[terbesar] / uang * 100
    teks = f"Pengeluaran terbesarmu adalah {LABEL[terbesar].lower()} ({porsi:.0f}% dari uang bulanan)."
    if porsi > 40:
        teks += " Porsinya cukup dominan, coba cari cara menekannya."
    saran.append(teks)

    if status == "Defisit":
        kurang = -anggaran["sisa"]
        fleksibel = alokasi.get("jajan", 0) + alokasi.get("lainnya", 0)
        teks = f"Alokasimu melebihi uang bulanan sebesar {rupiah(kurang)}."
        if fleksibel >= kurang:
            teks += (f" Mengurangi jajan dan lainnya (total {rupiah(fleksibel)}) sebesar "
                     f"{rupiah(kurang)} sudah cukup untuk menutupnya.")
        else:
            teks += (f" Jajan dan lainnya hanya {rupiah(fleksibel)}, jadi perlu menurunkan "
                     "kategori lain atau menambah pemasukan.")
        saran.append(teks)
    elif status == "Waspada":
        saran.append(f"Sisa uangmu {rupiah(anggaran['sisa'])} ({anggaran['sisa'] / uang * 100:.0f}% "
                     "dari uang bulanan), di bawah batas aman 20%. Catat pengeluaran tiap minggu "
                     "agar tidak kehabisan sebelum akhir bulan.")
    else:
        saran.append(f"Keuanganmu aman: setelah semua alokasi, masih ada sisa {rupiah(anggaran['sisa'])} "
                     f"({anggaran['sisa'] / uang * 100:.0f}% dari uang bulanan).")

    if kuota > 0 and jadwal["jadwal_mingguan"]:
        p = jadwal["jadwal_mingguan"][0]
        alasan = ", ".join(p["alasan"]) if p["alasan"] else "tanpa kondisi khusus"
        saran.append(f"Batasi ojol maksimal {jadwal['per_minggu']} kali per minggu supaya jatahnya tidak "
                     f"habis di awal bulan. Prioritas utama: {p['hari']} ({p['arah']}, {alasan}).")
    elif kuota > 0:
        saran.append(f"Jatahnya hanya {kuota} kali sebulan, jadi pakai saat benar-benar mendesak.")

    menit = info_jarak["menit_jalan"]
    if info_jarak["jalan_kaki_layak"]:
        saran.append(f"Jarak {jarak_km:g} km cukup dekat. Jalan kaki (sekitar {menit:.0f} menit) "
                     "jadi alternatif gratis saat jatah ojol habis.")
    else:
        saran.append(f"Jarak {jarak_km:g} km cukup jauh untuk jalan kaki (sekitar {menit:.0f} menit). "
                     "Saat jatah habis, pakai angkutan umum atau berangkat bareng teman.")

    if dana_tak_terpakai > 0:
        saran.append(f"Ada sisa jatah ojol {rupiah(dana_tak_terpakai)} yang tidak cukup untuk sekali "
                     "naik lagi. Sebaiknya ditabung.")
    saran.append(f"Dana darurat {rupiah(anggaran['dana_darurat'])} jangan dipakai kecuali keadaan mendesak.")
    return saran


def rencana_kantongplan(uang_bulanan, alokasi, hari_kuliah, kondisi_hari, harga_ojol, jarak_km,
                        persen_darurat=DANA_DARURAT_DEFAULT):
    """Fungsi utama: dari input mahasiswa menjadi rencana keuangan, kuota, dan jadwal ojol.

    Return: dict berisi anggaran, status, kuota, jadwal, mingguan, jarak, dana_tak_terpakai, saran.
    Error: ValueError jika input tidak valid.
    """
    hari_kuliah = list(hari_kuliah)
    kondisi_hari = {k: list(v) for k, v in kondisi_hari.items()}
    validasi_input(uang_bulanan, alokasi, hari_kuliah, kondisi_hari, harga_ojol, jarak_km, persen_darurat)

    anggaran = hitung_anggaran(uang_bulanan, alokasi, persen_darurat)
    perjalanan = urutkan_perjalanan(buat_perjalanan(hari_kuliah, kondisi_hari))
    kuota = hitung_kuota(anggaran["dana_ojol"], len(perjalanan), harga_ojol)
    jadwal = susun_jadwal(perjalanan, kuota)
    status = tentukan_status(uang_bulanan, anggaran["sisa"])
    mingguan = hitung_mingguan(uang_bulanan, anggaran, kuota, harga_ojol)
    info_jarak = analisis_jarak(jarak_km, harga_ojol)
    tak_terpakai = anggaran["dana_ojol"] - kuota * harga_ojol
    return {"anggaran": anggaran, "status": status, "kuota": kuota, "jadwal": jadwal,
            "mingguan": mingguan, "jarak": info_jarak, "dana_tak_terpakai": tak_terpakai,
            "saran": buat_saran(uang_bulanan, alokasi, anggaran, kuota, jadwal, status, harga_ojol,
                                jarak_km, info_jarak, persen_darurat, tak_terpakai)}


# ===================== TAHAP 5: TEMA PINK DAN HEADER =====================
NAMA = "KantongPlan"
TAGLINE = "Atur jatah, aman sampai tanggal tua"
# Link CSV Google Sheets hasil survei (None = pakai data contoh fiktif).
SUMBER_SURVEI = None
WARNA_PIE = ["#FF8FB8", "#FFB6D3", "#FF6FA5", "#F783AC", "#FFC2DA",
             "#E64980", "#FFA8CC", "#FCC2D7", "#D6336C", "#FFDEEB"]

st.set_page_config(page_title=NAMA, page_icon="🎀", layout="centered")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Quicksand:wght@400;600;700&display=swap');
html, body, [class*="css"] { font-family: 'Quicksand', sans-serif; }
.stApp { background: linear-gradient(180deg, #FFF0F6 0%, #FFE3EE 100%); }
.hero { background: linear-gradient(135deg, #FF8FB8, #FFB6D3); border-radius: 28px;
        padding: 22px 16px; text-align: center; color: white;
        box-shadow: 0 8px 20px rgba(255, 111, 165, 0.35); margin-bottom: 18px; }
.hero h1 { color: white; margin: 0; font-size: 2.1rem; }
.hero p { margin: 4px 0 0 0; font-size: 1.02rem; opacity: 0.95; }
h2, h3 { color: #D6336C !important; }
.stButton > button { background: #FF6FA5; color: white; border: none; border-radius: 999px;
        padding: 0.6rem 1.8rem; font-weight: 700; box-shadow: 0 4px 12px rgba(255, 111, 165, 0.4); }
.stButton > button:hover { background: #E64980; color: white; }
[data-testid="stMetric"] { background: white; border: 2px solid #FFC2DA; border-radius: 20px;
        padding: 12px 14px; box-shadow: 0 4px 10px rgba(255, 150, 190, 0.25); }
[data-testid="stExpander"] { background: white; border: 2px dashed #FFC2DA; border-radius: 18px; }
.saran { background: white; border-left: 6px solid #FF6FA5; border-radius: 14px;
         padding: 10px 14px; margin-bottom: 10px; color: #5A2A3C; }
.footer { text-align: center; color: #C2557F; font-size: 0.85rem; margin-top: 28px; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)
st.markdown(f'<div class="hero"><h1>🎀 {NAMA}</h1><p>{TAGLINE} 💖</p></div>', unsafe_allow_html=True)


@st.cache_data(ttl=3600)
def ambil_model():
    """Membaca survei dan melatih model prediksi harga. Hasil disimpan 1 jam."""
    return muat_model_harga(SUMBER_SURVEI)


def gambar_pie(alokasi, hasil, harga_ojol):
    """Membuat diagram donat pembagian uang bulanan (alokasi, dana darurat, jatah ojol, tabungan)."""
    potongan = {LABEL[k]: v for k, v in alokasi.items()}
    potongan["Dana darurat"] = hasil["anggaran"]["dana_darurat"]
    potongan["Jatah ojol"] = hasil["kuota"] * harga_ojol
    potongan["Tabungan/sisa"] = max(0, hasil["dana_tak_terpakai"])
    potongan = {k: v for k, v in potongan.items() if v > 0}
    fig, ax = plt.subplots(figsize=(5.5, 5.8))
    fig.patch.set_alpha(0)
    bagian, _, teks = ax.pie(
        list(potongan.values()), colors=WARNA_PIE[:len(potongan)], startangle=90, counterclock=False,
        autopct=lambda p: f"{p:.0f}%" if p >= 4 else "", pctdistance=0.78,
        wedgeprops=dict(width=0.45, edgecolor="white", linewidth=2))
    for t in teks:
        t.set_color("#5A2A3C")
        t.set_fontweight("bold")
    ax.legend(bagian, [f"{k} ({rupiah(v)})" for k, v in potongan.items()], loc="upper center",
              bbox_to_anchor=(0.5, 0.02), ncol=2, frameon=False, fontsize=9)
    return fig

# ===================== TAHAP 6: INPUT PENGGUNA =====================
st.subheader("💰 1. Uang bulananmu")
uang = st.number_input("Uang bulanan (Rp)", min_value=0, value=1_500_000, step=50_000)

with st.expander("⚙️ Pengaturan (opsional)"):
    persen_darurat = st.slider("Dana darurat (% dari uang bulanan)", 0, 30, 10, format="%d%%") / 100
    st.caption("Bawaannya 10%. Naikkan kalau kamu ingin lebih aman.")

st.subheader("🍙 2. Alokasi bulanan")
st.caption("Terisi otomatis dari proporsi umum. Ubah kalau tidak cocok dengan kondisimu.")
saran_awal = alokasi_otomatis(uang) if uang > 0 else {k: 0 for k in PROPORSI_DEFAULT}
alokasi = {}
for kunci in PROPORSI_DEFAULT:
    alokasi[kunci] = st.number_input(f"{LABEL[kunci]} (Rp)", min_value=0,
                                     value=int(saran_awal[kunci]), step=10_000)

if uang > 0:
    cek = periksa_alokasi(uang, alokasi, persen_darurat)
    if cek["melebihi_uang"]:
        st.error(f"⚠️ Total alokasi {rupiah(cek['total_alokasi'])} melebihi uang bulananmu "
                 f"{rupiah(uang)} (lebih {rupiah(cek['kelebihan'])}). Kurangi salah satu kategori ya.")
    elif cek["darurat_terganggu"]:
        st.warning(f"Alokasimu muat, tapi dana darurat {rupiah(cek['dana_darurat'])} jadi tidak "
                   "terpenuhi. Coba kurangi sedikit kategori lain.")
    else:
        st.success(f"Pas! Setelah alokasi dan dana darurat, masih ada {rupiah(cek['sisa_bebas'])} "
                   "untuk jatah ojol 💕")

st.subheader("🛵 3. Jarak dan ojol")
jarak = st.number_input("Jarak rumah/kos ke kampus (km)", min_value=0.1, value=5.0, step=0.5)
model_harga, ket_data = ambil_model()
harga_default = 10_000
if model_harga and model_harga["layak"]:
    harga_default = estimasi_harga
