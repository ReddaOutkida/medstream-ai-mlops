/**
 * MedStream AI - Audio Processor & Resampler
 * 
 * Captures microphone audio via Web Audio API, resamples from the browser's
 * native hardware rate (e.g. 44.1kHz or 48kHz) to 16,000 Hz, and converts
 * Float32 samples to 16-bit signed integer Linear PCM (raw binary bytes).
 */

class AudioStreamer {
    constructor(options = {}) {
        this.targetSampleRate = options.targetSampleRate || 16000;
        this.chunkDurationMs = options.chunkDurationMs || 100; // ~100ms frames
        this.onAudioChunk = options.onAudioChunk || (() => {});
        this.onError = options.onError || console.error;

        this.audioContext = null;
        this.mediaStream = null;
        this.sourceNode = null;
        this.processorNode = null;
        this.isRecording = false;

        // Internal buffer to accumulate ~100ms of 16kHz PCM
        this.samplesPerChunk = Math.floor((this.targetSampleRate * this.chunkDurationMs) / 1000);
        this.pcmBuffer = new Int16Array(this.samplesPerChunk);
        this.pcmBufferIndex = 0;
    }

    async start() {
        if (this.isRecording) return;

        try {
            // Request single-channel audio with noise suppression & echo cancellation
            this.mediaStream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    channelCount: 1,
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true
                }
            });

            const AudioContextClass = window.AudioContext || window.webkitAudioContext;
            this.audioContext = new AudioContextClass();
            const sourceSampleRate = this.audioContext.sampleRate;

            this.sourceNode = this.audioContext.createMediaStreamSource(this.mediaStream);

            // Buffer size of 4096 gives smooth processing without UI lockup
            const bufferSize = 4096;
            this.processorNode = this.audioContext.createScriptProcessor(bufferSize, 1, 1);

            this.processorNode.onaudioprocess = (event) => {
                if (!this.isRecording) return;

                const inputData = event.inputBuffer.getChannelData(0);
                this._processAndResample(inputData, sourceSampleRate);
            };

            // Connect graph (keep processor active by connecting to destination with muted output)
            this.sourceNode.connect(this.processorNode);
            this.processorNode.connect(this.audioContext.destination);

            this.isRecording = true;
            this.pcmBufferIndex = 0;

        } catch (err) {
            this.isRecording = false;
            this.onError(err);
            throw err;
        }
    }

    _processAndResample(inputData, sourceSampleRate) {
        if (sourceSampleRate === this.targetSampleRate) {
            // Direct conversion
            for (let i = 0; i < inputData.length; i++) {
                this._addSample(inputData[i]);
            }
        } else {
            // Linear interpolation resampling
            const ratio = sourceSampleRate / this.targetSampleRate;
            const newLength = Math.round(inputData.length / ratio);

            for (let i = 0; i < newLength; i++) {
                const srcIndex = i * ratio;
                const indexFloor = Math.floor(srcIndex);
                const indexCeil = Math.min(indexFloor + 1, inputData.length - 1);
                const frac = srcIndex - indexFloor;

                const sample = inputData[indexFloor] * (1 - frac) + inputData[indexCeil] * frac;
                this._addSample(sample);
            }
        }
    }

    _addSample(sample) {
        // Clamp Float32 [-1.0, 1.0] to signed Int16 [-32768, 32767]
        const clamped = Math.max(-1.0, Math.min(1.0, sample));
        const int16Val = clamped < 0 ? clamped * 0x8000 : clamped * 0x7FFF;

        this.pcmBuffer[this.pcmBufferIndex++] = Math.floor(int16Val);

        if (this.pcmBufferIndex >= this.samplesPerChunk) {
            // Emit raw ArrayBuffer chunk
            const chunkToSend = this.pcmBuffer.slice(0, this.pcmBufferIndex).buffer;
            this.onAudioChunk(chunkToSend);
            this.pcmBufferIndex = 0;
        }
    }

    stop() {
        this.isRecording = false;

        // Flush remaining buffer if any
        if (this.pcmBufferIndex > 0) {
            const finalChunk = this.pcmBuffer.slice(0, this.pcmBufferIndex).buffer;
            this.onAudioChunk(finalChunk);
            this.pcmBufferIndex = 0;
        }

        // Clean up audio graph nodes
        if (this.processorNode) {
            this.processorNode.disconnect();
            this.processorNode.onaudioprocess = null;
            this.processorNode = null;
        }

        if (this.sourceNode) {
            this.sourceNode.disconnect();
            this.sourceNode = null;
        }

        if (this.audioContext && this.audioContext.state !== 'closed') {
            this.audioContext.close();
            this.audioContext = null;
        }

        // Release hardware microphone tracks
        if (this.mediaStream) {
            this.mediaStream.getTracks().forEach(track => track.stop());
            this.mediaStream = null;
        }
    }
}

window.AudioStreamer = AudioStreamer;
