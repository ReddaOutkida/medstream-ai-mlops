/**
 * MedStream AI - Frontend Application Controller
 * Handles WebSocket lifecycle, microphone audio streaming, session state machine,
 * pause/stop-and-resume workflows, ML triage classification badges, and safe DOM rendering.
 */

document.addEventListener('DOMContentLoaded', () => {
    const socketStatusEl = document.getElementById('socket-status');
    const startBtn = document.getElementById('start-btn');
    const startBtnLabel = document.getElementById('start-btn-label');
    const stopBtn = document.getElementById('stop-btn');
    const stopBtnLabel = document.getElementById('stop-btn-label');
    const newSessionBtn = document.getElementById('new-session-btn');
    const sessionTimerEl = document.getElementById('session-timer');
    const recordingBadgeEl = document.getElementById('recording-badge');
    const partialTranscriptEl = document.getElementById('partial-transcript');
    const finalizedListEl = document.getElementById('finalized-list');
    const emptyTranscriptStateEl = document.getElementById('empty-transcript-state');
    const errorBannerEl = document.getElementById('error-banner');
    const errorMessageEl = document.getElementById('error-message');
    const closeErrorBtn = document.getElementById('close-error-btn');
    const entityCardsContainerEl = document.getElementById('entity-cards-container');

    const newSessionModal = document.getElementById('new-session-modal');
    const modalConfirmBtn = document.getElementById('modal-confirm-btn');
    const modalCancelBtn = document.getElementById('modal-cancel-btn');
    const modalSessionId = document.getElementById('modal-session-id');

    const UI_STATE = {
        READY: 'READY',
        CONNECTING: 'CONNECTING',
        RECORDING: 'RECORDING',
        PAUSED: 'PAUSED'
    };

    let currentUIState = UI_STATE.READY;
    let socket = null;
    let reconnectTimer = null;
    let audioStreamer = null;
    let currentSessionId = null;
    let isRecording = false;

    let timerInterval = null;
    let recordingStartTime = null;
    let accumulatedDurationSeconds = 0;

    const transcriptSegments = new Map();

    function emitEvent(eventName, payload = {}) {
        if (socket && socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ event: eventName, data: payload }));
        }
    }

    function initSocket() {
        const wsScheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${wsScheme}//${window.location.host}/ws/transcription`;
        socket = new WebSocket(wsUrl);
        socket.binaryType = 'arraybuffer';

        socket.addEventListener('open', () => {
            updateStatus('Connected', 'badge-connected');
        });

        socket.addEventListener('close', () => {
            updateStatus('Disconnected', 'badge-disconnected');
            if (isRecording) {
                pauseDictation();
                showError('Lost connection to server. Recording paused.');
            }
            if (!reconnectTimer) {
                reconnectTimer = setTimeout(() => {
                    reconnectTimer = null;
                    initSocket();
                }, 3000);
            }
        });

        socket.addEventListener('message', (evt) => {
            try {
                const msg = JSON.parse(evt.data);
                handleServerEvent(msg.event, msg.data || {});
            } catch (err) {
                console.error('Malformed WebSocket message:', err);
            }
        });
    }

    function handleServerEvent(eventName, data) {
        switch (eventName) {
            case 'connection_status':
                currentSessionId = data.session_id;
                checkBrowserRefreshRecovery(data.session_id);
                break;

            case 'session_created':
                currentSessionId = data.session_id;
                sessionStorage.setItem('medstream_active_session', data.session_id);
                break;

            case 'transcription_started':
                currentSessionId = data.session_id;
                isRecording = true;
                setUIState(UI_STATE.RECORDING);
                startTimer();
                break;

            case 'partial_transcript':
                if (data.text) {
                    partialTranscriptEl.textContent = data.text;
                    partialTranscriptEl.style.display = 'block';
                }
                break;

            case 'final_transcript':
                partialTranscriptEl.textContent = '';
                partialTranscriptEl.style.display = 'none';
                appendFinalSegment(data.segment_id, data.text, data.timestamp_ms);
                sessionStorage.setItem('medstream_last_segments_count', String(transcriptSegments.size));
                break;

            case 'analysis_started':
                updateSegmentStatus(data.segment_id, 'Analyzing clinical entities...');
                break;

            case 'analysis_completed':
                handleAnalysisCompleted(data.segment_id, data.data, data.triage || null);
                break;

            case 'analysis_failed':
                updateSegmentStatus(
                    data.segment_id,
                    'Analysis failed: ' + (data.error || 'Unknown error'),
                    true
                );
                break;

            case 'export_status':
                handleExportStatus(data);
                break;

            case 'application_error':
                showError(`[${data.code || 'ERROR'}] ${data.message || 'An unexpected error occurred.'}`);
                if (currentUIState === UI_STATE.CONNECTING || isRecording) {
                    cleanupAudio();
                    setUIState(transcriptSegments.size > 0 ? UI_STATE.PAUSED : UI_STATE.READY);
                }
                break;

            case 'transcription_stopped':
                isRecording = false;
                cleanupAudio();
                pauseTimer();
                setUIState(UI_STATE.PAUSED);
                break;
        }
    }

    function updateStatus(text, className) {
        if (!socketStatusEl) return;
        socketStatusEl.textContent = text;
        socketStatusEl.className = 'status-badge ' + className;
    }

    function showError(msg) {
        if (errorMessageEl) errorMessageEl.textContent = msg;
        if (errorBannerEl) errorBannerEl.style.display = 'flex';
    }

    function hideError() {
        if (errorBannerEl) errorBannerEl.style.display = 'none';
    }

    if (closeErrorBtn) {
        closeErrorBtn.addEventListener('click', hideError);
    }

    function checkBrowserRefreshRecovery(newSessionId) {
        const prevSession = sessionStorage.getItem('medstream_active_session');
        const prevCount = parseInt(sessionStorage.getItem('medstream_last_segments_count') || '0', 10);

        if (prevSession && prevCount > 0 && prevSession !== newSessionId) {
            showError(
                `Browser reloaded: previous encounter (${prevCount} segments) was archived in Google Sheets under session ${prevSession.slice(0, 8)}... Initialized new session.`
            );
        }
        sessionStorage.setItem('medstream_active_session', newSessionId);
    }

    function setUIState(newState) {
        currentUIState = newState;

        switch (newState) {
            case UI_STATE.READY:
                startBtn.disabled = false;
                startBtn.className = 'btn btn-primary';
                if (startBtnLabel) startBtnLabel.textContent = 'Start Recording';
                stopBtn.disabled = true;
                if (stopBtnLabel) stopBtnLabel.textContent = 'Pause / Stop';
                if (newSessionBtn) newSessionBtn.style.display = 'none';

                recordingBadgeEl.className = 'recording-indicator';
                recordingBadgeEl.textContent = 'Ready';
                break;

            case UI_STATE.CONNECTING:
                startBtn.disabled = true;
                if (startBtnLabel) startBtnLabel.textContent = 'Connecting...';
                stopBtn.disabled = true;
                if (newSessionBtn) newSessionBtn.disabled = true;

                recordingBadgeEl.className = 'recording-indicator connecting';
                recordingBadgeEl.textContent = 'Connecting...';
                break;

            case UI_STATE.RECORDING:
                startBtn.disabled = true;
                if (startBtnLabel) startBtnLabel.textContent = 'Recording...';
                stopBtn.disabled = false;
                if (stopBtnLabel) stopBtnLabel.textContent = 'Pause / Stop';
                if (newSessionBtn) {
                    newSessionBtn.style.display = 'inline-flex';
                    newSessionBtn.disabled = true;
                }

                recordingBadgeEl.className = 'recording-indicator active';
                recordingBadgeEl.textContent = '● Live Recording';
                break;

            case UI_STATE.PAUSED:
                startBtn.disabled = false;
                startBtn.className = 'btn btn-primary';
                if (startBtnLabel) startBtnLabel.textContent = 'Resume Recording';
                stopBtn.disabled = true;
                if (stopBtnLabel) stopBtnLabel.textContent = 'Paused';
                if (newSessionBtn) {
                    newSessionBtn.style.display = 'inline-flex';
                    newSessionBtn.disabled = false;
                }

                recordingBadgeEl.className = 'recording-indicator paused';
                recordingBadgeEl.textContent = '⏸ Paused / Stopped';
                break;
        }
    }

    async function startOrResumeDictation() {
        if (isRecording || currentUIState === UI_STATE.CONNECTING) return;
        hideError();
        setUIState(UI_STATE.CONNECTING);

        try {
            audioStreamer = new AudioStreamer({
                targetSampleRate: 16000,
                chunkDurationMs: 100,
                onAudioChunk: (arrayBuffer) => {
                    if (socket && socket.readyState === WebSocket.OPEN && isRecording) {
                        socket.send(arrayBuffer);
                    }
                },
                onError: (err) => {
                    console.error('Audio capture error:', err);
                    showError('Microphone hardware error: ' + (err.message || 'Could not access audio device.'));
                    pauseDictation();
                }
            });

            await audioStreamer.start();
            emitEvent('start_transcription', { session_id: currentSessionId });
        } catch (err) {
            console.error('Failed to start microphone or connection:', err);
            showError('Microphone permission denied or audio device unavailable.');
            cleanupAudio();
            setUIState(transcriptSegments.size > 0 ? UI_STATE.PAUSED : UI_STATE.READY);
        }
    }

    function pauseDictation() {
        if (!isRecording && (!audioStreamer || !audioStreamer.isRecording)) return;

        isRecording = false;
        cleanupAudio();
        pauseTimer();

        emitEvent('stop_transcription', { session_id: currentSessionId });

        partialTranscriptEl.textContent = '';
        partialTranscriptEl.style.display = 'none';
        setUIState(UI_STATE.PAUSED);
    }

    function cleanupAudio() {
        if (audioStreamer) {
            audioStreamer.stop();
            audioStreamer = null;
        }
    }

    function startTimer() {
        recordingStartTime = Date.now();
        clearInterval(timerInterval);

        timerInterval = setInterval(() => {
            const currentRunSeconds = Math.floor((Date.now() - recordingStartTime) / 1000);
            const totalSeconds = accumulatedDurationSeconds + currentRunSeconds;
            const mins = String(Math.floor(totalSeconds / 60)).padStart(2, '0');
            const secs = String(totalSeconds % 60).padStart(2, '0');
            sessionTimerEl.textContent = `${mins}:${secs}`;
        }, 1000);
    }

    function pauseTimer() {
        if (recordingStartTime) {
            accumulatedDurationSeconds += Math.floor((Date.now() - recordingStartTime) / 1000);
            recordingStartTime = null;
        }
        clearInterval(timerInterval);
    }

    function resetTimer() {
        clearInterval(timerInterval);
        recordingStartTime = null;
        accumulatedDurationSeconds = 0;
        sessionTimerEl.textContent = '00:00';
    }

    function handleNewSessionClick() {
        if (isRecording) {
            showError('Please pause or stop the current recording before starting a new encounter.');
            return;
        }

        if (transcriptSegments.size > 0) {
            if (modalSessionId) {
                modalSessionId.textContent = currentSessionId ? `${currentSessionId.slice(0, 8)}...` : 'Active';
            }
            if (newSessionModal && typeof newSessionModal.showModal === 'function') {
                newSessionModal.showModal();
            } else if (confirm('Start a new recording session? This will clear the active workspace. Previous records remain archived in Google Sheets.')) {
                executeNewSession();
            }
        } else {
            executeNewSession();
        }
    }

    function executeNewSession() {
        if (newSessionModal && newSessionModal.open) {
            newSessionModal.close();
        }

        hideError();
        cleanupAudio();
        resetTimer();

        transcriptSegments.clear();
        sessionStorage.setItem('medstream_last_segments_count', '0');

        finalizedListEl.replaceChildren();
        if (emptyTranscriptStateEl) {
            emptyTranscriptStateEl.style.display = 'block';
        }
        partialTranscriptEl.textContent = '';
        partialTranscriptEl.style.display = 'none';

        restoreEmptyInsightsState();
        emitEvent('new_session', {});
        setUIState(UI_STATE.READY);
    }

    function restoreEmptyInsightsState() {
        if (!entityCardsContainerEl) return;
        entityCardsContainerEl.replaceChildren();

        const emptyDiv = document.createElement('div');
        emptyDiv.id = 'empty-insights-state';
        emptyDiv.className = 'empty-insights-state';

        const iconDiv = document.createElement('div');
        iconDiv.className = 'empty-insights-icon';
        iconDiv.innerHTML = '&#9878;';

        const strongEl = document.createElement('strong');
        strongEl.textContent = 'No Clinical Entities Yet';

        const pEl = document.createElement('p');
        pEl.textContent = 'Extracted clinical entities, triage classification, negated findings, and Google Sheets persistence confirmations will populate here as dictation proceeds.';

        emptyDiv.appendChild(iconDiv);
        emptyDiv.appendChild(strongEl);
        emptyDiv.appendChild(pEl);
        entityCardsContainerEl.appendChild(emptyDiv);
    }

    if (modalCancelBtn) {
        modalCancelBtn.addEventListener('click', () => {
            if (newSessionModal) newSessionModal.close();
        });
    }

    if (modalConfirmBtn) {
        modalConfirmBtn.addEventListener('click', executeNewSession);
    }

    function appendFinalSegment(segmentId, text, timestampMs) {
        if (emptyTranscriptStateEl) {
            emptyTranscriptStateEl.style.display = 'none';
        }

        transcriptSegments.set(segmentId, {
            text: text,
            timestampMs: timestampMs,
            entities: [],
            status: 'Committed'
        });

        const segmentCard = document.createElement('div');
        segmentCard.className = 'segment-card';
        segmentCard.id = `segment-${segmentId}`;

        const cardHeader = document.createElement('div');
        cardHeader.className = 'segment-header';

        const segIdSpan = document.createElement('span');
        segIdSpan.className = 'segment-id';
        segIdSpan.textContent = `Segment #${transcriptSegments.size}`;

        const headerRight = document.createElement('div');
        headerRight.className = 'segment-header-right';

        const timeSpan = document.createElement('span');
        timeSpan.className = 'segment-time';
        const dateObj = timestampMs ? new Date(timestampMs) : new Date();
        timeSpan.textContent = dateObj.toLocaleTimeString();

        const statusTag = document.createElement('span');
        statusTag.className = 'segment-status-tag tag-transcribed';
        statusTag.id = `status-${segmentId}`;
        statusTag.textContent = 'Transcribed';

        headerRight.appendChild(timeSpan);
        headerRight.appendChild(statusTag);

        cardHeader.appendChild(segIdSpan);
        cardHeader.appendChild(headerRight);

        const textContainer = document.createElement('p');
        textContainer.className = 'segment-text';
        textContainer.id = `text-${segmentId}`;
        textContainer.textContent = text;

        segmentCard.appendChild(cardHeader);
        segmentCard.appendChild(textContainer);

        finalizedListEl.appendChild(segmentCard);
        segmentCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }

    function updateSegmentStatus(segmentId, statusText, isError = false) {
        const tag = document.getElementById(`status-${segmentId}`);
        if (tag) {
            tag.textContent = statusText;
            tag.className = 'segment-status-tag ' + (isError ? 'tag-error' : 'tag-processing');
        }
    }

    function handleAnalysisCompleted(segmentId, extractionData, triageData) {
        const seg = transcriptSegments.get(segmentId);
        if (seg) {
            seg.entities = extractionData.entities || [];
            seg.summary = extractionData.summary || '';
            seg.triage = triageData;
        }
        updateSegmentStatus(segmentId, 'Analyzed');
        attachTriageBadge(segmentId, triageData);
        renderEntityHighlights(segmentId, extractionData);
        renderClinicalInsightsCards(segmentId, extractionData, triageData);
    }

    function attachTriageBadge(segmentId, triageData) {
        if (!triageData || !triageData.triage_label) return;
        const headerRight = document.querySelector(`#segment-${CSS.escape(segmentId)} .segment-header-right`);
        if (!headerRight || headerRight.querySelector('.triage-badge')) return;

        const badge = document.createElement('span');
        const label = triageData.triage_label.toUpperCase();
        badge.className = `triage-badge triage-${label.toLowerCase()}`;
        const pct = triageData.confidence ? ` (${Math.round(triageData.confidence * 100)}%)` : '';
        badge.textContent = `Triage: ${label}${pct}`;
        headerRight.prepend(badge);
    }

    function renderEntityHighlights(segmentId, data) {
        const textContainer = document.getElementById(`text-${segmentId}`);
        if (!textContainer) return;

        const sourceText = data.source_text || textContainer.textContent;
        const entities = data.entities || [];

        if (entities.length === 0) {
            textContainer.textContent = sourceText;
            return;
        }

        const matches = [];
        const lowerSource = sourceText.toLowerCase();

        entities.forEach((entity) => {
            if (!entity.text) return;
            const term = entity.text.trim();
            if (!term) return;

            const lowerTerm = term.toLowerCase();
            let startIndex = 0;

            while ((startIndex = lowerSource.indexOf(lowerTerm, startIndex)) !== -1) {
                matches.push({
                    start: startIndex,
                    end: startIndex + term.length,
                    entity: entity
                });
                startIndex += term.length;
            }
        });

        matches.sort((a, b) => a.start - b.start || (b.end - b.start) - (a.end - a.start));

        const nonOverlapping = [];
        let lastEnd = 0;
        for (const m of matches) {
            if (m.start >= lastEnd) {
                nonOverlapping.push(m);
                lastEnd = m.end;
            }
        }

        const fragment = document.createDocumentFragment();
        let cursor = 0;

        for (const match of nonOverlapping) {
            if (match.start > cursor) {
                fragment.appendChild(document.createTextNode(sourceText.slice(cursor, match.start)));
            }

            const span = document.createElement('span');
            span.className = `highlight-entity highlight-${match.entity.entity_type.toLowerCase()}`;
            if (match.entity.negation_status === 'NEGATED') {
                span.classList.add('highlight-negated');
            }
            span.textContent = sourceText.slice(match.start, match.end);
            span.title = `${match.entity.entity_type}: ${match.entity.negation_status} (${match.entity.certainty})`;

            fragment.appendChild(span);
            cursor = match.end;
        }

        if (cursor < sourceText.length) {
            fragment.appendChild(document.createTextNode(sourceText.slice(cursor)));
        }

        textContainer.replaceChildren(fragment);
    }

    function renderClinicalInsightsCards(segmentId, data, triageData) {
        if (!entityCardsContainerEl) return;

        const emptyState = entityCardsContainerEl.querySelector('#empty-insights-state, .empty-insights-state');
        if (emptyState) {
            emptyState.remove();
        }

        const segmentWrapper = document.createElement('div');
        segmentWrapper.className = 'segment-insights-wrapper';
        segmentWrapper.id = `insights-${segmentId}`;

        const segmentHeader = document.createElement('div');
        segmentHeader.className = 'insights-segment-header';
        const triageText = triageData && triageData.triage_label ? ` — Triage: ${triageData.triage_label}` : '';
        segmentHeader.textContent = `Insights for Segment #${transcriptSegments.size}${triageText}`;
        segmentWrapper.appendChild(segmentHeader);

        if (data.summary) {
            const summaryBox = document.createElement('div');
            summaryBox.className = 'clinical-summary-box';

            const summaryHeader = document.createElement('div');
            summaryHeader.className = 'clinical-summary-header';

            const summaryTitle = document.createElement('span');
            summaryTitle.className = 'clinical-summary-title';
            summaryTitle.textContent = 'Clinical Summary';

            summaryHeader.appendChild(summaryTitle);

            const summaryText = document.createElement('p');
            summaryText.className = 'clinical-summary-text';
            summaryText.textContent = data.summary;

            summaryBox.appendChild(summaryHeader);
            summaryBox.appendChild(summaryText);
            segmentWrapper.appendChild(summaryBox);
        }

        const groups = {
            'CONDITION': [],
            'ANATOMY': [],
            'MEDICATION': [],
            'TEST_PROCEDURE': [],
            'PHI': []
        };

        (data.entities || []).forEach(e => {
            if (groups[e.entity_type]) {
                groups[e.entity_type].push(e);
            }
        });

        const groupLabels = {
            'CONDITION': 'Conditions & Symptoms',
            'ANATOMY': 'Anatomical Mentions',
            'MEDICATION': 'Medications',
            'TEST_PROCEDURE': 'Tests & Procedures',
            'PHI': 'Protected Health Info (PHI)'
        };

        let entityCount = 0;

        for (const [type, list] of Object.entries(groups)) {
            if (list.length === 0) continue;
            entityCount += list.length;

            const groupDiv = document.createElement('div');
            groupDiv.className = `entity-group entity-group-${type.toLowerCase()}`;

            const titleDiv = document.createElement('div');
            titleDiv.className = 'entity-group-title';
            titleDiv.textContent = `${groupLabels[type]} (${list.length})`;
            groupDiv.appendChild(titleDiv);

            list.forEach(ent => {
                const itemDiv = document.createElement('div');
                itemDiv.className = `entity-item-card border-${type.toLowerCase()}`;

                const headerRow = document.createElement('div');
                headerRow.className = 'entity-header-row';

                const termSpan = document.createElement('span');
                termSpan.className = 'entity-term';
                termSpan.textContent = ent.text;

                const statusBadge = document.createElement('span');
                if (ent.negation_status === 'NEGATED') {
                    statusBadge.className = 'badge-qualifier badge-negated';
                    statusBadge.textContent = 'NEGATED';
                } else if (ent.certainty === 'SUSPECTED') {
                    statusBadge.className = 'badge-qualifier badge-uncertain';
                    statusBadge.textContent = 'SUSPECTED';
                } else {
                    statusBadge.className = 'badge-qualifier badge-affirmed';
                    statusBadge.textContent = 'AFFIRMED';
                }

                headerRow.appendChild(termSpan);
                headerRow.appendChild(statusBadge);
                itemDiv.appendChild(headerRow);

                if (ent.attributes && (ent.attributes.dosage || ent.attributes.route || ent.attributes.frequency)) {
                    const attrDiv = document.createElement('div');
                    attrDiv.className = 'entity-attributes';
                    const parts = [];
                    if (ent.attributes.dosage) parts.push(`Dose: ${ent.attributes.dosage}`);
                    if (ent.attributes.route) parts.push(`Route: ${ent.attributes.route}`);
                    if (ent.attributes.frequency) parts.push(`Freq: ${ent.attributes.frequency}`);
                    attrDiv.textContent = parts.join(' | ');
                    itemDiv.appendChild(attrDiv);
                }

                if (ent.evidence_text) {
                    const evDiv = document.createElement('div');
                    evDiv.className = 'entity-evidence';
                    evDiv.textContent = `"${ent.evidence_text}"`;
                    itemDiv.appendChild(evDiv);
                }

                groupDiv.appendChild(itemDiv);
            });

            segmentWrapper.appendChild(groupDiv);
        }

        if (entityCount === 0 && !data.summary) {
            const noEntDiv = document.createElement('div');
            noEntDiv.className = 'no-entities-note';
            noEntDiv.textContent = 'No clinical entities detected in this segment.';
            segmentWrapper.appendChild(noEntDiv);
        }

        entityCardsContainerEl.appendChild(segmentWrapper);
        segmentWrapper.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }

    function handleExportStatus(data) {
        const tag = document.getElementById(`status-${data.segment_id}`);
        if (!tag) return;

        let retryBtn = document.getElementById(`retry-btn-${data.segment_id}`);

        if (data.status === 'SUCCESS' || data.status === 'ALREADY_EXPORTED') {
            tag.textContent = 'Saved to Sheets ✓';
            tag.className = 'segment-status-tag tag-saved';
            if (retryBtn) retryBtn.remove();
        } else {
            tag.textContent = 'Export Failed ✗';
            tag.className = 'segment-status-tag tag-error';

            if (!retryBtn) {
                retryBtn = document.createElement('button');
                retryBtn.id = `retry-btn-${data.segment_id}`;
                retryBtn.className = 'btn-retry';
                retryBtn.textContent = 'Retry Save';
                retryBtn.onclick = () => {
                    retryBtn.disabled = true;
                    retryBtn.textContent = 'Retrying...';
                    emitEvent('retry_export', { segment_id: data.segment_id });
                };
                tag.parentNode.appendChild(retryBtn);
            } else {
                retryBtn.disabled = false;
                retryBtn.textContent = 'Retry Save';
            }
        }
    }

    startBtn.addEventListener('click', startOrResumeDictation);
    stopBtn.addEventListener('click', pauseDictation);
    if (newSessionBtn) {
        newSessionBtn.addEventListener('click', handleNewSessionClick);
    }

    initSocket();
});
