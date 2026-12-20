# 💸 FinContent AI — Studio Konten Edukasi Keuangan Pekerja

Aplikasi web **Multi-Agent AI** berbasis **100% Free-Tier Tech Stack** untuk membantu membuat konten **Instagram (utama)** dan **TikTok** di niche **edukasi keuangan pekerja Indonesia**.

## Fitur Utama
1. **Radar Tren (`TrendAgent`)**: Memantau Google Trends Indonesia & berita terkini, menyaring ide relevan untuk pekerja, dan menyimpannya ke Bank Konten (dengan anti-duplikat).
2. **Riset Informasi (`ResearchAgent`)**: Mencari fakta, konteks lokal Indonesia, *pain point* pekerja, dan contoh simulasi angka realistis.
3. **Scriptwriter (`ScriptwriterAgent`)**: Membuat naskah **Carousel Photo (Instagram)** atau **Short Video (Reels / TikTok)** lengkap dengan Hook 3 detik, Visual/B-roll, Voiceover, dan CTA.
4. **Caption & Social SEO (`CaptionSEOAgent`)**: Meracik caption menarik, kata kunci SEO dari riset pencarian Indonesia, Alt-Text, dan 3–5 hashtag relevan.
5. **Bank Konten Terpusat**: Terhubung langsung ke **Google Sheets** (dengan mode cadangan CSV lokal agar langsung bisa dicoba tanpa setup).

---

## Cara Menjalankan di Laptop/PC

```bash
# 1. Masuk ke folder proyek
cd fincontent-agent

# 2. Buat & aktifkan virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install library
pip install -r requirements.txt

# 4. Jalankan web app
streamlit run app.py
```

---

## Cara Pakai di HP / Device Lain (Deploy Gratis)
1. Upload folder `fincontent-agent` ke **GitHub** (file `.gitignore` sudah otomatis melindungi `.env` dan `service_account.json`).
2. Buka [share.streamlit.io](https://share.streamlit.io/), login dengan GitHub, dan pilih `app.py`.
3. Isi **Secrets** di pengaturan Streamlit Cloud:
   ```toml
   GEMINI_API_KEY = "AIzaSy..."
   GOOGLE_SHEET_URL = "https://docs.google.com/spreadsheets/d/..."

   [gcp_service_account]
   type = "service_account"
   project_id = "..."
   private_key_id = "..."
   private_key = "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n"
   client_email = "...@....iam.gserviceaccount.com"
   client_id = "..."
   auth_uri = "https://accounts.google.com/o/oauth2/auth"
   token_uri = "https://oauth2.google.com/token"
   ```
4. Buka link aplikasi Streamlit Anda dari browser HP atau laptop mana saja!
