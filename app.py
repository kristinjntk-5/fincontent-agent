import json
import os
from typing import Any, Dict, Optional

import streamlit as st
from dotenv import load_dotenv

from agents.content_agents import ContentOrchestrator
from tools.sheets_tool import ContentBankStorage


load_dotenv()

st.set_page_config(
    page_title="FinContent AI — Studio Konten Keuangan Pekerja",
    page_icon="💸",
    layout="wide",
)

BRAND_VOICE_PATH = "brand_voice.txt"


def load_brand_voice() -> str:
    if os.path.exists(BRAND_VOICE_PATH):
        with open(BRAND_VOICE_PATH, "r", encoding="utf-8") as f:
            return f.read()
    return "Ramah, suportif, santai tapi kredibel untuk pekerja Indonesia."


def save_brand_voice(text: str) -> None:
    with open(BRAND_VOICE_PATH, "w", encoding="utf-8") as f:
        f.write(text)


def get_secret_or_env(key: str, default: str = "") -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.getenv(key, default)


def get_service_account_from_secrets() -> Optional[Dict[str, Any]]:
    try:
        if "gcp_service_account" in st.secrets:
            return dict(st.secrets["gcp_service_account"])
    except Exception:
        pass
    return None


# --- SIDEBAR: KONFIGURASI ---
with st.sidebar:
    st.title("⚙️ Pengaturan")
    st.caption("100% Free-Tier Stack: Gemini + DuckDuckGo + Google Sheets")

    default_gemini_key = get_secret_or_env("GEMINI_API_KEY")
    gemini_api_key = st.text_input(
        "Gemini API Key (Gratis)",
        value=default_gemini_key,
        type="password",
        help="Dapatkan gratis di aistudio.google.com",
    )

    st.divider()
    st.subheader("📊 Koneksi Google Sheets")
    default_sheet_url = get_secret_or_env("GOOGLE_SHEET_URL")
    sheet_url = st.text_input(
        "Link / Nama Google Sheet",
        value=default_sheet_url,
        placeholder="https://docs.google.com/spreadsheets/d/...",
    )

    uploaded_sa = st.file_uploader(
        "Upload Service Account JSON",
        type=["json"],
        help="Opsional jika sudah diatur di Streamlit Secrets atau file lokal service_account.json",
    )

    sa_info = get_service_account_from_secrets()
    if uploaded_sa is not None:
        try:
            sa_info = json.load(uploaded_sa)
        except Exception as e:
            st.error(f"File JSON tidak valid: {e}")

    sa_path = get_secret_or_env("GOOGLE_SERVICE_ACCOUNT_JSON", "service_account.json")
    storage = ContentBankStorage(
        sheet_url=sheet_url,
        service_account_info=sa_info,
        service_account_path=sa_path,
    )

    if storage.mode == "google_sheets":
        st.success("✅ Terhubung ke Google Sheets")
    else:
        st.info("💾 Mode Lokal (CSV)\n\nSemua fitur tetap bisa dipakai. Hubungkan Google Sheets kapan saja di atas.")
        if storage.connection_error:
            st.warning(f"Detail koneksi Sheets: {storage.connection_error}")

    if gemini_api_key or sheet_url or sa_info:
        with st.expander("🔑 Simpan Permanen (Copy ke Secrets)"):
            st.caption("Klik ikon Copy di pojok kanan kotak, lalu paste ke **Streamlit Cloud → Settings → Secrets**.")
            toml_lines = []
            if gemini_api_key:
                toml_lines.append(f"GEMINI_API_KEY = {json.dumps(gemini_api_key)}")
            if sheet_url:
                toml_lines.append(f"GOOGLE_SHEET_URL = {json.dumps(sheet_url)}")
            if sa_info:
                toml_lines.append("")
                toml_lines.append("[gcp_service_account]")
                for k, v in sa_info.items():
                    toml_lines.append(f"{k} = {json.dumps(v)}")
            st.code("\n".join(toml_lines), language="toml")

    with st.expander("🤖 Model AI per Role"):
        st.markdown(
            "- **Trend Agent:** `gemini-3.5-flash-lite` *(cepat & kuota tinggi)*\n"
            "- **Research Agent:** `gemini-helium` *(rilis terbaru, cepat & akurat)*\n"
            "- **Scriptwriter Agent:** `gemini-helium` *(penerus Hydrogen, kreatif & hemat token)*\n"
            "- **Caption & SEO Agent:** `gemini-helium` *(copywriting natural)*\n"
            "- **QA / QC Agent:** `gemini-helium` *(cek kualitas & brand voice)*\n"
            "\n*Dilengkapi auto-fallback ke `gemini-4-hydrogen` / `gemini-3.8-flash` jika kuota penuh.*"
        )


# --- HEADER ---
st.title("💸 FinContent AI — Studio Konten Keuangan Pekerja")
st.markdown(
    "Multi-Agent AI untuk **Riset Tren**, **Script Video Pendek / Carousel**, **Caption**, dan **Social SEO** "
    "(Instagram & TikTok) yang tersinkron ke **Bank Konten**."
)

tab_trend, tab_create, tab_bank, tab_settings = st.tabs([
    "🔥 1. Radar Tren & Bank Ide",
    "🎬 2. Buat Konten (Multi-Agent)",
    "📊 3. Bank Konten",
    "⚙️ 4. Brand Voice & Panduan",
])


# --- TAB 1: RADAR TREN ---
with tab_trend:
    st.subheader("Temukan Topik Hangat untuk Pekerja Indonesia")
    st.caption(
        "Trend Agent akan memantau Google Trends Indonesia + berita terbaru, lalu menyaring topik "
        "yang relevan untuk edukasi keuangan pekerja dan menyimpannya ke Bank Konten (anti-duplikat)."
    )

    col1, col2 = st.columns([3, 1])
    with col1:
        focus_kw = st.text_input(
            "Fokus topik / kata kunci tambahan",
            value="gaji UMR cicilan dana darurat investasi pekerja",
        )
    with col2:
        idea_count = st.number_input("Jumlah ide", min_value=3, max_value=10, value=5)

    if st.button("🔍 Cari Tren & Update Bank Konten", type="primary"):
        if not gemini_api_key:
            st.error("Masukkan **Gemini API Key** terlebih dahulu di sidebar kiri.")
        else:
            with st.spinner("Trend Agent sedang memindai Google Trends & berita Indonesia..."):
                try:
                    orchestrator = ContentOrchestrator(api_key=gemini_api_key)
                    result = orchestrator.discover_and_save_trends(
                        storage=storage,
                        focus_keyword=focus_kw,
                        count=int(idea_count),
                    )
                    added = result["added"]
                    skipped = result["skipped"]

                    st.success(f"Selesai! **{len(added)} ide baru** ditambahkan ke Bank Konten.")
                    if skipped:
                        st.info(f"{len(skipped)} topik dilewati karena sudah ada di Bank Konten.")

                    for idx, item in enumerate(added, 1):
                        with st.expander(f"{idx}. {item.get('topik', '')} ({item.get('rekomendasi_format', '')})", expanded=True):
                            st.write(f"**Kategori:** {item.get('kategori', '')}")
                            st.write(f"**Platform:** {item.get('rekomendasi_platform', '')}")
                            st.write(f"**Alasan Tren:** {item.get('sumber_tren', '')}")
                except Exception as e:
                    st.error(f"Terjadi kesalahan: {e}")


# --- TAB 2: BUAT KONTEN ---
with tab_create:
    st.subheader("Produksi Konten End-to-End")
    df_bank = storage.load_all()

    source_mode = st.radio(
        "Sumber Topik",
        ["Pilih dari Bank Konten", "Tulis Topik Baru"],
        horizontal=True,
    )

    selected_row_id: Optional[str] = None
    default_platform = "Instagram"
    default_format = "Carousel Photo"
    topic_input = ""

    if source_mode == "Pilih dari Bank Konten":
        if df_bank.empty:
            st.warning("Bank Konten masih kosong. Gunakan Tab **Radar Tren** dulu atau pilih **Tulis Topik Baru**.")
        else:
            options = {
                f"[{row['status']}] {row['topik']} (ID: {row['id']})": row
                for _, row in df_bank.iloc[::-1].iterrows()
            }
            choice_label = st.selectbox("Pilih topik dari Bank Konten:", list(options.keys()))
            chosen_row = options[choice_label]
            selected_row_id = str(chosen_row["id"])
            topic_input = str(chosen_row["topik"])
            if "tiktok" in str(chosen_row.get("platform", "")).lower():
                default_platform = "Instagram & TikTok"
            if "video" in str(chosen_row.get("format", "")).lower():
                default_format = "Short Video (Reels / TikTok)"
    else:
        topic_input = st.text_input(
            "Topik Konten",
            placeholder="Contoh: Cara atur gaji Rp5 juta biar tetap bisa nabung dana darurat",
        )

    c1, c2 = st.columns(2)
    with c1:
        platform_options = ["Instagram", "TikTok", "Instagram & TikTok"]
        platform = st.selectbox(
            "Platform Target",
            platform_options,
            index=platform_options.index(default_platform) if default_platform in platform_options else 0,
        )
    with c2:
        format_options = ["Carousel Photo (Instagram)", "Short Video (Reels / TikTok)"]
        content_format = st.selectbox(
            "Format Konten",
            format_options,
            index=1 if "video" in default_format.lower() else 0,
        )

    custom_angle = st.text_input(
        "Angle / Catatan Tambahan (Opsional)",
        placeholder="Misal: Fokus untuk pekerja single gaji UMR Jakarta yang punya cicilan motor",
    )

    if st.button("🚀 Jalankan Multi-Agent (Riset → Script → Caption & SEO)", type="primary"):
        if not gemini_api_key:
            st.error("Masukkan **Gemini API Key** terlebih dahulu di sidebar kiri.")
        elif not topic_input.strip():
            st.error("Topik konten tidak boleh kosong.")
        else:
            status_box = st.status("Memulai tim AI Agent...", expanded=True)
            try:
                orchestrator = ContentOrchestrator(api_key=gemini_api_key)
                brand_voice = load_brand_voice()

                def update_ui(msg: str) -> None:
                    status_box.write(msg)

                output = orchestrator.run_production_pipeline(
                    topic=topic_input.strip(),
                    platform=platform,
                    content_format=content_format,
                    brand_voice=brand_voice,
                    storage=storage,
                    custom_angle=custom_angle.strip(),
                    existing_row_id=selected_row_id,
                    on_progress=update_ui,
                )
                status_box.update(label=f"✅ Konten selesai & disimpan ke Bank Konten (ID: {output['row_id']})", state="complete")
                st.session_state["last_output"] = output
            except Exception as e:
                status_box.update(label="❌ Terjadi kesalahan", state="error")
                st.error(f"Error: {e}")

    if "last_output" in st.session_state:
        out = st.session_state["last_output"]
        st.divider()
        st.subheader("📄 Hasil Produksi Konten")

        res_tab1, res_tab2, res_tab3, res_tab4 = st.tabs([
            "📜 Script Siap Pakai",
            "✍️ Caption & Social SEO",
            "🔎 Research Brief",
            "✅ QA / QC Review",
        ])

        with res_tab1:
            st.text_area("Script (siap copy)", value=out["formatted_script"], height=360)

        with res_tab2:
            seo = out["seo"]
            st.markdown("**Caption Utama:**")
            st.text_area("Caption Utama", value=seo.get("caption_utama", ""), height=200, label_visibility="collapsed")

            st.markdown("**Alternatif Caption Singkat:**")
            st.info(seo.get("caption_singkat", ""))

            col_k1, col_k2 = st.columns(2)
            with col_k1:
                st.markdown("**Primary & Secondary SEO Keywords:**")
                kws = [seo.get("primary_keyword", "")] + seo.get("secondary_keywords", [])
                st.code(", ".join([k for k in kws if k]))
            with col_k2:
                st.markdown("**Hashtags:**")
                st.code(" ".join(seo.get("hashtags", [])))

            if seo.get("alt_text"):
                st.markdown("**Alt-Text (SEO Instagram):**")
                st.write(seo["alt_text"])

        with res_tab3:
            st.text_area("Research Brief", value=out["formatted_research"], height=300)
            sources = out["research_brief"].get("sumber", [])
            if sources:
                st.markdown("**Sumber Referensi:**")
                for src in sources:
                    st.write(f"- {src}")

        with res_tab4:
            qa = out.get("qa", {})
            q_col1, q_col2 = st.columns(2)
            with q_col1:
                st.metric("Skor Kualitas Konten", f"{qa.get('skor_kualitas', '-')}/100")
            with q_col2:
                status_qa = qa.get("status_kelayakan", "-")
                if "siap" in str(status_qa).lower():
                    st.success(f"Status: **{status_qa}**")
                else:
                    st.warning(f"Status: **{status_qa}**")

            if qa.get("kelebihan"):
                st.markdown("**Kelebihan:**")
                for k in qa["kelebihan"]:
                    st.write(f"✅ {k}")

            if qa.get("catatan_revisi"):
                st.markdown("**Catatan Revisi:**")
                for c in qa["catatan_revisi"]:
                    st.write(f"⚠️ {c}")

            if qa.get("revisi_hook_alternatif"):
                st.markdown("**Alternatif Hook Lebih Tajam:**")
                st.info(qa["revisi_hook_alternatif"])


# --- TAB 3: BANK KONTEN ---
with tab_bank:
    st.subheader("📊 Bank Konten Anda")
    df_all = storage.load_all()

    if df_all.empty:
        st.info("Belum ada data di Bank Konten. Mulai dari Tab **Radar Tren** atau **Buat Konten**.")
    else:
        col_f1, col_f2 = st.columns([2, 1])
        with col_f1:
            status_filter = st.multiselect(
                "Filter Status",
                options=["Idea", "Draft", "Approved", "Published"],
                default=["Idea", "Draft", "Approved", "Published"],
            )
        with col_f2:
            csv_bytes = df_all.to_csv(index=False).encode("utf-8")
            st.download_button(
                "⬇️ Download CSV",
                data=csv_bytes,
                file_name="bank_konten_keuangan.csv",
                mime="text/csv",
            )

        filtered = df_all[df_all["status"].isin(status_filter)] if status_filter else df_all
        st.dataframe(
            filtered[["id", "tanggal", "topik", "kategori", "platform", "format", "status"]],
            use_container_width=True,
            hide_index=True,
        )

        st.divider()
        st.markdown("**Update Status Konten:**")
        u_col1, u_col2, u_col3 = st.columns([2, 1, 1])
        with u_col1:
            row_ids = df_all["id"].astype(str).tolist()
            target_id = st.selectbox("Pilih ID Konten", row_ids)
        with u_col2:
            new_status = st.selectbox("Status Baru", ["Idea", "Draft", "Approved", "Published"])
        with u_col3:
            st.write("")
            st.write("")
            if st.button("Simpan Status"):
                if storage.update_entry(target_id, {"status": new_status}):
                    st.success(f"Status ID {target_id} diubah menjadi {new_status}")
                    st.rerun()
                else:
                    st.error("Gagal memperbarui status.")


# --- TAB 4: BRAND VOICE & PANDUAN ---
with tab_settings:
    st.subheader("🎨 Brand Voice & Target Audiens")
    current_bv = load_brand_voice()
    edited_bv = st.text_area("Edit Brand Voice (otomatis diikuti oleh semua agent):", value=current_bv, height=260)
    if st.button("💾 Simpan Brand Voice"):
        save_brand_voice(edited_bv)
        st.success("Brand Voice berhasil disimpan!")

    st.divider()
    st.subheader("📖 Panduan Setup Gratis & Pakai di Device Lain")
    st.markdown("""
1. **Dapatkan Gemini API Key (Gratis, tanpa kartu kredit):**
   - Buka [Google AI Studio](https://aistudio.google.com/) → Login akun Google → Klik **Create API Key**.
2. **Hubungkan Google Sheets (Gratis):**
   - Buat Google Sheet baru di Google Drive Anda, lalu salin URL-nya.
   - Buka [Google Cloud Console](https://console.cloud.google.com/) → Buat Project baru → Aktifkan **Google Sheets API** dan **Google Drive API**.
   - Masuk ke **IAM & Admin → Service Accounts** → Buat Service Account → Buat Key tipe **JSON** (akan terunduh file `.json`).
   - Buka file `.json` tersebut, cari `client_email` (contoh: `bot@project.iam.gserviceaccount.com`), lalu **Share** Google Sheet Anda ke email tersebut sebagai **Editor**.
   - Upload file `.json` dan tempel URL Google Sheet di sidebar kiri!
3. **Agar Bisa Dibuka dari HP / Laptop Lain (Deploy Gratis):**
   - Upload folder proyek ini ke **GitHub** (jangan upload file `.env` atau `.json` rahasia!).
   - Buka [share.streamlit.io](https://share.streamlit.io/) → Login dengan GitHub → Klik **New app** → Pilih repo Anda (`app.py`).
   - Di menu **Settings → Secrets**, masukkan `GEMINI_API_KEY`, `GOOGLE_SHEET_URL`, dan isi `[gcp_service_account]`.
   - Selesai! Anda akan mendapatkan link website pribadi yang bisa dibuka dari HP maupun laptop mana saja.
""")
