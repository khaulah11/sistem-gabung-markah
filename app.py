import streamlit as st
import pandas as pd
import zipfile
import io
import os
import csv
from collections import defaultdict

st.set_page_config(page_title="Sistem Gabung Markah UPKK", page_icon="📊", layout="wide")

st.title("📊 Sistem Automatik Gabung Markah Subjek")
st.write("Muat naik fail `.zip` utama untuk menggabungkan markah subjek, menyemak ralat, serta memuat turun hasil mengikut **Daerah** atau **Kod Pusat**.")

TARGET_COLS = [
    'No. Rujukan Sistem', 'Nama Pelajar', 'No KP', 'Angka Giliran',
    'Jantina', 'Nama Kelas', 'AMALI SOLAT', 'CARA HIDUP ISLAM',
    'AL QURAN', 'AKIDAH', 'JAWI DAN KHAT', 'SIRAH', 'ADAB',
    'BAHASA ARAB', 'IBADAH'
]

SUBJ_COL_MAP = {
    'CSV ADAB': 'ADAB',
    'CSV AKIDAH': 'AKIDAH',
    'CSV ARAB': 'BAHASA ARAB',
    'CSV IBADAH': 'IBADAH',
    'CSV JAWI': 'JAWI DAN KHAT',
    'CSV SIRAH': 'SIRAH',
}

def baca_dan_semak_fail(filepath, raw_bytes, log_ralat):
    if filepath.lower().endswith('.csv'):
        try:
            text = raw_bytes.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw_bytes.decode('latin-1')
            log_ralat.append(f"⚠️ **Encoding luar biasa** (dibaca guna Latin-1): `{filepath}`")

        reader = list(csv.reader(io.StringIO(text)))
        if not reader:
            log_ralat.append(f"❌ **Fail kosong**: `{filepath}`")
            return pd.DataFrame(columns=TARGET_COLS)

        hdr = [c.strip() for c in reader[0]]

        if hdr[0] != 'No. Rujukan Sistem':
            log_ralat.append(f"🛠️ **Header kolum 1 dibetulkan** (asal: `{hdr[0]}`): `{filepath}`")
            hdr[0] = 'No. Rujukan Sistem'

        if len(hdr) == 15 and hdr[7] == '' and hdr[6] == 'AMALI SOLAT' and hdr[8] == 'AL QURAN':
            log_ralat.append(f"🛠️ **Tajuk 'CARA HIDUP ISLAM' dibetulkan**: `{filepath}`")
            hdr[7] = 'CARA HIDUP ISLAM'

        if '' in hdr:
            log_ralat.append(f"🛠️ **Lajur kosong berlebihan dibuang**: `{filepath}`")

        rows = []
        for idx_baris, r in enumerate(reader[1:], start=2):
            if not any(c.strip() for c in r):
                continue
            if len(r) != len(hdr):
                log_ralat.append(f"⚠️ **Bilangan lajur tidak sekata** pada baris {idx_baris}: `{filepath}`")
            rows.append((r + [''] * len(hdr))[:len(hdr)])

        df = pd.DataFrame(rows, columns=hdr)
        df = df.loc[:, df.columns != '']
    else:
        df = pd.read_excel(io.BytesIO(raw_bytes), dtype=str).fillna('')
        df.columns = [str(c).strip() for c in df.columns]
        log_ralat.append(f"ℹ️ **Fail Excel ditukar ke CSV**: `{filepath}`")

    for col in TARGET_COLS:
        if col not in df.columns:
            df[col] = ''

    df = df[TARGET_COLS].astype(str).apply(lambda s: s.str.strip())

    # Bersihkan sifar di depan No. Rujukan Sistem
    df['No. Rujukan Sistem'] = df['No. Rujukan Sistem'].apply(lambda x: x.lstrip('0') if x.isdigit() else x)

    # Pastikan semua No KP mempunyai tanda ' di hadapan supaya selamat dalam Excel
    df['No KP'] = df['No KP'].apply(
        lambda x: x if x.startswith("'") or x == '' else "'" + x
    )

    asal_len = len(df)
    df = df[(df['Angka Giliran'] != '') | (df['Nama Pelajar'] != '')].reset_index(drop=True)
    if len(df) < asal_len:
        log_ralat.append(f"🧹 **Baris kosong/sampah di hujung dibuang** ({asal_len - len(df)} baris): `{filepath}`")

    return df

uploaded_zip = st.file_uploader("Pilih fail ZIP utama (contoh: CSV 2 2026.zip)", type=["zip"])

if uploaded_zip is not None:
    if st.button("🚀 Mula Proses & Semak Ralat", type="primary"):
        log_ralat = []
        centers = defaultdict(dict)

        with zipfile.ZipFile(uploaded_zip, 'r') as z:
            for e in sorted(z.namelist()):
                if e.endswith('/') or '__MACOSX' in e:
                    continue
                parts = e.split('/')
                if len(parts) < 4:
                    continue
                subj, dist, fname = parts[-3], parts[-2], parts[-1]
                if subj not in SUBJ_COL_MAP:
                    continue

                if '_' in fname:
                    log_ralat.append(f"🛠️ **Nama fail dibersihkan** (`{fname}` -> `{fname.replace('_', '')}`)")

                base = os.path.splitext(fname)[0].replace('_', '').strip()
                nama_daerah_bersih = f"CSV.{dist.replace('CSV ', '', 1).replace('_', '-')}"
                centers[(nama_daerah_bersih, base)][subj] = baca_dan_semak_fail(e, z.read(e), log_ralat)

        merged_centers = {}
        for (nama_daerah, base), sdict in sorted(centers.items()):
            hilang = [s for s in SUBJ_COL_MAP if s not in sdict]
            if hilang:
                log_ralat.append(f"❗ **Subjek tidak lengkap** untuk `{nama_daerah} / {base}` — Tiada fail dalam: `{', '.join(hilang)}`")

            available = [s for s in SUBJ_COL_MAP if s in sdict]
            master = sdict[available[0]].copy()

            for s in available:
                df_s = sdict[s]
                col_subjek = SUBJ_COL_MAP[s]
                lookup_ag = dict(zip(df_s['Angka Giliran'], df_s[col_subjek]))

                beza_pelajar = set(master['Angka Giliran']) ^ set(df_s['Angka Giliran'])
                if beza_pelajar:
                    log_ralat.append(f"⚠️ **Senarai pelajar berbeza** dalam `{nama_daerah} / {base}` ({s}): `{beza_pelajar}`")

                master[col_subjek] = master.apply(
                    lambda r: lookup_ag.get(r['Angka Giliran'], r[col_subjek]) or r[col_subjek],
                    axis=1
                )

            merged_centers[(nama_daerah, base)] = master

        st.session_state['merged_centers'] = merged_centers
        st.session_state['log_ralat'] = log_ralat

if 'merged_centers' in st.session_state:
    merged_centers = st.session_state['merged_centers']
    log_ralat = st.session_state['log_ralat']
    semua_daerah = sorted(set(d for d, _ in merged_centers.keys()))

    st.divider()

    col1, col2, col3 = st.columns(3)
    col1.metric("Jumlah Daerah", len(semua_daerah))
    col2.metric("Jumlah Pusat Diproses", len(merged_centers))
    col3.metric("Catatan / Ralat Dikesan", len(log_ralat))

    with st.expander(f"📋 Lihat Laporan Semakan & Ralat ({len(log_ralat)} catatan)", expanded=False):
        if log_ralat:
            for item in log_ralat:
                st.markdown(item)
        else:
            st.success("Tiada sebarang ralat dikesan! Semua fail bersih.")

    st.subheader("🔍 Semak & Muat Turun Mengikut Daerah / Kod Pusat")

    c_pilih1, c_pilih2 = st.columns(2)
    with c_pilih1:
        daerah_pilihan = st.selectbox("1️⃣ Pilih Daerah:", semua_daerah)

    senarai_pusat = sorted([base for (d, base) in merged_centers.keys() if d == daerah_pilihan])
    with c_pilih2:
        pusat_pilihan = st.selectbox(f"2️⃣ Pilih Kod Pusat ({len(senarai_pusat)} pusat):", senarai_pusat)

    df_semak = merged_centers[(daerah_pilihan, pusat_pilihan)]

    st.markdown(f"**Pratonton Markah: `{daerah_pilihan} / {pusat_pilihan}.csv`** ({len(df_semak)} orang pelajar)")
    st.dataframe(df_semak, use_container_width=True, height=320)

    btn1, btn2, btn3 = st.columns(3)

    with btn1:
        csv_tunggal = df_semak.to_csv(index=False, lineterminator='\r\n').encode('utf-8-sig')
        st.download_button(
            label=f"📄 Muat Turun Pusat Ini ({pusat_pilihan}.csv)",
            data=csv_tunggal,
            file_name=f"{pusat_pilihan}.csv",
            mime="text/csv",
            use_container_width=True
        )

    with btn2:
        zip_daerah_buf = io.BytesIO()
        with zipfile.ZipFile(zip_daerah_buf, 'w', zipfile.ZIP_DEFLATED) as zd:
            for base in senarai_pusat:
                csv_b = merged_centers[(daerah_pilihan, base)].to_csv(index=False, lineterminator='\r\n').encode('utf-8-sig')
                zd.writestr(f"{daerah_pilihan}/{base}.csv", csv_b)

        st.download_button(
            label=f"📁 Muat Turun Daerah Ini ({daerah_pilihan}.zip)",
            data=zip_daerah_buf.getvalue(),
            file_name=f"{daerah_pilihan}.zip",
            mime="application/zip",
            use_container_width=True
        )

    with btn3:
        zip_semua_buf = io.BytesIO()
        with zipfile.ZipFile(zip_semua_buf, 'w', zipfile.ZIP_DEFLATED) as zall:
            for (d, base), df_m in sorted(merged_centers.items()):
                csv_b = df_m.to_csv(index=False, lineterminator='\r\n').encode('utf-8-sig')
                zall.writestr(f"{d}/{base}.csv", csv_b)

        st.download_button(
            label="📦 Muat Turun Semua Daerah (.ZIP)",
            data=zip_semua_buf.getvalue(),
            file_name="HASIL_GABUNG_SEMUA_DAERAH.zip",
            mime="application/zip",
            use_container_width=True
        )