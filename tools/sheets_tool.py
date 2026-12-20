import os
import json
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any

import pandas as pd
import gspread
from google.oauth2.service_account import Credentials


COLUMNS = [
    "id",
    "tanggal",
    "topik",
    "kategori",
    "sumber_tren",
    "platform",
    "format",
    "status",
    "research_brief",
    "script",
    "caption",
    "seo_keywords",
    "hashtags",
]

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


class ContentBankStorage:
    """Mengelola Bank Konten di Google Sheets dengan fallback CSV lokal jika belum terhubung."""

    def __init__(
        self,
        sheet_url: Optional[str] = None,
        service_account_info: Optional[Dict[str, Any]] = None,
        service_account_path: Optional[str] = None,
        local_csv_path: str = "data/local_bank_konten.csv",
    ):
        self.sheet_url = (sheet_url or "").strip()
        self.local_csv_path = local_csv_path
        self.worksheet = None
        self.mode = "local"
        self.connection_error: Optional[str] = None

        if self.sheet_url and (service_account_info or (service_account_path and os.path.exists(service_account_path))):
            try:
                if service_account_info:
                    creds = Credentials.from_service_account_info(service_account_info, scopes=SCOPES)
                else:
                    creds = Credentials.from_service_account_file(service_account_path, scopes=SCOPES)

                client = gspread.authorize(creds)
                if self.sheet_url.startswith("http"):
                    spreadsheet = client.open_by_url(self.sheet_url)
                else:
                    spreadsheet = client.open(self.sheet_url)

                self.worksheet = spreadsheet.sheet1
                self._ensure_sheet_headers()
                self.mode = "google_sheets"
            except Exception as e:
                self.connection_error = str(e)
                self.mode = "local"

        if self.mode == "local":
            self._ensure_local_csv()

    def _ensure_local_csv(self) -> None:
        os.makedirs(os.path.dirname(self.local_csv_path), exist_ok=True)
        if not os.path.exists(self.local_csv_path):
            df = pd.DataFrame(columns=COLUMNS)
            df.to_csv(self.local_csv_path, index=False)

    def _ensure_sheet_headers(self) -> None:
        if self.worksheet is None:
            return
        existing = self.worksheet.row_values(1)
        if not existing:
            self.worksheet.append_row(COLUMNS, value_input_option="USER_ENTERED")

    def load_all(self) -> pd.DataFrame:
        if self.mode == "google_sheets" and self.worksheet is not None:
            records = self.worksheet.get_all_records()
            if not records:
                return pd.DataFrame(columns=COLUMNS)
            df = pd.DataFrame(records)
            for col in COLUMNS:
                if col not in df.columns:
                    df[col] = ""
            return df[COLUMNS]

        self._ensure_local_csv()
        df = pd.read_csv(self.local_csv_path, dtype=str).fillna("")
        for col in COLUMNS:
            if col not in df.columns:
                df[col] = ""
        return df[COLUMNS]

    def topic_exists(self, topic_text: str) -> bool:
        df = self.load_all()
        if df.empty:
            return False
        target = topic_text.strip().lower()
        existing_topics = df["topik"].astype(str).str.strip().str.lower().tolist()
        for existing in existing_topics:
            if target == existing or (len(target) > 15 and target in existing) or (len(existing) > 15 and existing in target):
                return True
        return False

    def add_entry(self, entry: Dict[str, Any]) -> str:
        row_id = entry.get("id") or str(uuid.uuid4())[:8]
        row_data = {
            "id": row_id,
            "tanggal": entry.get("tanggal") or datetime.now().strftime("%Y-%m-%d %H:%M"),
            "topik": str(entry.get("topik", "")),
            "kategori": str(entry.get("kategori", "Edukasi Keuangan")),
            "sumber_tren": str(entry.get("sumber_tren", "Manual / Riset")),
            "platform": str(entry.get("platform", "Instagram")),
            "format": str(entry.get("format", "")),
            "status": str(entry.get("status", "Idea")),
            "research_brief": str(entry.get("research_brief", "")),
            "script": str(entry.get("script", "")),
            "caption": str(entry.get("caption", "")),
            "seo_keywords": str(entry.get("seo_keywords", "")),
            "hashtags": str(entry.get("hashtags", "")),
        }

        if self.mode == "google_sheets" and self.worksheet is not None:
            values = [row_data[col] for col in COLUMNS]
            self.worksheet.append_row(values, value_input_option="USER_ENTERED")
        else:
            df = self.load_all()
            new_df = pd.DataFrame([row_data])
            df = pd.concat([df, new_df], ignore_index=True)
            df.to_csv(self.local_csv_path, index=False)

        return row_id

    def update_entry(self, row_id: str, updates: Dict[str, Any]) -> bool:
        if self.mode == "google_sheets" and self.worksheet is not None:
            cell = self.worksheet.find(row_id, in_column=1)
            if cell is None:
                return False
            row_idx = cell.row
            for key, val in updates.items():
                if key in COLUMNS:
                    col_idx = COLUMNS.index(key) + 1
                    self.worksheet.update_cell(row_idx, col_idx, str(val))
            return True

        df = self.load_all()
        mask = df["id"].astype(str) == str(row_id)
        if not mask.any():
            return False
        for key, val in updates.items():
            if key in COLUMNS:
                df.loc[mask, key] = str(val)
        df.to_csv(self.local_csv_path, index=False)
        return True
