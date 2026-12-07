const startButton = document.querySelector("#startButton");
const stopButton = document.querySelector("#stopButton");
const againButton = document.querySelector("#againButton");
const statusMessage = document.querySelector("#status");
const previewSection = document.querySelector("#previewSection");
const audioPreview = document.querySelector("#audioPreview");
const recordingInfo = document.querySelector(".recording-info");
const recordingLabel = document.querySelector("#recordingLabel");
const recordingTime = document.querySelector("#recordingTime");
const receiverIdInput = document.querySelector("#receiverId");
const sendButton = document.querySelector("#sendButton");

// Keep this address aligned with the Flask server and its FRONTEND_ORIGIN setting.
const API_BASE_URL = "http://127.0.0.1:5000";

let recorder;
let audioChunks = [];
let previewUrl;
let recordingBlob;
let recordingStartedAt;
let timerInterval;

function formatTime(seconds) {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remainingSeconds = (seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remainingSeconds}`;
}

function setRecordingState(isRecording) {
  recordingInfo.classList.toggle("is-recording", isRecording);
  recordingLabel.textContent = isRecording ? "Recording" : "Not recording";
  if (isRecording) {
    recordingStartedAt = Date.now();
    recordingTime.textContent = "00:00";
    timerInterval = window.setInterval(() => {
      recordingTime.textContent = formatTime(Math.floor((Date.now() - recordingStartedAt) / 1000));
    }, 250);
  } else if (timerInterval) {
    window.clearInterval(timerInterval);
    timerInterval = undefined;
  }
}

function showStatus(message, isError = false) {
  statusMessage.textContent = message;
  statusMessage.classList.toggle("error", isError);
}

function clearPreview() {
  audioPreview.pause();
  audioPreview.removeAttribute("src");
  audioPreview.load();
  previewSection.hidden = true;
  sendButton.disabled = true;
  recordingBlob = undefined;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = undefined;
}

startButton.addEventListener("click", async () => {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    showStatus("This browser does not support audio recording. Try an up-to-date browser.", true);
    return;
  }

  clearPreview();
  audioChunks = [];
  recordingTime.textContent = "00:00";
  startButton.disabled = true;
  showStatus("Waiting for microphone permission...");

  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recorder = new MediaRecorder(stream);
    recorder.addEventListener("dataavailable", (event) => {
      if (event.data.size > 0) audioChunks.push(event.data);
    });
    recorder.addEventListener("stop", () => {
      setRecordingState(false);
      stream.getTracks().forEach((track) => track.stop());
      if (audioChunks.length === 0) {
        showStatus("No audio was captured. Please try recording again.", true);
        startButton.disabled = false;
        againButton.disabled = false;
        return;
      }

      recordingBlob = new Blob(audioChunks, { type: recorder.mimeType || audioChunks[0].type });
      previewUrl = URL.createObjectURL(recordingBlob);
      audioPreview.src = previewUrl;
      previewSection.hidden = false;
      showStatus("Recording ready. Play it back or record again.");
      startButton.disabled = false;
      stopButton.disabled = true;
      againButton.disabled = false;
      sendButton.disabled = false;
    });
    recorder.addEventListener("error", () => {
      setRecordingState(false);
      stream.getTracks().forEach((track) => track.stop());
      startButton.disabled = false;
      stopButton.disabled = true;
      showStatus("A recording error occurred. Please try again.", true);
    });

    recorder.start();
    setRecordingState(true);
    stopButton.disabled = false;
    againButton.disabled = true;
    showStatus("Recording... speak your Tulu message.");
  } catch (error) {
    setRecordingState(false);
    stream?.getTracks().forEach((track) => track.stop());
    startButton.disabled = false;
    const message = error.name === "NotAllowedError"
      ? "Microphone permission was denied. Allow microphone access in your browser and try again."
      : error.name === "NotFoundError"
        ? "No microphone was found. Connect a microphone and try again."
        : "Could not start recording. Check your microphone and try again.";
    showStatus(message, true);
  }
});

stopButton.addEventListener("click", () => {
  if (recorder?.state === "recording") {
    stopButton.disabled = true;
    showStatus("Preparing your recording...");
    recorder.stop();
  }
});

againButton.addEventListener("click", () => {
  clearPreview();
  audioChunks = [];
  recordingTime.textContent = "00:00";
  againButton.disabled = true;
  showStatus("Ready to record again.");
});

function audioFileDetails(blob) {
  const mimeType = blob.type.toLowerCase().split(";")[0];
  const extensionByType = {
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/ogg": "ogg",
    "application/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav"
  };
  const extension = extensionByType[mimeType];
  return extension ? { extension, mimeType } : undefined;
}

sendButton.addEventListener("click", async () => {
  const receiverId = Number(receiverIdInput.value);
  if (!Number.isInteger(receiverId) || receiverId <= 0) {
    showStatus("Enter a valid recipient account ID.", true);
    receiverIdInput.focus();
    return;
  }
  if (!recordingBlob || recordingBlob.size === 0) {
    showStatus("Make a recording before sending.", true);
    return;
  }
  if (recordingBlob.size > 10 * 1024 * 1024) {
    showStatus("This recording is larger than the 10 MiB upload limit. Record a shorter message.", true);
    return;
  }

  const fileDetails = audioFileDetails(recordingBlob);
  if (!fileDetails) {
    showStatus(`This browser recorded ${recordingBlob.type || "an unknown format"}, which the audio API does not accept.`, true);
    return;
  }

  const formData = new FormData();
  formData.append("receiver_id", String(receiverId));
  formData.append("message_type", "audio");
  formData.append("audio", recordingBlob, `tulu-message.${fileDetails.extension}`);

  sendButton.disabled = true;
  showStatus("Uploading your original recording...");
  try {
    const response = await fetch(`${API_BASE_URL}/api/messages/audio`, {
      method: "POST",
      credentials: "include",
      body: formData
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401) {
        throw new Error("Please sign in to the marketplace before sending an audio message.");
      }
      throw new Error(result.error || `Upload failed (HTTP ${response.status}).`);
    }

    showStatus(`Audio message ${result.message?.message_id ?? ""} sent successfully. The original recording was uploaded.`);
  } catch (error) {
    const networkError = error instanceof TypeError;
    showStatus(networkError
      ? "Could not reach Flask. Check that the server is running and its CORS origin matches this page."
      : error.message || "Upload failed. Please try again.", true);
    sendButton.disabled = false;
  }
});
