"""Perencana Anggaran dan Kuota Ojol Mahasiswa (versi Streamlit).

Jalankan: streamlit run app.py
"""
import pandas as pd
import streamlit as st


# ---------- Pengaturan (keputusan kelompok, jelaskan alasannya di laporan) ----------
HARGA_OJOL = 10_000          # Rp per sekali naik
DANA_DARURAT = 0.10          # 10% uang bulanan disisihkan
BATAS_AMAN = 0.20            # sisa >= 20% uang bulanan = "Aman"
MINGGU_PER_BULAN = 4
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]

# Skor prioritas tiap perjalanan
SKOR_PULANG_MALAM = 3
SKOR_PULANG_SORE = 1         # pulang yang tidak malam dianggap sore
SKOR_BERANGKAT_PAGI = 2      # berangkat sebelum 07.00
SKOR_PADAT = 2               # tambahan jika jadwal hari itu padat


def rupiah(x):
    """Format angka ke Rupiah, contoh 1500000 -> 'Rp 1.500.000'."""
    return "Rp " + f"{x:,.0f}".replace(",", ".")


def validasi_input(uang_bulanan, pengeluaran, hari_kuliah, hari_malam, hari_pagi, hari_padat):
    """Memeriksa input pengguna.

    Parameter:
        uang_bulanan (float): total uang bulanan (Rp).
        pengeluaran (dict): {nama: Rp}, contoh {"makan": 600000, "kos": 350000}.
        hari_kuliah, hari_malam, hari_pagi, hari_padat (list[str]): nama hari.
    Error: ValueError jika ada input yang tidak masuk akal.
    """
    if uang_bulanan is None or uang_bulanan <= 0:
        raise ValueError("Uang bulanan harus lebih dari 0.")
    for nama, nilai in pengeluaran.items():
        if nilai < 0:
            raise ValueError(f"Pengeluaran '{nama}' tidak boleh negatif.")
    if len(hari_kuliah) == 0:
        raise ValueError("Pilih minimal 1 hari kuliah.")
    for nama_daftar, daftar in [("pulang malam", hari_malam),
                                ("berangkat pagi", hari_pagi),
                                ("jadwal padat", hari_padat)]:
        for h in daftar:
            if h not in hari_kuliah:
                raise ValueError(f"Hari '{h}' ({nama_daftar}) tidak ada di daftar hari kuliah.")


def hitung_anggaran(uang_bulanan, pengeluaran):
    """Menghitung sisa uang dan dana yang boleh dipakai untuk ojol.

    Rumus:
        total_wajib = jumlah semua pengeluaran
        sisa        = uang_bulanan - total_wajib
        dana_darurat= 10% x uang_bulanan
        dana_ojol   = max(0, sisa - dana_darurat)
    Return: dict berisi total_wajib, sisa, dana_darurat, dana_ojol.
    """
    total_wajib = sum(pengeluaran.values())
    sisa = uang_bulanan - total_wajib
    dana_darurat = DANA_DARURAT * uang_bulanan
    dana_ojol = max(0.0, sisa - dana_darurat)
    return {"total_wajib": total_wajib, "sisa": sisa,
            "dana_darurat": dana_darurat, "dana_ojol": dana_ojol}


def buat_perjalanan(hari_kuliah, hari_malam, hari_pagi, hari_padat):
    """Membuat daftar perjalanan 1 minggu beserta skor prioritasnya.

    Return: list of dict {"hari", "arah", "skor", "urutan"}. 'urutan' dipakai untuk memecah skor yang sama.
    """
    daftar = []
    for i, h in enumerate(HARI):                 # loop menjaga urutan Senin..Sabtu
        if h not in hari_kuliah:
            continue
        tambahan_padat = SKOR_PADAT if h in hari_padat else 0
        skor_berangkat = (SKOR_BERANGKAT_PAGI if h in hari_pagi else 0) + tambahan_padat
        skor_pulang = (SKOR_PULANG_MALAM if h in hari_malam else SKOR_PULANG_SORE) + tambahan_padat
        daftar.append({"hari": h, "arah": "berangkat", "skor": skor_berangkat, "urutan": i * 2})
        daftar.append({"hari": h, "arah": "pulang", "skor": skor_pulang, "urutan": i * 2 + 1})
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


def hitung_kuota(dana_ojol, perjalanan_per_minggu):
    """Kuota naik ojol per bulan = dana_ojol // harga, dibatasi jumlah perjalanan sebulan."""
    kuota_dana = int(dana_ojol // HARGA_OJOL)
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


def buat_tips(status, kuota):
    """Memberi saran literasi finansial sesuai status dan kuota."""
    tips = []
    if status == "Defisit":
        tips.append("Pengeluaran wajib melebihi uang bulanan. Tinjau ulang biaya makan/lainnya atau cari tambahan pemasukan.")
    elif status == "Waspada":
        tips.append("Sisa uang tipis. Catat pengeluaran tiap minggu agar tidak kehabisan sebelum akhir bulan.")
    else:
        tips.append("Keuangan aman. Sisa dana yang tidak terpakai sebaiknya ditabung.")
    if kuota == 0:
        tips.append("Tidak ada dana untuk ojol. Pakai jalan kaki atau angkutan umum, dan cari teman untuk pulang bareng.")
    tips.append(f"Sisihkan dana darurat minimal {int(DANA_DARURAT * 100)}% dari uang bulanan.")
    return tips


def rencana_ojol(uang_bulanan, pengeluaran, hari_kuliah, hari_malam=(), hari_pagi=(), hari_padat=()):
    """Fungsi utama: dari input mahasiswa menjadi rekomendasi kuota dan jadwal ojol.

    Return: dict berisi anggaran, status, kuota, jadwal, sisa_dana, tips.
    Error: ValueError jika input tidak valid.
    """
    hari_kuliah, hari_malam = list(hari_kuliah), list(hari_malam)
    hari_pagi, hari_padat = list(hari_pagi), list(hari_padat)
    validasi_input(uang_bulanan, pengeluaran, hari_kuliah, hari_malam, hari_pagi, hari_padat)

    anggaran = hitung_anggaran(uang_bulanan, pengeluaran)
    perjalanan = urutkan_perjalanan(buat_perjalanan(hari_kuliah, hari_malam, hari_pagi, hari_padat))
    kuota = hitung_kuota(anggaran["dana_ojol"], len(perjalanan))
    jadwal = susun_jadwal(perjalanan, kuota)
    status = tentukan_status(uang_bulanan, anggaran["sisa"])
    return {"anggaran": anggaran, "status": status, "kuota": kuota, "jadwal": jadwal,
            "dana_tak_terpakai": anggaran["dana_ojol"] - kuota * HARGA_OJOL,
            "tips": buat_tips(status, kuota)}


# ===================== TAMPILAN WEB (STREAMLIT) =====================
st.set_page_config(page_title="Perencana Kuota Ojol Mahasiswa", page_icon="🛵")
st.title("Perencana Anggaran dan Kuota Ojol Mahasiswa")
st.write("Isi uang bulanan dan pengeluaranmu. Sistem menghitung berapa kali kamu boleh naik ojol "
         f"(sekitar {rupiah(HARGA_OJOL)} per naik) dan kapan sebaiknya.")

uang = st.number_input("Uang bulanan (Rp)", min_value=0, value=1_500_000, step=50_000)

st.subheader("Pengeluaran wajib per bulan")
makan = st.number_input("Makan (Rp)", min_value=0, value=600_000, step=10_000)
kos = st.number_input("Kos/tempat tinggal (Rp)", min_value=0, value=350_000, step=10_000)
kuliah = st.number_input("Kuliah/buku (Rp)", min_value=0, value=100_000, step=10_000)
lainnya = st.number_input("Lainnya (Rp)", min_value=0, value=100_000, step=10_000)

st.subheader("Jadwal kuliah")
hari_kuliah = st.multiselect("Hari kuliah", HARI, default=HARI[:5])
hari_malam = st.multiselect("Hari pulang malam", hari_kuliah)
hari_pagi = st.multiselect("Hari berangkat sebelum 07.00", hari_kuliah)
hari_padat = st.multiselect("Hari jadwal padat", hari_kuliah)

if st.button("Hitung rekomendasi"):
    pengeluaran = {"makan": makan, "kos": kos, "kuliah": kuliah, "lainnya": lainnya}
    try:
        hasil = rencana_ojol(uang, pengeluaran, hari_kuliah, hari_malam, hari_pagi, hari_padat)
    except ValueError as e:
        st.error(f"Input belum benar: {e}")
    else:
        a, j = hasil["anggaran"], hasil["jadwal"]
        st.metric("Kuota ojol per bulan", f"{hasil['kuota']} kali")
        st.write(f"Status keuangan: **{hasil['status']}**")
        kolom1, kolom2 = st.columns(2)
        kolom1.metric("Sisa uang", rupiah(a["sisa"]))
        kolom2.metric("Dana untuk ojol", rupiah(a["dana_ojol"]))

        st.subheader("Jadwal naik ojol tiap minggu")
        if j["jadwal_mingguan"]:
            st.markdown("\n".join(f"{i}. **{p['hari']}** - {p['arah']} (skor {p['skor']})"
                                  for i, p in enumerate(j["jadwal_mingguan"], 1)))
        else:
            st.write("Belum ada jadwal mingguan.")
        if j["ekstra"] and j["kandidat_ekstra"]:
            k = j["kandidat_ekstra"]
            st.write(f"Tambahan {j['ekstra']}x di bulan itu, misalnya {k['hari']} - {k['arah']}.")

        st.subheader("Pembagian uang bulanan")
        nama = list(pengeluaran) + ["dana darurat", "dana ojol"]
        nilai = list(pengeluaran.values()) + [a["dana_darurat"], a["dana_ojol"]]
        st.bar_chart(pd.DataFrame({"Rp": nilai}, index=nama))

        st.subheader("Saran")
        for t in hasil["tips"]:
            st.write("- " + t)
