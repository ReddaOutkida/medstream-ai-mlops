"""Gestionnaire de sessions de dictée temps réel pour MedStream AI."""

import threading
import time
import uuid
from enum import StrEnum
from typing import Any

from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.session_manager")


class SessionState(StrEnum):
    """États de la machine à états d'une session de dictée."""

    IDLE = "IDLE"
    CONNECTING = "CONNECTING"
    RECORDING = "RECORDING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class UserSession:
    """Représente une session de dictée clinique active pour un client WebSocket."""

    def __init__(self, client_sid: str):
        self.session_id: str = str(uuid.uuid4())
        self.client_sid: str = client_sid
        self.state: SessionState = SessionState.IDLE
        self.created_at: float = time.time()
        self.segment_counter: int = 0
        self.transcriber: Any | None = None
        self.total_audio_bytes: int = 0
        self.extractions: dict[str, Any] = {}
        self.accumulated_duration_seconds: float = 0.0
        self.transcriber_connection_count: int = 0
        self.lock: threading.Lock = threading.Lock()

    def next_segment_id(self) -> str:
        """Génère un identifiant de segment monotone pour la session logique."""
        with self.lock:
            self.segment_counter += 1
            return f"{self.session_id}-seg-{self.segment_counter}"

    def can_transition_to(self, new_state: SessionState) -> bool:
        """Valide les transitions de la machine à états."""
        valid_transitions = {
            SessionState.IDLE: [SessionState.CONNECTING, SessionState.ERROR],
            SessionState.CONNECTING: [
                SessionState.RECORDING,
                SessionState.ERROR,
                SessionState.STOPPING,
                SessionState.STOPPED,
            ],
            SessionState.RECORDING: [
                SessionState.STOPPING,
                SessionState.ERROR,
                SessionState.STOPPED,
            ],
            SessionState.STOPPING: [SessionState.STOPPED, SessionState.ERROR],
            SessionState.STOPPED: [SessionState.IDLE, SessionState.CONNECTING],
            SessionState.ERROR: [
                SessionState.IDLE,
                SessionState.STOPPED,
                SessionState.CONNECTING,
            ],
        }
        return new_state in valid_transitions.get(self.state, [])

    def transition_to(self, new_state: SessionState) -> None:
        """Effectue la transition d'état de session de manière thread-safe."""
        with self.lock:
            if not self.can_transition_to(new_state):
                logger.warning(
                    "Transition invalide tentée : %s -> %s (session %s)",
                    self.state,
                    new_state,
                    self.session_id,
                )
            self.state = new_state
            logger.info("Session %s -> %s", self.session_id, new_state)


class SessionManager:
    """Gestionnaire thread-safe des sessions WebSocket actives."""

    def __init__(self) -> None:
        self._sessions: dict[str, UserSession] = {}
        self._lock: threading.Lock = threading.Lock()

    def get_session(self, client_sid: str) -> UserSession | None:
        """Retourne la session associée au client si elle existe."""
        with self._lock:
            return self._sessions.get(client_sid)

    def get_or_create_session(self, client_sid: str) -> UserSession:
        """Récupère ou crée une session pour un client."""
        with self._lock:
            if client_sid not in self._sessions:
                self._sessions[client_sid] = UserSession(client_sid)
                logger.info("Nouvelle session créée pour client WebSocket")
            return self._sessions[client_sid]

    def create_new_session(self, client_sid: str) -> UserSession:
        """Crée explicitement une nouvelle rencontre avec nouvel UUID et compteur remis à zéro."""
        with self._lock:
            old_session = self._sessions.get(client_sid)
            if old_session and old_session.transcriber:
                try:
                    old_session.transcriber.disconnect()
                except Exception as exc:
                    logger.warning("Erreur déconnexion ancien transcriber : %s", exc)
                old_session.transcriber = None
                old_session.state = SessionState.STOPPED

            new_session = UserSession(client_sid)
            self._sessions[client_sid] = new_session
            logger.info("Nouvelle session logique %s créée", new_session.session_id)
            return new_session

    def remove_session(self, client_sid: str) -> UserSession | None:
        """Supprime la session d'un client déconnecté."""
        with self._lock:
            return self._sessions.pop(client_sid, None)

    def active_session_count(self) -> int:
        """Retourne le nombre de sessions actives."""
        with self._lock:
            return len(self._sessions)


session_manager = SessionManager()
