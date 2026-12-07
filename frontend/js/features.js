const catchForm = document.querySelector('[data-catch-form]');
if (catchForm) {
  const fishType = catchForm.querySelector('#fish-type');
  const otherField = catchForm.querySelector('[data-other-field]');
  fishType.addEventListener('change', () => {
    otherField.hidden = fishType.value !== 'other';
    otherField.querySelector('input').required = fishType.value === 'other';
  });
  const catchDate = catchForm.querySelector('#catch-date');
  const availableDate = catchForm.querySelector('#available-date');
  const today = new Date().toISOString().slice(0, 10);
  catchDate.value = today;
  catchDate.max = today;
  availableDate.min = today;
  catchDate.addEventListener('change', () => { availableDate.min = catchDate.value; });
  catchForm.querySelector('[data-photo-input]').addEventListener('change', (event) => {
    const [file] = event.target.files;
    const preview = catchForm.querySelector('[data-photo-preview]');
    if (file) {
      preview.src = URL.createObjectURL(file);
      preview.hidden = false;
    }
  });
  catchForm.querySelector('[data-voice-entry]').addEventListener('click', () => {
    catchForm.querySelector('[data-voice-message]').textContent = 'Voice-entry controls can be connected by the Kannada-English voice team.';
  });
  catchForm.addEventListener('submit', (event) => {
    event.preventDefault();
    catchForm.querySelector('[data-catch-result]').textContent = 'Your listing details are ready for preview. Saving listings will be connected to the backend.';
  });
}

const fishSearch = document.querySelector('[data-fish-search]');
if (fishSearch) {
  fishSearch.addEventListener('input', () => {
    const query = fishSearch.value.trim().toLowerCase();
    let visible = 0;
    document.querySelectorAll('[data-fish-card]').forEach((card) => {
      const matches = card.dataset.search.includes(query);
      card.hidden = !matches;
      if (matches) visible += 1;
    });
    document.querySelector('[data-search-empty]').hidden = visible > 0;
  });
}

const orderForm = document.querySelector('[data-order-form]');
if (orderForm) {
  const quantity = orderForm.querySelector('[data-order-quantity]');
  const total = orderForm.querySelector('[data-order-total]');
  quantity.addEventListener('input', () => { total.textContent = `₹${Math.max(0, Number(quantity.value) * 850).toLocaleString('en-IN')}`; });
  orderForm.addEventListener('submit', (event) => {
    event.preventDefault();
    orderForm.querySelector('[data-order-result]').textContent = 'Your order request is ready. Sending and confirmation will be connected to the backend.';
  });
}

const chatForm = document.querySelector('[data-chat-form]');
if (chatForm) {
  chatForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const input = chatForm.querySelector('input');
    const bubble = document.createElement('div');
    bubble.className = 'chat-bubble sent';
    bubble.append(document.createTextNode(input.value));
    const time = document.createElement('time');
    time.textContent = 'Just now';
    bubble.append(time);
    document.querySelector('[data-chat-thread]').append(bubble);
    bubble.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    input.value = '';
  });
}

const voiceButton = document.querySelector('[data-kannada-voice]');
if (voiceButton) {
  voiceButton.addEventListener('click', () => {
    const status = document.querySelector('[data-kannada-status]');
    status.textContent = 'Interface ready. Kannada-English voice service will be connected by the voice team.';
    document.dispatchEvent(new CustomEvent('seabasket:kannada-voice-request'));
  });
}

const recordButton = document.querySelector('[data-record-button]');
if (recordButton) {
  const audioPreview = document.querySelector('[data-audio-preview]');
  const tuluStatus = document.querySelector('[data-tulu-status]');
  const clearButton = document.querySelector('[data-clear-audio]');
  const sendButton = document.querySelector('[data-send-audio]');
  const fileInput = document.querySelector('[data-audio-file]');
  let recorder;
  let chunks = [];
  let audioUrl;
  let stream;
  const showAudio = (blob) => {
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    audioUrl = URL.createObjectURL(blob);
    audioPreview.src = audioUrl;
    audioPreview.hidden = false;
    clearButton.disabled = false;
    sendButton.disabled = false;
    tuluStatus.textContent = 'Audio is ready to preview or send (demo only).';
  };
  recordButton.addEventListener('click', async () => {
    if (recorder?.state === 'recording') {
      recorder.stop();
      recordButton.classList.remove('recording');
      recordButton.innerHTML = '<span aria-hidden="true">●</span> Start recording';
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      tuluStatus.textContent = 'This browser does not support audio recording. Choose an audio file instead.';
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      recorder = new MediaRecorder(stream);
      recorder.addEventListener('dataavailable', (event) => { if (event.data.size) chunks.push(event.data); });
      recorder.addEventListener('stop', () => {
        showAudio(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }));
        stream.getTracks().forEach((track) => track.stop());
      }, { once: true });
      recorder.start();
      recordButton.classList.add('recording');
      recordButton.innerHTML = '<span aria-hidden="true">■</span> Stop recording';
      tuluStatus.textContent = 'Recording… select Stop recording when finished.';
    } catch {
      tuluStatus.textContent = 'Microphone access was not available. You can choose an audio file instead.';
    }
  });
  fileInput.addEventListener('change', () => { if (fileInput.files[0]) showAudio(fileInput.files[0]); });
  clearButton.addEventListener('click', () => {
    audioPreview.pause();
    audioPreview.removeAttribute('src');
    audioPreview.hidden = true;
    fileInput.value = '';
    clearButton.disabled = true;
    sendButton.disabled = true;
    tuluStatus.textContent = 'Audio cleared. Record or choose a file to continue.';
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    audioUrl = undefined;
  });
  sendButton.addEventListener('click', () => {
    tuluStatus.textContent = 'Audio is ready for the Tulu messaging integration. It has not been uploaded.';
    document.dispatchEvent(new CustomEvent('seabasket:tulu-audio-ready', { detail: { file: fileInput.files[0] || new File(chunks, 'voice-message.webm', { type: recorder?.mimeType || 'audio/webm' }) } }));
  });
}
