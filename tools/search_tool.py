import xml.etree.ElementTree as ET
from typing import List, Dict
import requests
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def search_web(query: str, max_results: int = 6) -> List[Dict[str, str]]:
    """Mencari informasi terbaru di web menggunakan DuckDuckGo (gratis tanpa API key)."""
    results: List[Dict[str, str]] = []
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(query, region="id-id", safesearch="moderate", max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                })
    except Exception as e:
        results.append({"title": "Search Error", "url": "", "snippet": str(e)})
    return results


def search_news(query: str, max_results: int = 6) -> List[Dict[str, str]]:
    """Mencari berita terbaru di Indonesia menggunakan DuckDuckGo News."""
    results: List[Dict[str, str]] = []
    try:
        with DDGS() as ddgs:
            for r in ddgs.news(query, region="id-id", safesearch="moderate", max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "snippet": r.get("body", ""),
                    "date": r.get("date", ""),
                    "source": r.get("source", ""),
                })
    except Exception as e:
        results.append({"title": "News Error", "url": "", "snippet": str(e), "date": "", "source": ""})
    return results


def get_google_trends_id(limit: int = 12) -> List[Dict[str, str]]:
    """Mengambil daftar topik trending di Google Trends Indonesia via RSS (gratis)."""
    url = "https://trends.google.com/trending/rss?geo=ID"
    trends: List[Dict[str, str]] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        ns = {"ht": "https://trends.google.com/trending/rss"}
        for item in root.findall("./channel/item")[:limit]:
            title_el = item.find("title")
            traffic_el = item.find("ht:approx_traffic", ns)
            news_item = item.find("ht:news_item", ns)
            news_title = ""
            news_url = ""
            if news_item is not None:
                nt = news_item.find("ht:news_item_title", ns)
                nu = news_item.find("ht:news_item_url", ns)
                news_title = nt.text if nt is not None and nt.text else ""
                news_url = nu.text if nu is not None and nu.text else ""
            trends.append({
                "title": title_el.text if title_el is not None and title_el.text else "",
                "traffic": traffic_el.text if traffic_el is not None and traffic_el.text else "",
                "news_title": news_title,
                "url": news_url,
            })
    except Exception as e:
        trends.append({"title": f"Gagal mengambil Google Trends: {e}", "traffic": "", "news_title": "", "url": ""})
    return trends


def get_autocomplete_keywords(seed_keyword: str) -> List[str]:
    """Mengambil saran kata kunci populer dari Google/YouTube Suggest untuk riset SEO gratis."""
    suggestions: List[str] = []
    try:
        url = "https://suggestqueries.google.com/complete/search"
        params = {"client": "firefox", "hl": "id", "gl": "id", "q": seed_keyword}
        resp = requests.get(url, params=params, headers=HEADERS, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
            suggestions = [str(item) for item in data[1][:10]]
    except Exception:
        pass
    return suggestions


def fetch_page_summary(url: str, max_chars: int = 2000) -> str:
    """Mengambil ringkasan teks bersih dari halaman web untuk bahan riset."""
    if not url or not url.startswith("http"):
        return ""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        text = "\n".join([p for p in paragraphs if len(p) > 40])
        return text[:max_chars]
    except Exception:
        return ""
