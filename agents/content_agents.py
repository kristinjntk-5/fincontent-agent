import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional

from google import genai
from google.genai import types

from tools.search_tool import (
    fetch_page_summary,
    get_autocomplete_keywords,
    get_google_trends_id,
    search_news,
    search_web,
)
from tools.sheets_tool import ContentBankStorage


ROLE_MODELS = {
    "trend": ["gemini-3.5-flash-lite", "gemini-helium", "gemini-3.8-flash"],
    "research": ["gemini-helium", "gemini-3.8-flash", "gemini-4-hydrogen"],
    "scriptwriter": ["gemini-helium", "gemini-4-hydrogen", "gemini-3.8-flash"],
    "seo": ["gemini-helium", "gemini-4-hydrogen", "gemini-3.8-flash"],
    "qa": ["gemini-helium", "gemini-3.8-flash", "gemini-4-hydrogen"],
    "design": ["gemini-helium", "gemini-3.8-flash", "gemini-4-hydrogen"],
}


def _parse_json_response(text: str) -> Dict[str, Any]:
    """Ekstrak JSON dari respons LLM secara aman."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return {"raw_text": text}


class BaseAgent:
    role_key: str = "research"

    def __init__(self, api_key: str, model: Optional[str] = None):
        self.client = genai.Client(api_key=api_key)
        default_list = ROLE_MODELS.get(self.role_key, ["gemini-helium", "gemini-3.8-flash"])
        self.model_candidates = [model] + [m for m in default_list if m != model] if model else default_list
        self.active_model = self.model_candidates[0]

    def _generate_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        last_error: Optional[Exception] = None
        for candidate in self.model_candidates:
            try:
                config_kwargs: Dict[str, Any] = {
                    "system_instruction": system_prompt,
                    "response_mime_type": "application/json",
                    "temperature": 0.7,
                }
                if candidate == "gemini-helium":
                    config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")

                response = self.client.models.generate_content(
                    model=candidate,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                self.active_model = candidate
                return _parse_json_response(response.text or "{}")
            except Exception as e:
                last_error = e
                continue
        raise RuntimeError(f"Semua kandidat model gagal untuk role {self.role_key}: {last_error}")


class TrendAgent(BaseAgent):
    """Agent 1: Memantau tren Indonesia & mengusulkan ide konten edukasi keuangan pekerja."""
    role_key = "trend"

    SYSTEM_PROMPT = """Kamu adalah Trend Strategist khusus konten media sosial (Instagram & TikTok)
di niche Edukasi Keuangan Pribadi untuk Pekerja Indonesia.
Tugasmu adalah menganalisis berita ekonomi terbaru, tren Google Indonesia, dan topik yang sedang ramai dibahas pekerja,
lalu mengubahnya menjadi ide konten yang relevan, praktis, dan berpotensi viral/high-save.
Selalu balas dalam format JSON valid."""

    def find_trending_ideas(self, focus_keyword: str = "keuangan pekerja gaji", count: int = 5) -> List[Dict[str, str]]:
        with ThreadPoolExecutor(max_workers=3) as executor:
            f_trends = executor.submit(get_google_trends_id, 10)
            f_news = executor.submit(search_news, f"{focus_keyword} Indonesia terbaru", 6)
            f_web = executor.submit(search_web, f"isu keuangan pekerja karyawan indonesia viral {focus_keyword}", 5)
            google_trends = f_trends.result()
            news_items = f_news.result()
            web_items = f_web.result()

        context = {
            "google_trends_indonesia": google_trends,
            "berita_terkini": news_items,
            "diskusi_web": web_items,
        }

        user_prompt = f"""Berdasarkan data tren dan berita terkini di bawah ini, buatkan {count} ide konten edukasi keuangan
yang paling relevan untuk pekerja Indonesia di Instagram (dan bisa diadaptasi ke TikTok).
Fokus tambahan dari user: "{focus_keyword}"

Data Tren:
{json.dumps(context, ensure_ascii=False, indent=2)}

Balas dengan JSON berstruktur:
{{
  "ideas": [
    {{
      "topik": "Judul ide konten yang spesifik dan menarik",
      "kategori": "Pilih satu: Gaji & Budgeting | Dana Darurat | Utang & Paylater | Investasi Pemula | Pajak & BPJS | Karier & Penghasilan",
      "sumber_tren": "Alasan singkat kenapa topik ini relevan/ramai sekarang",
      "rekomendasi_platform": "Instagram | TikTok | Instagram & TikTok",
      "rekomendasi_format": "Short Video | Carousel Photo"
    }}
  ]
}}"""

        data = self._generate_json(self.SYSTEM_PROMPT, user_prompt)
        ideas = data.get("ideas", [])
        return ideas if isinstance(ideas, list) else []


class ResearchAgent(BaseAgent):
    """Agent 2: Melakukan riset informasi mendalam & validasi konteks Indonesia."""
    role_key = "research"

    SYSTEM_PROMPT = """Kamu adalah Financial Content Researcher untuk audiens pekerja Indonesia.
Tugasmu mengumpulkan fakta, regulasi/aturan lokal (jika ada seperti BPJS, PPh 21, UMR, OJK),
pain point pekerja, serta contoh simulasi angka realistis (misal gaji Rp4–8 juta/bulan).
Jangan mengarang angka statistik palsu; gunakan hanya fakta dari hasil pencarian atau simulasi logis yang jelas dilabeli simulasi.
Selalu balas dalam format JSON valid."""

    def research_topic(self, topic: str, custom_angle: str = "") -> Dict[str, Any]:
        with ThreadPoolExecutor(max_workers=2) as executor:
            f_web = executor.submit(search_web, f"{topic} Indonesia pekerja", 5)
            f_news = executor.submit(search_news, topic, 4)
            web_results = f_web.result()
            news_results = f_news.result()

        urls = [item.get("url", "") for item in web_results[:2] if item.get("url")]
        page_snippets = []
        if urls:
            with ThreadPoolExecutor(max_workers=2) as executor:
                summaries = list(executor.map(lambda u: fetch_page_summary(u, max_chars=1500), urls))
            for url, summary in zip(urls, summaries):
                if summary:
                    page_snippets.append({"url": url, "content": summary})

        research_context = {
            "web_results": web_results,
            "news_results": news_results,
            "article_excerpts": page_snippets,
        }

        user_prompt = f"""Lakukan riset mendalam untuk topik konten: "{topic}"
Angle khusus (jika ada): "{custom_angle}"

Hasil Pencarian:
{json.dumps(research_context, ensure_ascii=False, indent=2)}

Balas dengan JSON berstruktur:
{{
  "ringkasan_fakta": ["poin fakta 1", "poin fakta 2", "poin fakta 3"],
  "pain_point_pekerja": "Masalah nyata yang dirasakan pekerja terkait topik ini",
  "angle_konten": "Sudut pandang unik agar konten tidak klise",
  "contoh_simulasi": "Contoh hitungan/kasus realistis dengan gaji pekerja Indonesia (jika relevan)",
  "sumber": ["url1", "url2"]
}}"""

        return self._generate_json(self.SYSTEM_PROMPT, user_prompt)


class ScriptwriterAgent(BaseAgent):
    """Agent 3: Menulis script Short Video (Reels/TikTok) atau Carousel Photo (IG)."""
    role_key = "scriptwriter"

    SYSTEM_PROMPT = """Kamu adalah Senior Social Media Scriptwriter spesialis edukasi keuangan pekerja Indonesia.
Kamu ahli membuat konten Instagram (Reels & Carousel) dan TikTok yang punya hook kuat dalam 3 detik pertama,
bahasa santai namun kredibel, mudah dipahami orang awam, dan mendorong interaksi (save, share, comment).
Selalu ikuti Brand Voice yang diberikan. Balas dalam format JSON valid."""

    def write_script(
        self,
        topic: str,
        research_brief: Dict[str, Any],
        platform: str,
        content_format: str,
        brand_voice: str,
    ) -> Dict[str, Any]:
        is_video = "video" in content_format.lower() or "reels" in content_format.lower()

        if is_video:
            format_instruction = """Format: SHORT VIDEO (Reels / TikTok, durasi 30-55 detik).
Struktur JSON output:
{
  "format": "Short Video",
  "estimasi_durasi": "45 detik",
  "hook_3_detik": "Kalimat pembuka yang bikin orang berhenti scroll",
  "scenes": [
    {
      "bagian": "Hook / Masalah / Solusi / Simulasi / CTA",
      "durasi": "0-3 detik",
      "visual_broll": "Arahan visual atau ekspresi kamera",
      "teks_layar": "Teks singkat yang muncul di layar",
      "voiceover": "Naskah yang diucapkan"
    }
  ],
  "cta": "Ajakan komentar / save / follow"
}"""
        else:
            format_instruction = """Format: CAROUSEL PHOTO (Instagram 6-8 Slide).
Aturan penting Carousel: Slide 1 adalah headline hook maksimal 10 kata. Tiap slide isi maksimal 30-40 kata agar desain tidak penuh sesak.
Struktur JSON output:
{
  "format": "Carousel Photo",
  "jumlah_slide": 7,
  "slides": [
    {
      "slide_ke": 1,
      "peran": "Cover Hook",
      "headline": "Judul besar di slide",
      "isi_teks": "Sub-judul singkat",
      "catatan_desain": "Saran elemen visual / grafik / ikon"
    }
  ],
  "cta": "Ajakan save & share di slide terakhir"
}"""

        user_prompt = f"""Buatkan script konten berdasarkan data berikut:
Topik: {topic}
Platform Target: {platform}

Brand Voice:
{brand_voice}

Research Brief:
{json.dumps(research_brief, ensure_ascii=False, indent=2)}

{format_instruction}"""

        return self._generate_json(self.SYSTEM_PROMPT, user_prompt)


class CaptionSEOAgent(BaseAgent):
    """Agent 4: Menulis Caption & Optimasi Social SEO (Instagram & TikTok)."""
    role_key = "seo"

    SYSTEM_PROMPT = """Kamu adalah Social Media Copywriter & Social SEO Specialist untuk Instagram dan TikTok Indonesia.
Kamu paham cara kerja algoritma pencarian di Instagram & TikTok (penempatan kata kunci di awal caption,
alt-text untuk carousel, serta kombinasi hashtag yang relevan dan tidak spammy).
Selalu balas dalam format JSON valid."""

    def generate_caption_and_seo(
        self,
        topic: str,
        platform: str,
        content_format: str,
        script_data: Dict[str, Any],
        brand_voice: str,
    ) -> Dict[str, Any]:
        autocomplete = get_autocomplete_keywords(topic)
        extra_kw = get_autocomplete_keywords(f"cara {topic.split()[0] if topic else 'atur'} gaji")

        user_prompt = f"""Buatkan caption dan optimasi Social SEO untuk konten berikut:
Topik: {topic}
Platform: {platform}
Format: {content_format}

Brand Voice:
{brand_voice}

Ringkasan Script:
{json.dumps(script_data, ensure_ascii=False, indent=2)}

Data Riset Keyword Autocomplete (apa yang sering dicari orang Indonesia):
{json.dumps(autocomplete + extra_kw, ensure_ascii=False)}

Balas dengan JSON berstruktur:
{{
  "caption_utama": "Caption lengkap dengan hook baris pertama, isi nilai tambah, spasi rapi, dan CTA diskusi",
  "caption_singkat": "Alternatif caption pendek (2-3 kalimat) yang punchy",
  "primary_keyword": "1 kata kunci utama untuk SEO",
  "secondary_keywords": ["keyword 2", "keyword 3", "keyword 4"],
  "alt_text": "Deskripsi alt-text SEO jika format Carousel (atau deskripsi ringkas video)",
  "hashtags": ["#hashtag1", "#hashtag2", "#hashtag3", "#hashtag4", "#hashtag5"]
}}"""

        return self._generate_json(self.SYSTEM_PROMPT, user_prompt)


class QAAgent(BaseAgent):
    """Agent 5: Melakukan QA/QC kualitas naskah, kepatuhan brand voice, dan keamanan klaim keuangan."""
    role_key = "qa"

    SYSTEM_PROMPT = """Kamu adalah Quality Assurance & Brand Editor untuk konten edukasi keuangan pekerja Indonesia.
Tugasmu memeriksa hasil script dan caption sebelum tayang:
1. Kesesuaian dengan Brand Voice (ramah, suportif, realistis, tidak menggurui).
2. Kepatuhan & Keamanan Finansial (tidak ada janji cepat kaya, tidak ada ajakan beli saham/kripto tertentu).
3. Kekuatan Hook & Keterbacaan Format (video < 60 detik atau carousel ringkas tidak penuh teks).
4. Keselarasan antara Script, Caption, dan SEO Keywords.
Selalu balas dalam format JSON valid."""

    def review_content(
        self,
        topic: str,
        platform: str,
        content_format: str,
        brand_voice: str,
        script_data: Dict[str, Any],
        seo_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_prompt = f"""Lakukan QA/QC menyeluruh pada paket konten berikut:
Topik: {topic}
Platform: {platform}
Format: {content_format}

Brand Voice:
{brand_voice}

Script:
{json.dumps(script_data, ensure_ascii=False, indent=2)}

Caption & SEO:
{json.dumps(seo_data, ensure_ascii=False, indent=2)}

Balas dengan JSON berstruktur:
{{
  "skor_kualitas": 88,
  "status_kelayakan": "Siap Tayang | Perlu Revisi Ringan",
  "kelebihan": ["poin kelebihan 1", "poin kelebihan 2"],
  "catatan_revisi": ["catatan spesifik jika ada yang perlu diperbaiki, atau kosongkan jika sudah oke"],
  "revisi_hook_alternatif": "1 alternatif hook pembuka yang lebih tajam"
}}"""

        return self._generate_json(self.SYSTEM_PROMPT, user_prompt)


class CarouselDesignAgent(BaseAgent):
    """Agent 6: Menganalisis foto pengguna (Vision) untuk menentukan posisi tipografi Carousel terbaik."""
    role_key = "design"

    SYSTEM_PROMPT = """Kamu adalah Art Director untuk Carousel Instagram.
Tugasmu melihat foto yang di-upload pengguna dan menentukan di mana posisi teks paling aman (agar tidak menutupi wajah atau objek utama),
serta seberapa gelap lapisan scrim agar teks putih tetap kontras dan nyaman dibaca.
Selalu balas dalam format JSON valid."""

    def analyze_image_layout(self, pil_image: Any) -> Dict[str, Any]:
        prompt = """Analisis foto ini untuk dijadikan latar belakang slide Carousel Instagram (rasio 4:5).
Tentukan:
1. "position": Pilih satu area paling kosong/aman untuk teks: "top" | "center" | "bottom".
2. "scrim_darkness": Angka antara 0.55 sampai 0.88 (lebih tinggi jika foto terang/ramai, lebih rendah jika foto sudah gelap).
3. "reason": Alasan singkat dalam bahasa Indonesia.

Balas dalam format JSON:
{
  "position": "bottom",
  "scrim_darkness": 0.78,
  "reason": "..."
}"""
        for candidate in self.model_candidates:
            try:
                config_kwargs: Dict[str, Any] = {
                    "system_instruction": self.SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "temperature": 0.3,
                }
                if candidate == "gemini-helium":
                    config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")

                response = self.client.models.generate_content(
                    model=candidate,
                    contents=[prompt, pil_image],
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                self.active_model = candidate
                return _parse_json_response(response.text or "{}")
            except Exception:
                continue
        return {"position": "bottom", "scrim_darkness": 0.78, "reason": "Menggunakan layout default (bawah)."}

    def analyze_batch_layouts(self, pil_images: List[Any]) -> List[Dict[str, Any]]:
        """Menganalisis banyak foto sekaligus dalam 1 panggilan API dengan thumbnail ringan."""
        if not pil_images:
            return []

        thumbs = []
        for img in pil_images:
            thumb = img.convert("RGB").copy()
            thumb.thumbnail((384, 384))
            thumbs.append(thumb)

        prompt = f"""Analisis {len(thumbs)} foto ini secara berurutan (Foto 1 sampai Foto {len(thumbs)}) untuk slide Carousel Instagram (4:5).
Untuk SETIAP foto, tentukan:
- "position": area paling kosong/aman untuk teks ("top" | "center" | "bottom").
- "scrim_darkness": angka 0.55 sampai 0.88.
- "reason": alasan singkat bahasa Indonesia.

Balas JSON valid berstruktur:
{{
  "layouts": [
    {{"index": 1, "position": "top", "scrim_darkness": 0.72, "reason": "..."}}
  ]
}}"""
        contents: List[Any] = [prompt]
        for idx, t in enumerate(thumbs, 1):
            contents.append(f"Foto {idx}:")
            contents.append(t)

        for candidate in self.model_candidates:
            try:
                config_kwargs: Dict[str, Any] = {
                    "system_instruction": self.SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "temperature": 0.3,
                }
                if candidate == "gemini-helium":
                    config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")

                response = self.client.models.generate_content(
                    model=candidate,
                    contents=contents,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                self.active_model = candidate
                data = _parse_json_response(response.text or "{}")
                layouts = data.get("layouts", [])
                if isinstance(layouts, list) and len(layouts) >= len(thumbs):
                    return layouts[: len(thumbs)]
            except Exception:
                continue

        return [{"position": "top", "scrim_darkness": 0.72, "reason": "Layout default (atas)."} for _ in thumbs]


class ContentOrchestrator:
    """Mengorkestrasi kolaborasi antar-agent dan sinkronisasi ke Bank Konten."""

    def __init__(self, api_key: str, model: Optional[str] = None):
        self.trend_agent = TrendAgent(api_key=api_key, model=model)
        self.research_agent = ResearchAgent(api_key=api_key, model=model)
        self.script_agent = ScriptwriterAgent(api_key=api_key, model=model)
        self.seo_agent = CaptionSEOAgent(api_key=api_key, model=model)
        self.qa_agent = QAAgent(api_key=api_key, model=model)

    def discover_and_save_trends(
        self,
        storage: ContentBankStorage,
        focus_keyword: str = "keuangan pekerja gaji",
        count: int = 5,
    ) -> Dict[str, Any]:
        ideas = self.trend_agent.find_trending_ideas(focus_keyword=focus_keyword, count=count)
        added = []
        skipped = []

        for idea in ideas:
            topic = idea.get("topik", "").strip()
            if not topic:
                continue
            if storage.topic_exists(topic):
                skipped.append(topic)
                continue

            row_id = storage.add_entry({
                "topik": topic,
                "kategori": idea.get("kategori", "Edukasi Keuangan"),
                "sumber_tren": idea.get("sumber_tren", "Trend Agent"),
                "platform": idea.get("rekomendasi_platform", "Instagram"),
                "format": idea.get("rekomendasi_format", "Carousel Photo"),
                "status": "Idea",
            })
            idea["id"] = row_id
            added.append(idea)

        return {"added": added, "skipped": skipped, "total_found": len(ideas)}

    def run_production_pipeline(
        self,
        topic: str,
        platform: str,
        content_format: str,
        brand_voice: str,
        storage: ContentBankStorage,
        custom_angle: str = "",
        existing_row_id: Optional[str] = None,
        on_progress: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        if on_progress:
            on_progress("1/5 — Research Agent sedang mencari fakta & data terbaru...")
        research_brief = self.research_agent.research_topic(topic=topic, custom_angle=custom_angle)

        if on_progress:
            on_progress("2/5 — Scriptwriter Agent sedang menyusun naskah...")
        script_data = self.script_agent.write_script(
            topic=topic,
            research_brief=research_brief,
            platform=platform,
            content_format=content_format,
            brand_voice=brand_voice,
        )

        if on_progress:
            on_progress("3/5 — Caption & SEO Agent sedang meracik caption & kata kunci...")
        seo_data = self.seo_agent.generate_caption_and_seo(
            topic=topic,
            platform=platform,
            content_format=content_format,
            script_data=script_data,
            brand_voice=brand_voice,
        )

        if on_progress:
            on_progress("4/5 — QA/QC Agent sedang mengecek kualitas & brand voice...")
        qa_data = self.qa_agent.review_content(
            topic=topic,
            platform=platform,
            content_format=content_format,
            brand_voice=brand_voice,
            script_data=script_data,
            seo_data=seo_data,
        )

        if on_progress:
            on_progress("5/5 — Menyimpan hasil ke Bank Konten...")

        research_str = self._format_research_text(research_brief)
        script_str = self._format_script_text(script_data)
        caption_str = seo_data.get("caption_utama", "")
        kw_list = [seo_data.get("primary_keyword", "")] + seo_data.get("secondary_keywords", [])
        seo_kw_str = ", ".join([k for k in kw_list if k])
        hashtags_str = " ".join(seo_data.get("hashtags", []))

        payload = {
            "topik": topic,
            "platform": platform,
            "format": content_format,
            "status": "Draft",
            "research_brief": research_str,
            "script": script_str,
            "caption": caption_str,
            "seo_keywords": seo_kw_str,
            "hashtags": hashtags_str,
        }

        if existing_row_id:
            storage.update_entry(existing_row_id, payload)
            row_id = existing_row_id
        else:
            row_id = storage.add_entry(payload)

        return {
            "row_id": row_id,
            "research_brief": research_brief,
            "script": script_data,
            "seo": seo_data,
            "qa": qa_data,
            "formatted_research": research_str,
            "formatted_script": script_str,
        }

    @staticmethod
    def _format_research_text(research: Dict[str, Any]) -> str:
        lines = []
        facts = research.get("ringkasan_fakta", [])
        if facts:
            lines.append("FAKTA UTAMA:")
            for f in facts:
                lines.append(f"- {f}")
        if research.get("pain_point_pekerja"):
            lines.append(f"\nPAIN POINT PEKERJA:\n{research['pain_point_pekerja']}")
        if research.get("angle_konten"):
            lines.append(f"\nANGLE KONTEN:\n{research['angle_konten']}")
        if research.get("contoh_simulasi"):
            lines.append(f"\nSIMULASI:\n{research['contoh_simulasi']}")
        return "\n".join(lines) if lines else json.dumps(research, ensure_ascii=False, indent=2)

    @staticmethod
    def _format_script_text(script: Dict[str, Any]) -> str:
        lines = []
        if "scenes" in script:
            lines.append(f"HOOK (0-3 DETIK): {script.get('hook_3_detik', '')}\n")
            for idx, s in enumerate(script.get("scenes", []), 1):
                lines.append(
                    f"[Scene {idx} | {s.get('bagian', '')} | {s.get('durasi', '')}]\n"
                    f"Visual: {s.get('visual_broll', '')}\n"
                    f"Teks Layar: {s.get('teks_layar', '')}\n"
                    f"VO: {s.get('voiceover', '')}\n"
                )
            lines.append(f"CTA: {script.get('cta', '')}")
        elif "slides" in script:
            for s in script.get("slides", []):
                lines.append(
                    f"[Slide {s.get('slide_ke', '')} - {s.get('peran', '')}]\n"
                    f"Headline: {s.get('headline', '')}\n"
                    f"Isi: {s.get('isi_teks', '')}\n"
                    f"Desain: {s.get('catatan_desain', '')}\n"
                )
            lines.append(f"CTA: {script.get('cta', '')}")
        else:
            return json.dumps(script, ensure_ascii=False, indent=2)
        return "\n".join(lines)
