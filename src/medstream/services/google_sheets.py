"""Service de persistance idempotente vers Google Sheets (Sheets API v4)."""

import json
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from medstream.core.config import get_settings
from medstream.core.interfaces import StorageProvider
from medstream.schemas.clinical import ClinicalExtractionResponse
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.google_sheets")

COLUMNS = [
    "record_id",
    "session_id",
    "segment_id",
    "created_at_utc",
    "transcript",
    "conditions_json",
    "anatomy_json",
    "medications_json",
    "tests_procedures_json",
    "phi_detected",
    "review_status",
    "processing_status",
    "schema_version",
]

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class GoogleSheetsService(StorageProvider):
    """Persiste de manière idempotente les transcriptions et entités extraites dans Google Sheets."""

    def __init__(
        self,
        credentials_path: str | None = None,
        service_account_json: str | None = None,
        spreadsheet_id: str | None = None,
        worksheet_name: str | None = None,
        service: Any | None = None,
    ) -> None:
        settings = get_settings()
        self.credentials_path = credentials_path or settings.google_application_credentials
        self.service_account_json = (
            service_account_json
            if service_account_json is not None
            else settings.google_service_account_json
        )
        self.spreadsheet_id = spreadsheet_id or settings.google_sheets_spreadsheet_id
        self.worksheet_name = worksheet_name or settings.google_sheets_worksheet_name

        self._service: Any | None = service
        self._lock = threading.Lock()
        self._headers_initialized = False
        self._exported_records: dict[str, str] = {}

    @property
    def service(self) -> Any:
        """Construit et met en cache le client Google Sheets v4 (fichier local ou JSON env)."""
        if self._service is None:
            if not self.spreadsheet_id:
                raise ValueError("GOOGLE_SHEETS_SPREADSHEET_ID n'est pas configuré.")

            if self.service_account_json and self.service_account_json.strip():
                info = json.loads(self.service_account_json)
                creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
            else:
                cred_file = Path(self.credentials_path)
                if not cred_file.is_file():
                    raise FileNotFoundError(
                        f"Fichier Service Account introuvable : {self.credentials_path}"
                    )
                creds = service_account.Credentials.from_service_account_file(
                    str(cred_file), scopes=SCOPES
                )

            self._service = build("sheets", "v4", credentials=creds, cache_discovery=False)
        return self._service

    def ensure_headers(self) -> None:
        """Vérifie ou initialise la ligne d'en-tête canonique à 13 colonnes."""
        if self._headers_initialized:
            return

        with self._lock:
            if self._headers_initialized:
                return

            try:
                range_check = f"{self.worksheet_name}!A1:M1"
                result = (
                    self.service.spreadsheets()
                    .values()
                    .get(spreadsheetId=self.spreadsheet_id, range=range_check)
                    .execute()
                )

                rows = result.get("values", [])
                if not rows or len(rows[0]) < len(COLUMNS):
                    logger.info(
                        "Initialisation des en-têtes Google Sheets (%d colonnes)",
                        len(COLUMNS),
                    )
                    (
                        self.service.spreadsheets()
                        .values()
                        .update(
                            spreadsheetId=self.spreadsheet_id,
                            range=range_check,
                            valueInputOption="USER_ENTERED",
                            body={"values": [COLUMNS]},
                        )
                        .execute()
                    )
                else:
                    existing = (
                        self.service.spreadsheets()
                        .values()
                        .get(
                            spreadsheetId=self.spreadsheet_id,
                            range=f"{self.worksheet_name}!A2:C",
                        )
                        .execute()
                        .get("values", [])
                    )
                    for row in existing:
                        if len(row) >= 3 and row[2]:
                            self._exported_records[row[2]] = row[0]

                self._headers_initialized = True
            except HttpError as err:
                logger.error("Échec d'initialisation des en-têtes Sheets : %s", err)
                raise

    def format_row(
        self,
        extraction: ClinicalExtractionResponse,
        record_id: str | None = None,
        processing_status: str = "SUCCESS",
    ) -> tuple[str, list[Any]]:
        """Formate une réponse clinique en tuple (record_id, ligne à 13 colonnes)."""
        rec_id = record_id or str(uuid.uuid4())
        created_at = datetime.now(UTC).isoformat()

        grouped: dict[str, list[dict[str, Any]]] = {
            "CONDITION": [],
            "ANATOMY": [],
            "MEDICATION": [],
            "TEST_PROCEDURE": [],
        }
        for entity in extraction.entities:
            etype = str(entity.entity_type.value)
            if etype in grouped:
                grouped[etype].append(entity.model_dump())

        review = (
            extraction.review_status.value
            if hasattr(extraction.review_status, "value")
            else str(extraction.review_status)
        )

        row = [
            rec_id,
            extraction.session_id,
            extraction.segment_id,
            created_at,
            extraction.source_text,
            json.dumps(grouped["CONDITION"], ensure_ascii=False) if grouped["CONDITION"] else "[]",
            json.dumps(grouped["ANATOMY"], ensure_ascii=False) if grouped["ANATOMY"] else "[]",
            (
                json.dumps(grouped["MEDICATION"], ensure_ascii=False)
                if grouped["MEDICATION"]
                else "[]"
            ),
            (
                json.dumps(grouped["TEST_PROCEDURE"], ensure_ascii=False)
                if grouped["TEST_PROCEDURE"]
                else "[]"
            ),
            str(extraction.phi_detected).upper(),
            review,
            processing_status,
            extraction.schema_version,
        ]
        return rec_id, row

    def append_analysis_record(
        self,
        extraction: ClinicalExtractionResponse,
        force_retry: bool = False,
    ) -> dict[str, Any]:
        """Ajoute un enregistrement clinique dans Google Sheets de façon idempotente."""
        segment_id = extraction.segment_id

        if not force_retry and segment_id in self._exported_records:
            return {
                "record_id": self._exported_records[segment_id],
                "segment_id": segment_id,
                "status": "ALREADY_EXPORTED",
            }

        self.ensure_headers()
        record_id, row = self.format_row(extraction)

        append_range = f"{self.worksheet_name}!A:M"
        response = (
            self.service.spreadsheets()
            .values()
            .append(
                spreadsheetId=self.spreadsheet_id,
                range=append_range,
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": [row]},
            )
            .execute()
        )

        updates = response.get("updates", {})
        updated_rows = updates.get("updatedRows", 0)
        if updated_rows <= 0:
            raise RuntimeError(f"Google Sheets API a confirmé 0 ligne ajoutée pour {segment_id}")

        with self._lock:
            self._exported_records[segment_id] = record_id

        logger.info("Enregistrement %s exporté vers Google Sheets", record_id)
        return {
            "record_id": record_id,
            "segment_id": segment_id,
            "status": "SUCCESS",
            "updated_range": updates.get("updatedRange"),
        }

    def save_record(self, record: ClinicalExtractionResponse) -> bool:
        """Implémentation de StorageProvider pour injection dans ClinicalPipeline."""
        res = self.append_analysis_record(record)
        return res.get("status") in {"SUCCESS", "ALREADY_EXPORTED"}
