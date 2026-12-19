"""Tests unitaires pour l'interface Web, WebSocket, SessionManager et Google Sheets."""

import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from medstream.api.main import _process_realtime_segment, app
from medstream.schemas.clinical import (
    Certainty,
    ClinicalEntity,
    ClinicalExtractionResponse,
    EntityType,
    NegationStatus,
)
from medstream.services.google_sheets import COLUMNS, GoogleSheetsService
from medstream.services.pipeline import ClinicalPipeline
from medstream.services.session_manager import SessionManager, SessionState
from medstream.services.transcription import TranscriptionService, make_threadsafe_emitter

client = TestClient(app)


def test_ui_routes_and_static_assets() -> None:
    """Vérifie que /ui, / (Accept text/html) et les fichiers statiques répondent HTTP 200."""
    resp_ui = client.get("/ui")
    assert resp_ui.status_code == 200
    assert "Start Recording" in resp_ui.text
    assert "/static/js/app.js" in resp_ui.text

    resp_html_home = client.get("/", headers={"Accept": "text/html,application/xhtml+xml"})
    assert resp_html_home.status_code == 200
    assert "MedStream" in resp_html_home.text

    resp_css = client.get("/static/css/styles.css")
    assert resp_css.status_code == 200
    assert "--foil-teal" in resp_css.text

    resp_audio = client.get("/static/js/audio_processor.js")
    assert resp_audio.status_code == 200
    assert "AudioStreamer" in resp_audio.text


def test_session_manager_lifecycle() -> None:
    """Vérifie la machine à états et l'incrémentation monotone des segments."""
    mgr = SessionManager()
    session = mgr.get_or_create_session("ws-client-1")
    assert session.state == SessionState.IDLE
    assert mgr.active_session_count() == 1

    seg1 = session.next_segment_id()
    seg2 = session.next_segment_id()
    assert seg1.endswith("-seg-1")
    assert seg2.endswith("-seg-2")

    assert session.can_transition_to(SessionState.CONNECTING) is True
    session.transition_to(SessionState.CONNECTING)
    session.transition_to(SessionState.RECORDING)
    assert session.state == SessionState.RECORDING

    fake_transcriber = MagicMock()
    session.transcriber = fake_transcriber
    new_sess = mgr.create_new_session("ws-client-1")
    assert new_sess.session_id != session.session_id
    assert new_sess.segment_counter == 0
    fake_transcriber.disconnect.assert_called_once()

    assert mgr.get_session("ws-client-1") is new_sess
    mgr.remove_session("ws-client-1")
    assert mgr.active_session_count() == 0


def test_google_sheets_format_and_idempotent_append() -> None:
    """Vérifie l'initialisation des en-têtes, le format 13 colonnes et l'idempotence."""
    mock_service = MagicMock()
    mock_values = mock_service.spreadsheets.return_value.values.return_value
    mock_values.get.return_value.execute.return_value = {"values": []}
    mock_values.append.return_value.execute.return_value = {
        "updates": {"updatedRows": 1, "updatedRange": "Transcriptions!A2:M2"}
    }

    sheets = GoogleSheetsService(
        spreadsheet_id="sheet-test-id",
        worksheet_name="Transcriptions",
        service=mock_service,
    )

    extraction = ClinicalExtractionResponse(
        session_id="sess-1",
        segment_id="sess-1-seg-1",
        source_text="Patient présente une otite aiguë.",
        entities=[
            ClinicalEntity(
                entity_type=EntityType.CONDITION,
                text="otite aiguë",
                negation_status=NegationStatus.AFFIRMED,
                certainty=Certainty.CONFIRMED,
                evidence_text="Patient présente une otite aiguë.",
            )
        ],
        summary="Otite aiguë confirmée.",
        phi_detected=False,
    )

    rec_id, row = sheets.format_row(extraction)
    assert rec_id
    assert len(row) == len(COLUMNS)
    assert row[1] == "sess-1"
    assert "otite" in row[5]

    assert sheets.save_record(extraction) is True
    mock_values.update.assert_called_once()

    second = sheets.append_analysis_record(extraction)
    assert second["status"] == "ALREADY_EXPORTED"


def test_google_sheets_service_account_json_and_missing_file() -> None:
    """Vérifie le chargement via JSON env var et le rejet si fichier absent."""
    sheets_missing = GoogleSheetsService(
        credentials_path="nonexistent_sa.json",
        service_account_json="",
        spreadsheet_id="sheet-123",
    )
    with pytest.raises(FileNotFoundError):
        _ = sheets_missing.service

    fake_json = json.dumps({"type": "service_account", "project_id": "demo"})
    sheets_env = GoogleSheetsService(
        service_account_json=fake_json,
        spreadsheet_id="sheet-123",
    )
    with (
        patch("medstream.services.google_sheets.service_account.Credentials") as mock_creds,
        patch("medstream.services.google_sheets.build", return_value=MagicMock()),
    ):
        svc = sheets_env.service
        assert svc is not None
        mock_creds.from_service_account_info.assert_called_once()


def test_transcription_service_missing_api_key_emits_error() -> None:
    """Vérifie qu'une clé AssemblyAI manquante émet CONFIG_ERROR proprement."""
    emitted: list[tuple[str, dict]] = []
    svc = TranscriptionService(emit_callback=lambda ev, data: emitted.append((ev, data)))
    mgr = SessionManager()
    session = mgr.get_or_create_session("ws-missing-key")

    with patch("medstream.services.transcription.get_settings") as mock_settings:
        mock_settings.return_value.assemblyai_api_key = ""
        ok = svc.start_session(session)

    assert ok is False
    assert emitted and emitted[0][0] == "application_error"
    assert emitted[0][1]["code"] == "CONFIG_ERROR"


def test_transcription_service_streaming_lifecycle_with_mock() -> None:
    """Vérifie Begin, Turn partiel/final, stream_audio, Error, Termination et stop_session."""
    emitted: list[tuple[str, dict]] = []
    final_segments: list[tuple[str, str]] = []
    handlers: dict = {}

    class FakeTranscriber:
        def __init__(self, options=None, api_key=None) -> None:
            self.streamed_chunks: list[bytes] = []
            self.disconnected = False

        def on(self, event_key, fn) -> None:
            handlers[event_key] = fn

        def connect(self, params) -> None:
            return None

        def stream(self, chunk: bytes) -> None:
            self.streamed_chunks.append(chunk)

        def disconnect(self) -> None:
            self.disconnected = True

    svc = TranscriptionService(
        emit_callback=lambda ev, data: emitted.append((ev, data)),
        on_final_segment=lambda _sess, seg_id, txt: final_segments.append((seg_id, txt)),
    )
    mgr = SessionManager()
    session = mgr.get_or_create_session("ws-live")

    with (
        patch("medstream.services.transcription.get_settings") as mock_settings,
        patch("medstream.services.transcription.RealTimeTranscriber", FakeTranscriber),
    ):
        mock_settings.return_value.assemblyai_api_key = "test-key"
        mock_settings.return_value.assemblyai_sample_rate = 16000
        mock_settings.return_value.assemblyai_speech_model = "universal-3-6-pro"
        started = svc.start_session(session)

    assert started is True
    assert session.transcriber is not None

    from assemblyai.streaming.v3 import RealTimeEvents

    handlers[RealTimeEvents.Begin](session.transcriber, SimpleNamespace(id="aai-1"))
    assert session.state == SessionState.RECORDING

    svc.stream_audio(session, b"\x00\x01" * 16)
    assert session.total_audio_bytes == 32

    handlers[RealTimeEvents.Turn](
        session.transcriber,
        SimpleNamespace(transcript="Patient presente", end_of_turn=False),
    )
    handlers[RealTimeEvents.Turn](
        session.transcriber,
        SimpleNamespace(transcript="Patient presente fievre.", end_of_turn=True),
    )
    assert len(final_segments) == 1
    assert final_segments[0][1] == "Patient presente fievre."

    svc.stop_session(session)
    assert session.state == SessionState.STOPPED

    handlers[RealTimeEvents.Error](session.transcriber, RuntimeError("boom"))
    handlers[RealTimeEvents.Termination](
        session.transcriber,
        SimpleNamespace(audio_duration_seconds=3.5),
    )
    event_names = [ev for ev, _ in emitted]
    assert "transcription_started" in event_names
    assert "partial_transcript" in event_names
    assert "final_transcript" in event_names
    assert "transcription_stopped" in event_names
    assert "application_error" in event_names


def test_make_threadsafe_emitter_schedules_send() -> None:
    """Vérifie que make_threadsafe_emitter programme bien websocket.send_json sur la boucle."""
    sent: list[dict] = []

    async def _run() -> None:
        class FakeWS:
            async def send_json(self, msg: dict) -> None:
                sent.append(msg)

        loop = asyncio.get_running_loop()
        emitter = make_threadsafe_emitter(FakeWS(), loop)
        emitter("ping", {"ok": True})
        await asyncio.sleep(0.05)

    asyncio.run(_run())
    assert sent == [{"event": "ping", "data": {"ok": True}}]


def test_realtime_segment_pipeline_emits_triage_and_export() -> None:
    """Vérifie le chaînage analyse + triage MLflow + export Google Sheets en temps réel."""
    emitted: list[tuple[str, dict]] = []
    mgr = SessionManager()
    session = mgr.get_or_create_session("ws-pipe")
    seg_id = session.next_segment_id()

    mock_pipeline = MagicMock(spec=ClinicalPipeline)
    mock_pipeline.extractor = MagicMock()
    mock_pipeline.process_segment.return_value = ClinicalExtractionResponse(
        session_id=session.session_id,
        segment_id=seg_id,
        source_text="Douleur thoracique aiguë.",
        entities=[],
        summary="Douleur thoracique signalée.",
        phi_detected=False,
    )

    mock_sheets = MagicMock(spec=GoogleSheetsService)
    mock_sheets.append_analysis_record.return_value = {
        "record_id": "rec-123",
        "segment_id": seg_id,
        "status": "SUCCESS",
    }

    mock_model = MagicMock()
    mock_model.predict.return_value = [2]
    mock_model.predict_proba.return_value = [[0.05, 0.10, 0.85]]

    with patch(
        "medstream.api.main.load_triage_model",
        return_value=(mock_model, "mock://champion"),
    ):
        _process_realtime_segment(
            session=session,
            segment_id=seg_id,
            text="Douleur thoracique aiguë.",
            emit=lambda ev, data: emitted.append((ev, data)),
            pipeline=mock_pipeline,
            sheets_service=mock_sheets,
        )
        time.sleep(0.15)

    events = dict(emitted)
    assert "analysis_started" in events
    assert "analysis_completed" in events
    assert events["analysis_completed"]["triage"]["triage_label"] == "URGENT"
    assert "export_status" in events
    assert events["export_status"]["status"] == "SUCCESS"


def test_websocket_connection_and_new_session() -> None:
    """Vérifie le handshake WebSocket /ws/transcription, binaire audio et commandes JSON."""
    with client.websocket_connect("/ws/transcription") as ws:
        conn_msg = ws.receive_json()
        assert conn_msg["event"] == "connection_status"
        first_sid = conn_msg["data"]["session_id"]

        ws.send_bytes(b"\x00\x00" * 10)
        ws.send_text("not-json")

        ws.send_text(json.dumps({"event": "new_session", "data": {}}))
        new_msg = ws.receive_json()
        assert new_msg["event"] == "session_created"
        assert new_msg["data"]["session_id"] != first_sid

        ws.send_text(json.dumps({"event": "retry_export", "data": {"segment_id": "unknown"}}))
        err_msg = ws.receive_json()
        assert err_msg["event"] == "application_error"
        assert err_msg["data"]["code"] == "EXTRACTION_NOT_FOUND"
