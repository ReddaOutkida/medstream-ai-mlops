"""Service de transcription vocale temps réel via AssemblyAI Streaming v3."""

import asyncio
import time
from collections.abc import Callable
from typing import Any

from assemblyai.streaming.v3 import (
    BeginEvent,
    RealTimeError,
    RealTimeEvents,
    RealTimeParameters,
    RealTimeTranscriber,
    RealTimeTranscriberOptions,
    TerminationEvent,
    TurnEvent,
)

from medstream.core.config import get_settings
from medstream.services.session_manager import SessionState, UserSession
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.transcription")

EmitCallback = Callable[[str, dict[str, Any]], None]
FinalSegmentCallback = Callable[[UserSession, str, str], None]


class TranscriptionService:
    """Gère le streaming audio PCM16 vers AssemblyAI et les événements WebSocket."""

    def __init__(
        self,
        emit_callback: EmitCallback,
        on_final_segment: FinalSegmentCallback | None = None,
    ) -> None:
        self.emit = emit_callback
        self.on_final_segment = on_final_segment

    def start_session(self, session: UserSession) -> bool:
        """Initialise et connecte un flux AssemblyAI v3 pour la session active."""
        settings = get_settings()
        if not settings.assemblyai_api_key:
            logger.error("Clé API AssemblyAI manquante dans la configuration.")
            self.emit(
                "application_error",
                {
                    "code": "CONFIG_ERROR",
                    "message": "AssemblyAI API key is missing on server.",
                },
            )
            return False

        try:
            session.transition_to(SessionState.CONNECTING)
            options = RealTimeTranscriberOptions(
                connect_timeout=15.0,
                max_connection_retries=3,
                connection_retry_delay=1.0,
            )
            transcriber = RealTimeTranscriber(
                options=options,
                api_key=settings.assemblyai_api_key,
            )

            def on_begin(_client: RealTimeTranscriber, event: BeginEvent) -> None:
                is_resumed = session.segment_counter > 0
                session.transcriber_connection_count += 1
                logger.info(
                    "Flux AssemblyAI #%d démarré (session %s, resumed=%s)",
                    session.transcriber_connection_count,
                    session.session_id,
                    is_resumed,
                )
                session.transition_to(SessionState.RECORDING)
                self.emit(
                    "transcription_started",
                    {
                        "session_id": session.session_id,
                        "sample_rate": settings.assemblyai_sample_rate,
                        "provider_session_id": event.id,
                        "is_resumed": is_resumed,
                        "existing_segments_count": session.segment_counter,
                    },
                )

            def on_turn(_client: RealTimeTranscriber, event: TurnEvent) -> None:
                if not event.transcript or not event.transcript.strip():
                    return

                text = event.transcript.strip()
                if event.end_of_turn:
                    segment_id = session.next_segment_id()
                    logger.info(
                        "Segment final %s (%d caractères)",
                        segment_id,
                        len(text),
                    )
                    self.emit(
                        "final_transcript",
                        {
                            "session_id": session.session_id,
                            "segment_id": segment_id,
                            "text": text,
                            "timestamp_ms": int(time.time() * 1000),
                        },
                    )
                    if self.on_final_segment:
                        self.on_final_segment(session, segment_id, text)
                else:
                    self.emit(
                        "partial_transcript",
                        {
                            "session_id": session.session_id,
                            "text": text,
                        },
                    )

            def on_error(_client: RealTimeTranscriber, error: RealTimeError) -> None:
                logger.error("Erreur stream AssemblyAI (%s) : %s", session.session_id, error)
                session.transition_to(SessionState.ERROR)
                self.emit(
                    "application_error",
                    {
                        "code": "TRANSCRIPTION_ERROR",
                        "message": f"Transcription error: {error}",
                    },
                )

            def on_terminated(_client: RealTimeTranscriber, event: TerminationEvent) -> None:
                logger.info("Flux AssemblyAI terminé pour session %s", session.session_id)
                session.transcriber = None
                session.transition_to(SessionState.STOPPED)
                self.emit(
                    "transcription_stopped",
                    {
                        "session_id": session.session_id,
                        "audio_duration_seconds": getattr(event, "audio_duration_seconds", 0),
                        "can_resume": True,
                        "segments_count": session.segment_counter,
                    },
                )

            transcriber.on(RealTimeEvents.Begin, on_begin)
            transcriber.on(RealTimeEvents.Turn, on_turn)
            transcriber.on(RealTimeEvents.Error, on_error)
            transcriber.on(RealTimeEvents.Termination, on_terminated)

            params = RealTimeParameters(
                sample_rate=settings.assemblyai_sample_rate,
                speech_model=settings.assemblyai_speech_model,
            )
            session.transcriber = transcriber
            transcriber.connect(params)
            return True

        except Exception as exc:
            logger.error("Échec démarrage session AssemblyAI : %s", exc)
            session.transition_to(SessionState.ERROR)
            self.emit(
                "application_error",
                {
                    "code": "CONNECT_FAILURE",
                    "message": f"Failed to connect to transcription service: {exc}",
                },
            )
            return False

    def stream_audio(self, session: UserSession, audio_chunk: bytes) -> None:
        """Transfère les octets PCM16 du navigateur vers AssemblyAI."""
        if not session or not session.transcriber:
            return
        if session.state != SessionState.RECORDING:
            return

        try:
            session.total_audio_bytes += len(audio_chunk)
            session.transcriber.stream(audio_chunk)
        except Exception as exc:
            logger.warning("Erreur transfert audio (%s) : %s", session.session_id, exc)

    def stop_session(self, session: UserSession) -> None:
        """Déconnecte proprement la session de transcription AssemblyAI."""
        if not session:
            return

        if session.state in (
            SessionState.RECORDING,
            SessionState.CONNECTING,
            SessionState.STOPPING,
        ):
            session.transition_to(SessionState.STOPPING)
            if session.transcriber:
                try:
                    logger.info("Déconnexion AssemblyAI pour session %s", session.session_id)
                    session.transcriber.disconnect()
                except Exception as exc:
                    logger.warning("Erreur déconnexion AssemblyAI : %s", exc)
                finally:
                    session.transcriber = None

            session.transition_to(SessionState.STOPPED)
            self.emit(
                "transcription_stopped",
                {
                    "session_id": session.session_id,
                    "can_resume": True,
                    "segments_count": session.segment_counter,
                },
            )


def make_threadsafe_emitter(
    websocket: Any,
    loop: asyncio.AbstractEventLoop,
) -> EmitCallback:
    """Construit un émetteur thread-safe pour pousser des événements JSON sur WebSocket."""

    def _emit(event: str, payload: dict[str, Any]) -> None:
        message = {"event": event, "data": payload}
        try:
            asyncio.run_coroutine_threadsafe(websocket.send_json(message), loop)
        except RuntimeError:
            logger.debug("Boucle asyncio fermée lors de l'émission de %s", event)

    return _emit
