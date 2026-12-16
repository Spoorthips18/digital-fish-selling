const apiBaseUrl = window.SEA_BASKET_CONFIG?.API_BASE_URL || '';

function apiUrl(path) {
  return `${apiBaseUrl}${path}`;
}

async function requestApi(path, options = {}) {
  const response = await fetch(apiUrl(path), { credentials: 'include', ...options });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) throw new Error('Please sign in first, then reload this page.');
    throw new Error(result.error || `Request failed (${response.status}).`);
  }
  return result;
}

function getRecipientId() {
  const id = Number(document.querySelector('[data-recipient-id]')?.value);
  return Number.isInteger(id) && id > 0 ? id : null;
}

function getCurrentOrderId() {
  const orderId = Number(new URLSearchParams(window.location.search).get('order_id'));
  return Number.isInteger(orderId) && orderId > 0 ? orderId : null;
}

function audioUrl(path) {
  return path ? new URL(path, apiBaseUrl || window.location.href).href : '';
}

function appendConversationMessage(message, currentUserId) {
  const thread = document.querySelector('[data-chat-thread]');
  const empty = thread.querySelector('[data-chat-empty]');
  if (empty) empty.remove();

  const bubble = document.createElement('article');
  bubble.className = `chat-bubble ${message.sender_id === currentUserId ? 'sent' : 'received'}`;
  const original = document.createElement('p');
  original.textContent = message.message_text || message.original_transcript || 'Voice message';
  bubble.append(original);

  if (message.translated_text) {
    const translated = document.createElement('p');
    translated.className = 'translated-copy';
    translated.textContent = message.translated_text;
    bubble.append(translated);
  }
  if (message.audio_url) {
    const originalAudio = document.createElement('audio');
    originalAudio.controls = true;
    originalAudio.crossOrigin = 'use-credentials';
    originalAudio.src = audioUrl(message.audio_url);
    originalAudio.setAttribute('aria-label', 'Original voice message');
    bubble.append(originalAudio);
  }
  if (message.translated_audio_url) {
    const translatedAudio = document.createElement('audio');
    translatedAudio.controls = true;
    translatedAudio.crossOrigin = 'use-credentials';
    translatedAudio.src = audioUrl(message.translated_audio_url);
    translatedAudio.setAttribute('aria-label', 'Translated voice message');
    bubble.append(translatedAudio);
  }
  const time = document.createElement('time');
  time.textContent = message.created_at || 'Just now';
  bubble.append(time);
  thread.append(bubble);
  bubble.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

const catchForm = document.querySelector('[data-catch-form]');
if (catchForm) {
  const fishType = catchForm.querySelector('#fish-type');
  const otherField = catchForm.querySelector('[data-other-field]');
  const otherName = otherField.querySelector('input');
  fishType.addEventListener('change', () => {
    otherField.hidden = fishType.value !== 'other';
    otherName.required = fishType.value === 'other';
  });
  const catchDate = catchForm.querySelector('#catch-date');
  const readyTime = catchForm.querySelector('#available-time');
  const catchResult = catchForm.querySelector('[data-catch-result]');
  const draftSummary = catchForm.querySelector('[data-listing-draft-summary]');
  catchForm.querySelector('[data-photo-input]').addEventListener('change', (event) => {
    const [file] = event.target.files;
    const preview = catchForm.querySelector('[data-photo-preview]');
    if (file) {
      preview.src = URL.createObjectURL(file);
      preview.hidden = false;
    }
  });

  const recordButton = catchForm.querySelector('[data-listing-record]');
  const stopButton = catchForm.querySelector('[data-listing-stop]');
  const extractButton = catchForm.querySelector('[data-listing-extract]');
  const voiceLanguage = catchForm.querySelector('[data-listing-voice-language]');
  const audioInput = catchForm.querySelector('[data-listing-voice-file]');
  const audioPreview = catchForm.querySelector('[data-listing-preview]');
  const voiceStatus = catchForm.querySelector('[data-voice-message]');
  const manualFields = [...catchForm.querySelectorAll('[data-manual-listing-fields]')];
  const photoSections = [...catchForm.querySelectorAll('[data-listing-photo-section]')];
  const listingSubmit = catchForm.querySelector('[data-listing-submit]');
  const confirmText = catchForm.querySelector('[data-listing-confirm-text]');
  const voiceEntryHeading = catchForm.querySelector('[data-voice-entry-heading]');
  const requiredManualInputs = ['#fish-type', '#quantity', '#price', '#pickup-location']
    .map((selector) => catchForm.querySelector(selector));
  let listingRecorder;
  let listingStream;
  let listingChunks = [];
  let listingAudio;
  let listingAudioUrl;

  const isTuluVoiceOnly = () => voiceLanguage.value === 'tulu';
  const updateListingVoiceMode = () => {
    const tuluOnly = isTuluVoiceOnly();
    manualFields.forEach((element) => { element.hidden = tuluOnly; });
    photoSections.forEach((element) => { element.hidden = false; });
    requiredManualInputs.forEach((input) => { input.required = !tuluOnly; });
    otherName.required = !tuluOnly && fishType.value === 'other';
    extractButton.hidden = tuluOnly;
    extractButton.style.display = tuluOnly ? 'none' : '';
    voiceEntryHeading.textContent = tuluOnly ? 'Tulu voice-only catch' : 'Voice entry (optional)';
    listingSubmit.childNodes[0].textContent = tuluOnly ? 'Publish Tulu voice listing ' : 'Publish reviewed listing ';
    confirmText.textContent = tuluOnly
      ? 'I reviewed and confirm this Tulu voice listing before publishing.'
      : 'I reviewed and confirm these details before publishing.';
    recordButton.textContent = tuluOnly ? 'Record Tulu voice' : 'Record details';
    if (tuluOnly) {
      voiceStatus.textContent = 'Tulu mode is voice-only: record or choose a Tulu clip, preview it, then confirm to publish. Nothing is transcribed or translated.';
    } else if (listingAudio) {
      voiceStatus.textContent = 'Recording ready. Play it back before extracting the Kannada-English draft.';
    } else {
      voiceStatus.textContent = 'Record or choose audio to continue.';
    }
  };
  voiceLanguage.addEventListener('change', () => {
    extractButton.disabled = isTuluVoiceOnly() || !listingAudio;
    updateListingVoiceMode();
  });

  const showListingAudio = (blob) => {
    listingAudio = blob;
    if (listingAudioUrl) URL.revokeObjectURL(listingAudioUrl);
    listingAudioUrl = URL.createObjectURL(blob);
    audioPreview.src = listingAudioUrl;
    audioPreview.hidden = false;
    extractButton.disabled = isTuluVoiceOnly();
    voiceStatus.textContent = isTuluVoiceOnly()
      ? 'Tulu recording ready. Play it back here; it will not be transcribed or translated.'
      : 'Recording ready. Play it back before extracting the draft.';
  };

  recordButton.addEventListener('click', async () => {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      voiceStatus.textContent = 'This browser cannot record audio. Choose an audio file instead.';
      return;
    }
    try {
      listingStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      listingChunks = [];
      const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus']
        .find((type) => MediaRecorder.isTypeSupported(type));
      listingRecorder = mimeType
        ? new MediaRecorder(listingStream, { mimeType })
        : new MediaRecorder(listingStream);
      listingRecorder.addEventListener('dataavailable', (event) => {
        if (event.data.size) listingChunks.push(event.data);
      });
      listingRecorder.addEventListener('stop', () => {
        listingStream.getTracks().forEach((track) => track.stop());
        listingStream = undefined;
        stopButton.disabled = true;
        recordButton.disabled = false;
        recordButton.textContent = 'Record again';
        showListingAudio(new Blob(listingChunks, { type: listingRecorder.mimeType || 'audio/webm' }));
      }, { once: true });
      listingRecorder.start();
      recordButton.disabled = true;
      stopButton.disabled = false;
      voiceStatus.textContent = isTuluVoiceOnly()
        ? 'Recording Tulu voice only... Press Stop when finished.'
        : 'Recording... speak fish type, quantity, price, catch period, ready time, and pickup area.';
    } catch (error) {
      listingStream?.getTracks().forEach((track) => track.stop());
      listingStream = undefined;
      voiceStatus.textContent = `Could not start recording: ${error.message}`;
    }
  });
  stopButton.addEventListener('click', () => {
    if (listingRecorder?.state === 'recording') listingRecorder.stop();
  });
  audioInput.addEventListener('change', () => {
    const [file] = audioInput.files;
    if (file) showListingAudio(file);
  });

  const digitsToEnglish = (value) => value.replace(/[೦-೯]/g, (digit) =>
    String('೦೧೨೩೪೫೬೭೮೯'.indexOf(digit)));
  const firstNumber = (value) => {
    const match = digitsToEnglish(String(value || '')).replace(/,/g, '').match(/\d+(?:\.\d+)?/);
    return match ? Number(match[0]) : null;
  };
  const parsePeriod = (value) => {
    const period = String(value || '').toLowerCase();
    if (/morning|ಬೆಳಗ್ಗೆ|ಬೆಳಿಗ್ಗೆ/.test(period)) return 'morning';
    if (/afternoon|ಮಧ್ಯಾಹ್ನ/.test(period)) return 'afternoon';
    if (/evening|ಸಂಜೆ/.test(period)) return 'evening';
    return '';
  };
  const parseTime = (value) => {
    const normalized = digitsToEnglish(String(value || '')).toLowerCase();
    const match = normalized.match(/(\d{1,2})(?::(\d{2}))?\s*(am|pm)?/);
    if (!match) return '';
    let hour = Number(match[1]);
    const minute = Number(match[2] || 0);
    const meridiem = match[3] || (/ಸಂಜೆ|evening/.test(normalized) ? 'pm' : /ಬೆಳಗ್ಗೆ|ಬೆಳಿಗ್ಗೆ|morning/.test(normalized) ? 'am' : '');
    if (minute > 59) return '';
    if (meridiem) {
      if (hour < 1 || hour > 12) return '';
      if (meridiem === 'pm' && hour < 12) hour += 12;
      if (meridiem === 'am' && hour === 12) hour = 0;
    } else if (hour > 23) {
      return '';
    } else if (hour < 13) {
      return '';
    }
    return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
  };

  extractButton.addEventListener('click', async () => {
    if (isTuluVoiceOnly()) {
      voiceStatus.textContent = 'Tulu is voice-only here. No transcription or translation will be run; enter listing details manually.';
      return;
    }
    if (!listingAudio) {
      voiceStatus.textContent = 'Record or choose an audio file first.';
      return;
    }
    if (listingAudio.size > 10 * 1024 * 1024) {
      voiceStatus.textContent = 'The recording exceeds the backend 10 MiB limit.';
      return;
    }
    const extension = listingAudio.type.includes('ogg') ? 'ogg'
      : listingAudio.type.includes('mp4') ? 'm4a'
        : listingAudio.type.includes('wav') ? 'wav' : 'webm';
    const formData = new FormData();
    formData.append('language', catchForm.querySelector('[data-listing-voice-language]').value);
    formData.append('audio', listingAudio, `fish-listing.${extension}`);
    extractButton.disabled = true;
    voiceStatus.textContent = 'Transcribing and preparing a review-only draft...';
    try {
      const result = await requestApi('/kannada-english/api/fish-listing/draft', {
        method: 'POST', body: formData
      });
      const missing = new Set(result.missing_fields || []);
      const fishName = String(result.fish_type || '').trim();
      if (fishName && !missing.has('fish_type')) {
        if (/mixed|ಮಿಶ್ರ/i.test(fishName)) {
          fishType.value = 'Mixed Fish';
          otherField.hidden = true;
          otherName.required = false;
        } else {
          const known = [...fishType.options].find((option) => option.value !== 'other'
            && option.value && fishName.toLowerCase().includes(option.value.toLowerCase()));
          if (known) {
            fishType.value = known.value;
            otherField.hidden = true;
            otherName.required = false;
          } else {
            fishType.value = 'other';
            otherField.hidden = false;
            otherName.required = true;
            otherName.value = fishName;
          }
        }
      }
      const quantity = firstNumber(result.quantity);
      if (quantity !== null && !missing.has('quantity')) catchForm.querySelector('#quantity').value = quantity;
      const price = firstNumber(result.price_per_kg);
      if (price !== null && !missing.has('price_per_kg')) catchForm.querySelector('#price').value = price;
      const period = parsePeriod(result.catch_period);
      if (period && !missing.has('catch_period')) catchForm.querySelector('#catch-period').value = period;
      const time = parseTime(result.ready_to_sell_time);
      if (time && !missing.has('ready_to_sell_time')) readyTime.value = time;
      if (result.pickup_location && !missing.has('pickup_location')) {
        catchForm.querySelector('#pickup-location').value = result.pickup_location;
      }

      // The speaker did not provide calendar dates in this feature; leave those inputs untouched.
      catchForm.querySelector('[data-listing-confirm]').checked = false;
      draftSummary.replaceChildren();
      const transcript = document.createElement('p');
      transcript.textContent = `Transcript: ${result.transcript || '(not returned)'}`;
      draftSummary.append(transcript);
      const missingSummary = document.createElement('p');
      missingSummary.textContent = missing.size
        ? `Please confirm or fill these fields: ${[...missing].join(', ')}`
        : 'Review every populated field and fill any required details before publishing.';
      draftSummary.append(missingSummary);
      draftSummary.hidden = false;
      voiceStatus.textContent = 'Draft extracted. Review and correct the fields; nothing has been published.';
    } catch (error) {
      voiceStatus.textContent = error.message;
    } finally {
      extractButton.disabled = false;
    }
  });

  catchForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (isTuluVoiceOnly()) {
      if (!listingAudio || listingAudio.size === 0) {
        voiceStatus.textContent = 'Record or choose a Tulu audio clip first, then preview it.';
        return;
      }
      if (listingAudio.size > 10 * 1024 * 1024) {
        voiceStatus.textContent = 'The recording exceeds the backend 10 MiB limit.';
        return;
      }
      const extension = listingAudio.type.includes('ogg') ? 'ogg'
        : listingAudio.type.includes('mp4') ? 'm4a'
          : listingAudio.type.includes('wav') ? 'wav'
            : listingAudio.type.includes('mpeg') ? 'mp3' : 'webm';
      const audioForm = new FormData();
      audioForm.append('audio', listingAudio, `tulu-catch.${extension}`);
      const submitButton = catchForm.querySelector('[data-listing-submit]');
      submitButton.disabled = true;
      catchResult.textContent = 'Publishing the Tulu voice-only catch...';
      try {
        const created = await requestApi('/api/fish/voice-only', { method: 'POST', body: audioForm });
        const dashboardUrl = new URL('fisher-dashboard.html', window.location.href);
        dashboardUrl.searchParams.set('published', created.fish.fish_id);
        dashboardUrl.searchParams.set('voice_only', 'tulu');
        const photo = catchForm.querySelector('[data-photo-input]').files[0];
        if (photo) {
          try {
            const photoForm = new FormData();
            photoForm.append('image', photo);
            await requestApi(`/api/fish/${created.fish.fish_id}/image`, { method: 'POST', body: photoForm });
          } catch {
            dashboardUrl.searchParams.set('photo', 'failed');
          }
        }
        window.location.assign(dashboardUrl.href);
      } catch (error) {
        catchResult.textContent = error.message;
        submitButton.disabled = false;
      }
      return;
    }
    const fishName = fishType.value === 'other' ? otherName.value.trim() : fishType.value;
    const submitButton = catchForm.querySelector('button[type="submit"]');
    submitButton.disabled = true;
    catchResult.textContent = 'Saving the reviewed listing...';
    try {
      const created = await requestApi('/api/fish', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          fish_name: fishName,
          description: catchForm.querySelector('#fish-description').value,
          quantity: Number(catchForm.querySelector('#quantity').value),
          price: Number(catchForm.querySelector('#price').value),
          catch_period: catchForm.querySelector('#catch-period').value || null,
          pickup_location: catchForm.querySelector('#pickup-location').value,
          catch_date: catchDate.value || null,
          availability_time: readyTime.value || null
        })
      });
      const photo = catchForm.querySelector('[data-photo-input]').files[0];
      let photoFailed = false;
      if (photo) {
        try {
          const photoForm = new FormData();
          photoForm.append('image', photo);
          await requestApi(`/api/fish/${created.fish.fish_id}/image`, { method: 'POST', body: photoForm });
        } catch (error) {
          // The listing itself is already saved; do not encourage a duplicate submission.
          photoFailed = true;
          catchResult.textContent = `Listing saved. Photo upload failed: ${error.message}`;
        }
      }
      const dashboardUrl = new URL('fisher-dashboard.html', window.location.href);
      dashboardUrl.searchParams.set('published', created.fish.fish_id);
      if (photoFailed) dashboardUrl.searchParams.set('photo', 'failed');
      window.location.assign(dashboardUrl.href);
    } catch (error) {
      catchResult.textContent = error.message;
    } finally {
      submitButton.disabled = false;
    }
  });
  updateListingVoiceMode();
}

const marketplaceGrid = document.querySelector('[data-marketplace-listings]');
if (marketplaceGrid) {
  const fishSearch = document.querySelector('[data-fish-search]');
  const fishSort = document.querySelector('[data-fish-sort]');
  const marketplaceStatus = document.querySelector('[data-marketplace-status]');
  const orderStatus = document.querySelector('[data-marketplace-order-status]');
  const searchEmpty = document.querySelector('[data-search-empty]');
  let marketplaceFish = [];

  const renderMarketplaceCard = (fish) => {
    const card = document.createElement('article');
    card.className = 'fish-card';
    card.dataset.fishCard = '';
    card.dataset.search = [fish.fish_name, fish.fisherman_name, fish.pickup_location, fish.description]
      .filter(Boolean).join(' ').toLowerCase();

    const photo = document.createElement('div');
    photo.className = 'fish-photo photo-mixed';
    if (fish.image_path) {
      const image = document.createElement('img');
      image.className = 'marketplace-fish-image';
      image.src = `${apiBaseUrl}/api/fish/${fish.fish_id}/image`;
      image.alt = `${fish.fish_name} catch`;
      photo.append(image);
    } else {
      const placeholder = document.createElement('span');
      placeholder.className = 'marketplace-photo-placeholder';
      placeholder.textContent = fish.voice_only ? 'Tulu voice catch' : 'Photo not added';
      photo.append(placeholder);
    }
    const badge = document.createElement('span');
    badge.className = 'fresh-badge';
    badge.textContent = 'Available';
    photo.append(badge);

    const body = document.createElement('div');
    body.className = 'fish-card-body';
    const titleRow = document.createElement('div');
    titleRow.className = 'fish-title-row';
    const details = document.createElement('div');
    const title = document.createElement('h2');
    title.textContent = fish.fish_name;
    const seller = document.createElement('p');
    seller.textContent = `${fish.fisherman_name || 'Local fisher'}${fish.pickup_location ? ` · ${fish.pickup_location}` : ''}`;
    details.append(title, seller);
    const price = document.createElement('span');
    price.className = 'fish-price';
    price.textContent = `₹${Number(fish.price).toLocaleString('en-IN')}`;
    const perKg = document.createElement('small');
    perKg.textContent = ' / kg';
    price.append(perKg);
    if (fish.voice_only) price.textContent = 'Voice only';
    titleRow.append(details, price);
    body.append(titleRow);

    const meta = document.createElement('div');
    meta.className = 'fish-meta';
    const quantity = document.createElement('span');
    quantity.textContent = fish.voice_only ? 'Tulu audio only' : `${fish.quantity} kg available`;
    const timing = document.createElement('span');
    const timingParts = [];
    if (fish.catch_period) timingParts.push(`Caught ${fish.catch_period}`);
    if (fish.availability_time) timingParts.push(`Ready ${fish.availability_time}`);
    timing.textContent = timingParts.join(' · ') || 'Ready to sell';
    meta.append(quantity, timing);
    body.append(meta);
    if (fish.voice_only && fish.voice_audio_url) {
      const voicePlayer = document.createElement('audio');
      voicePlayer.controls = true;
      voicePlayer.preload = 'none';
      voicePlayer.src = new URL(fish.voice_audio_url, apiBaseUrl || window.location.href).href;
      voicePlayer.setAttribute('aria-label', 'Tulu catch voice recording');
      body.append(voicePlayer);
      const voiceNote = document.createElement('p');
      voiceNote.className = 'marketplace-fish-description';
      voiceNote.textContent = 'Listen to the fisher’s Tulu recording for catch details. This voice-only listing cannot be ordered through the quantity form.';
      body.append(voiceNote);
      const contactLink = document.createElement('a');
      const contactUrl = new URL('messages.html', window.location.href);
      contactUrl.searchParams.set('recipient_id', fish.fisherman_id);
      contactLink.href = contactUrl.href;
      contactLink.className = 'outline-button';
      contactLink.textContent = 'Message the fisher';
      body.append(contactLink);
    }
    if (fish.description) {
      const description = document.createElement('p');
      description.className = 'marketplace-fish-description';
      description.textContent = fish.description;
      body.append(description);
    }

    if (fish.voice_only) {
      card.append(photo, body);
      return card;
    }

    const orderForm = document.createElement('form');
    orderForm.className = 'marketplace-order-form';
    const quantityLabel = document.createElement('label');
    quantityLabel.textContent = 'Order quantity (kg)';
    const quantityInput = document.createElement('input');
    quantityInput.type = 'number';
    quantityInput.name = 'quantity';
    quantityInput.min = '0.1';
    quantityInput.step = '0.1';
    quantityInput.max = String(fish.quantity);
    quantityInput.value = String(Math.min(1, Number(fish.quantity)));
    quantityInput.required = true;
    quantityLabel.append(quantityInput);
    const orderButton = document.createElement('button');
    orderButton.type = 'submit';
    orderButton.className = 'button button-primary marketplace-order-button';
    orderButton.textContent = 'Order this fish';
    const formStatus = document.createElement('p');
    formStatus.className = 'marketplace-order-result';
    formStatus.setAttribute('aria-live', 'polite');
    orderForm.append(quantityLabel, orderButton, formStatus);
    orderForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const requestedQuantity = Number(quantityInput.value);
      orderButton.disabled = true;
      formStatus.textContent = 'Placing your order...';
      try {
        const result = await requestApi('/api/orders', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ items: [{ fish_id: fish.fish_id, quantity: requestedQuantity }] })
        });
        const order = result.order;
        const ordersLink = document.createElement('a');
        ordersLink.href = 'customer-orders.html';
        ordersLink.textContent = 'View my orders';
        const messageLink = document.createElement('a');
        messageLink.href = new URL('messages.html', window.location.href).href;
        const messageUrl = new URL(messageLink.href);
        messageUrl.searchParams.set('recipient_id', fish.fisherman_id);
        messageUrl.searchParams.set('order_id', order.order_id);
        messageLink.href = messageUrl.href;
        messageLink.textContent = 'Message the fisher';
        orderStatus.replaceChildren(
          document.createTextNode(`Order #${order.order_id} placed. Total: ₹${Number(order.total_amount).toLocaleString('en-IN')}. `),
          ordersLink,
          messageLink
        );
        if (window.refreshMarketplaceNavigation) window.refreshMarketplaceNavigation();
        fish.quantity = Math.max(0, Number((Number(fish.quantity) - requestedQuantity).toFixed(2)));
        if (fish.quantity === 0) {
          marketplaceFish = marketplaceFish.filter((listing) => listing.fish_id !== fish.fish_id);
        }
        renderMarketplace();
      } catch (error) {
        formStatus.textContent = error.message;
        orderButton.disabled = false;
      }
    });
    body.append(orderForm);
    card.append(photo, body);
    return card;
  };

  const renderMarketplace = () => {
    const query = fishSearch.value.trim().toLowerCase();
    const sorted = [...marketplaceFish];
    if (fishSort.value === 'price-low') sorted.sort((a, b) => Number(a.price) - Number(b.price));
    if (fishSort.value === 'price-high') sorted.sort((a, b) => Number(b.price) - Number(a.price));
    const matching = sorted.filter((fish) => [fish.fish_name, fish.fisherman_name, fish.pickup_location, fish.description]
      .filter(Boolean).join(' ').toLowerCase().includes(query));
    marketplaceGrid.replaceChildren(...matching.map(renderMarketplaceCard));
    marketplaceStatus.hidden = marketplaceFish.length > 0;
    marketplaceStatus.textContent = 'No fish catch is available right now. Check again after local fishers publish their listings.';
    searchEmpty.hidden = !query || matching.length > 0 || marketplaceFish.length === 0;
  };

  fishSearch.addEventListener('input', renderMarketplace);
  fishSort.addEventListener('change', renderMarketplace);
  requestApi('/api/fish')
    .then((result) => {
      marketplaceFish = result.fish || [];
      renderMarketplace();
    })
    .catch((error) => {
      marketplaceStatus.hidden = false;
      marketplaceStatus.textContent = `Could not load available fish: ${error.message}`;
      searchEmpty.hidden = true;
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

const chatStatus = document.querySelector('[data-chat-status]');
let currentUserId;
async function loadConversation() {
  const recipientId = getRecipientId();
  if (!recipientId) throw new Error('Enter the other person’s account ID.');
  const profile = await requestApi('/api/users/profile');
  currentUserId = profile.user.user_id;
  const result = await requestApi(`/api/messages?with_user=${recipientId}`);
  const thread = document.querySelector('[data-chat-thread]');
  thread.replaceChildren();
  if (result.messages.length === 0) {
    const empty = document.createElement('p');
    empty.className = 'demo-note';
    empty.dataset.chatEmpty = '';
    empty.textContent = 'No messages yet. Send the first one below.';
    thread.append(empty);
  } else {
    result.messages.forEach((message) => appendConversationMessage(message, currentUserId));
  }
}
window.loadMarketplaceConversation = loadConversation;

const conversationList = document.querySelector('[data-conversation-list]');
const conversationListStatus = document.querySelector('[data-conversation-list-status]');
async function loadConversationList({ quiet = false } = {}) {
  if (!conversationList) return;
  if (!quiet) conversationListStatus.textContent = 'Refreshing messages...';
  try {
    const result = await requestApi('/api/messages/conversations');
    conversationList.replaceChildren();
    (result.conversations || []).forEach((conversation) => {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'conversation-list-item';
      const name = document.createElement('strong');
      name.textContent = conversation.peer_name || `Account ${conversation.peer_id}`;
      const preview = document.createElement('span');
      preview.textContent = conversation.last_message?.translated_text
        || conversation.last_message?.message_text
        || (conversation.last_message?.message_type === 'audio' ? 'Voice message' : 'Message');
      const account = document.createElement('small');
      account.textContent = `Account ID ${conversation.peer_id}`;
      item.append(name, preview, account);
      item.addEventListener('click', () => {
        document.querySelector('[data-recipient-id]').value = String(conversation.peer_id);
        loadConversationButton.click();
      });
      conversationList.append(item);
    });
    conversationListStatus.textContent = result.conversations?.length
      ? `${result.conversations.length} conversation${result.conversations.length === 1 ? '' : 's'}.`
      : 'No messages yet. Customer messages will appear here.';
  } catch (error) {
    conversationListStatus.textContent = error.message;
  }
}
window.refreshMarketplaceConversations = loadConversationList;
loadConversationList();
if (conversationList) window.setInterval(() => loadConversationList({ quiet: true }), 15000);

const loadConversationButton = document.querySelector('[data-load-conversation]');
if (loadConversationButton) {
  loadConversationButton.addEventListener('click', async () => {
    chatStatus.textContent = 'Loading conversation...';
    try {
      await loadConversation();
      chatStatus.textContent = 'Conversation loaded.';
    } catch (error) {
      chatStatus.textContent = error.message;
    }
  });

  const messageParams = new URLSearchParams(window.location.search);
  const initialRecipientId = Number(messageParams.get('recipient_id'));
  if (Number.isInteger(initialRecipientId) && initialRecipientId > 0) {
    document.querySelector('[data-recipient-id]').value = String(initialRecipientId);
    loadConversationButton.click();
  }
}

const refreshConversationsButton = document.querySelector('[data-refresh-conversations]');
if (refreshConversationsButton) {
  refreshConversationsButton.addEventListener('click', loadConversationList);
}

const chatForm = document.querySelector('[data-chat-form]');
if (chatForm) {
  chatForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const input = chatForm.querySelector('[data-chat-input]');
    const sourceLanguage = chatForm.querySelector('[data-chat-language]').value;
    const targetLanguage = sourceLanguage === 'kn' ? 'en' : 'kn';
    const recipientId = getRecipientId();
    if (!recipientId) {
      chatStatus.textContent = 'Enter the other person’s account ID first.';
      return;
    }
    const submitButton = chatForm.querySelector('button[type="submit"]');
    submitButton.disabled = true;
    chatStatus.textContent = 'Translating and sending your message...';
    try {
      const result = await requestApi('/api/messages/translated-text', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          receiver_id: recipientId,
          order_id: getCurrentOrderId(),
          message_text: input.value,
          source_language: sourceLanguage,
          target_language: targetLanguage
        })
      });
      appendConversationMessage(result.message, result.message.sender_id);
      input.value = '';
      chatStatus.textContent = 'Translated message sent.';
      loadConversationList();
    } catch (error) {
      chatStatus.textContent = error.message;
    } finally {
      submitButton.disabled = false;
    }
  });
}

const voiceRecordButton = document.querySelector('[data-voice-record]');
if (voiceRecordButton) {
  const stopButton = document.querySelector('[data-voice-stop]');
  const sendButton = document.querySelector('[data-voice-send]');
  const clearButton = document.querySelector('[data-voice-clear]');
  const fileInput = document.querySelector('[data-voice-file]');
  const preview = document.querySelector('[data-voice-preview]');
  const status = document.querySelector('[data-voice-status]');
  const resultPanel = document.querySelector('[data-voice-result]');
  let recorder;
  let microphone;
  let chunks = [];
  let recording;
  let objectUrl;

  const showRecording = (blob) => {
    recording = blob;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = URL.createObjectURL(blob);
    preview.src = objectUrl;
    preview.hidden = false;
    sendButton.disabled = false;
    clearButton.disabled = false;
    status.textContent = 'Recording ready. Preview it before sending.';
  };

  voiceRecordButton.addEventListener('click', async () => {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      status.textContent = 'This browser cannot record audio. Choose an audio file instead.';
      return;
    }
    try {
      microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus']
        .find((type) => MediaRecorder.isTypeSupported(type));
      recorder = mimeType ? new MediaRecorder(microphone, { mimeType }) : new MediaRecorder(microphone);
      recorder.addEventListener('dataavailable', (event) => { if (event.data.size) chunks.push(event.data); });
      recorder.addEventListener('stop', () => {
        microphone.getTracks().forEach((track) => track.stop());
        microphone = undefined;
        voiceRecordButton.disabled = false;
        stopButton.disabled = true;
        voiceRecordButton.textContent = 'Record again';
        showRecording(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }));
      }, { once: true });
      recorder.start();
      voiceRecordButton.disabled = true;
      stopButton.disabled = false;
      status.textContent = 'Recording... speak in Kannada or English, then press Stop.';
    } catch (error) {
      microphone?.getTracks().forEach((track) => track.stop());
      microphone = undefined;
      status.textContent = `Could not start recording: ${error.message}`;
    }
  });

  stopButton.addEventListener('click', () => {
    if (recorder?.state === 'recording') recorder.stop();
  });
  fileInput.addEventListener('change', () => {
    const [file] = fileInput.files;
    if (file) showRecording(file);
  });
  clearButton.addEventListener('click', () => {
    preview.pause();
    preview.removeAttribute('src');
    preview.hidden = true;
    fileInput.value = '';
    recording = undefined;
    sendButton.disabled = true;
    clearButton.disabled = true;
    resultPanel.hidden = true;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = undefined;
    status.textContent = 'Recording cleared.';
  });
  sendButton.addEventListener('click', async () => {
    const recipientId = getRecipientId();
    if (!recipientId) {
      status.textContent = 'Enter the other person’s account ID first.';
      return;
    }
    if (!recording || recording.size === 0) {
      status.textContent = 'Record or choose audio first.';
      return;
    }
    if (recording.size > 10 * 1024 * 1024) {
      status.textContent = 'The recording exceeds the 10 MiB backend limit.';
      return;
    }
    const extension = recording.type.includes('ogg') ? 'ogg'
      : recording.type.includes('mp4') ? 'm4a'
        : recording.type.includes('wav') ? 'wav' : 'webm';
    const formData = new FormData();
    formData.append('receiver_id', String(recipientId));
    if (getCurrentOrderId()) formData.append('order_id', String(getCurrentOrderId()));
    formData.append('language', document.querySelector('[data-voice-language]').value);
    formData.append('audio', recording, `voice-message.${extension}`);
    sendButton.disabled = true;
    status.textContent = 'Transcribing, translating, and generating speech...';
    try {
      const result = await requestApi('/api/messages/translated-audio', { method: 'POST', body: formData });
      const message = result.message;
      document.querySelector('[data-original-transcript]').textContent = message.original_transcript || message.message_text;
      document.querySelector('[data-translated-text]').textContent = message.translated_text;
      const originalAudio = document.querySelector('[data-original-audio]');
      const translatedAudio = document.querySelector('[data-translated-audio]');
      [originalAudio, translatedAudio].forEach((audio) => { audio.crossOrigin = 'use-credentials'; });
      originalAudio.src = audioUrl(message.audio_url);
      translatedAudio.src = audioUrl(message.translated_audio_url);
      resultPanel.hidden = false;
      appendConversationMessage(message, message.sender_id);
      status.textContent = 'Voice message translated and saved to the conversation.';
      loadConversationList();
    } catch (error) {
      sendButton.disabled = false;
      status.textContent = error.message;
    }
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
    tuluStatus.textContent = 'Audio is ready. Preview it before sending.';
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
  sendButton.addEventListener('click', async () => {
    const recipientId = getRecipientId();
    const file = fileInput.files[0] || new File(chunks, 'tulu-message.webm', { type: recorder?.mimeType || 'audio/webm' });
    if (!recipientId) {
      tuluStatus.textContent = 'Enter the other person’s account ID first.';
      return;
    }
    const extension = file.type.includes('ogg') ? 'ogg'
      : file.type.includes('mp4') ? 'm4a'
        : file.type.includes('wav') ? 'wav' : 'webm';
    const formData = new FormData();
    formData.append('receiver_id', String(recipientId));
    if (getCurrentOrderId()) formData.append('order_id', String(getCurrentOrderId()));
    formData.append('message_type', 'audio');
    formData.append('audio', file, `tulu-message.${extension}`);
    sendButton.disabled = true;
    tuluStatus.textContent = 'Uploading Tulu audio...';
    try {
      const result = await requestApi('/api/messages/audio', { method: 'POST', body: formData });
      tuluStatus.textContent = `Tulu audio message ${result.message.message_id} sent.`;
      loadConversationList();
      if (window.loadMarketplaceConversation) {
        window.loadMarketplaceConversation().catch(() => {});
      }
    } catch (error) {
      tuluStatus.textContent = error.message;
      sendButton.disabled = false;
    }
  });
}
