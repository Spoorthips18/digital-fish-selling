const apiBaseUrl = window.SEA_BASKET_CONFIG?.API_BASE_URL || '';

async function getApi(path) {
  const response = await fetch(`${apiBaseUrl}${path}`, { credentials: 'include' });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) throw new Error('Please sign in with your fisherman account to view this dashboard.');
    throw new Error(data.error || `Could not load dashboard data (${response.status}).`);
  }
  return data;
}

function addText(parent, tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = text;
  parent.append(element);
  return element;
}

function formatMoney(value) {
  return `₹${Number(value).toLocaleString('en-IN')} per kg`;
}

function orderStatusText(status) {
  return ({ confirmed: 'Accepted', cancelled: 'Cancelled' })[status] || status || 'Pending';
}

function wasCreatedToday(value) {
  if (!value) return false;
  // SQLite stores timestamps in UTC without a timezone suffix.
  const timestamp = new Date(`${String(value).replace(' ', 'T')}Z`);
  if (Number.isNaN(timestamp.getTime())) return false;
  const today = new Date();
  return timestamp.getFullYear() === today.getFullYear()
    && timestamp.getMonth() === today.getMonth()
    && timestamp.getDate() === today.getDate();
}

function renderListing(fish) {
  const card = document.createElement('article');
  card.className = 'fisher-listing-card';
  if (fish.image_path) {
    const image = document.createElement('img');
    image.className = 'fisher-listing-photo';
    image.src = `${apiBaseUrl}/api/fish/${fish.fish_id}/image`;
    image.alt = `${fish.fish_name} catch`;
    card.append(image);
  }
  const content = document.createElement('div');
  content.className = 'fisher-listing-content';
  if (fish.voice_only) {
    if (fish.image_path) {
      const image = document.createElement('img');
      image.className = 'fisher-listing-photo';
      image.src = `${apiBaseUrl}/api/fish/${fish.fish_id}/image`;
      image.alt = 'Photo of your Tulu voice catch';
      card.append(image);
    }
    addText(content, 'h3', '', 'Tulu voice catch');
    const audio = document.createElement('audio');
    audio.controls = true;
    audio.preload = 'none';
    audio.src = new URL(fish.voice_audio_url, apiBaseUrl || window.location.href).href;
    audio.setAttribute('aria-label', 'Your Tulu catch recording');
    content.append(audio);
    addText(content, 'span', 'listing-badge listing-available', 'voice only');
    card.append(content);
    return card;
  }
  addText(content, 'h3', '', fish.fish_name || 'Fish listing');
  addText(content, 'p', 'fisher-listing-price', formatMoney(fish.price));
  addText(content, 'p', '', `${fish.quantity} kg available`);
  if (fish.catch_period) addText(content, 'p', '', `Caught: ${fish.catch_period}`);
  if (fish.availability_time) addText(content, 'p', '', `Ready from: ${fish.availability_time}`);
  if (fish.pickup_location) addText(content, 'p', '', `Pickup: ${fish.pickup_location}`);
  const status = (fish.status || 'available').replaceAll('_', ' ');
  addText(content, 'span', `listing-badge listing-${status}`, status);
  card.append(content);
  return card;
}

function renderFisherOrder(order) {
  const card = document.createElement('article');
  card.className = 'fisher-order-card';
  const heading = document.createElement('div');
  heading.className = 'fisher-order-heading';
  addText(heading, 'h3', '', `Order #${order.order_id}`);
  addText(heading, 'span', `order-status-badge status-${order.order_status}`, orderStatusText(order.order_status));
  card.append(heading);
  addText(card, 'p', 'fisher-order-customer', `Customer: ${order.customer_name || 'Marketplace customer'} (account ${order.customer_id})`);
  (order.items || []).forEach((item) => {
    addText(card, 'p', 'fisher-order-item', `${item.fish_name}: ${item.quantity} kg × ${formatMoney(item.price)}`);
  });
  addText(card, 'p', 'fisher-order-total', `Order total: ₹${Number(order.total_amount).toLocaleString('en-IN')}`);
  const messageLink = document.createElement('a');
  const messageUrl = new URL('messages.html', window.location.href);
  messageUrl.searchParams.set('recipient_id', order.customer_id);
  messageUrl.searchParams.set('order_id', order.order_id);
  messageLink.href = messageUrl.href;
  messageLink.className = 'button button-primary order-message-link';
  messageLink.textContent = 'Message or send a voice message';
  card.append(messageLink);
  return card;
}

async function loadFisherDashboard() {
  const dashboardStatus = document.querySelector('[data-dashboard-status]');
  const listingStatus = document.querySelector('[data-listing-status]');
  const orderStatus = document.querySelector('[data-fisher-order-status]');
  try {
    const [profileData, fishData, orderData] = await Promise.all([
      getApi('/api/users/profile'),
      getApi('/api/fish?mine=true'),
      getApi('/api/orders')
    ]);
    const user = profileData.user;
    if (user.role !== 'fisherman') {
      window.location.replace('customer-dashboard.html');
      return;
    }
    const name = user.name || 'Fisher';
    document.querySelector('[data-fisher-heading]').textContent = `${name}.`;
    document.querySelector('[data-fisher-name]').textContent = name;
    document.querySelector('[data-fisher-initial]').textContent = name.charAt(0).toUpperCase();

    const listings = fishData.fish || [];
    const orders = orderData.orders || [];
    document.querySelector('[data-active-listings]').textContent = listings.filter((fish) => fish.status === 'available').length;
    document.querySelector('[data-todays-catch]').textContent = listings.filter((fish) => wasCreatedToday(fish.created_at)).length;
    document.querySelector('[data-orders-received]').textContent = orders.length;
    document.querySelector('[data-listing-count]').textContent = `${listings.length} ${listings.length === 1 ? 'listing' : 'listings'}`;

    const list = document.querySelector('[data-fish-list]');
    list.replaceChildren(...listings.map(renderListing));
    document.querySelector('[data-empty-listings]').hidden = listings.length > 0;

    const orderList = document.querySelector('[data-fisher-orders]');
    orderList.replaceChildren(...orders.map(renderFisherOrder));
    document.querySelector('[data-fisher-order-count]').textContent = `${orders.length} ${orders.length === 1 ? 'order' : 'orders'}`;
    document.querySelector('[data-fisher-orders-empty]').hidden = orders.length > 0;

    const params = new URLSearchParams(window.location.search);
    const published = params.get('published');
    if (published) {
      dashboardStatus.textContent = `Listing ${published} is published and shown below.`;
      if (params.get('photo') === 'failed') {
        dashboardStatus.textContent += ' The listing was saved, but its photo did not upload. You can add a photo later.';
      }
    }
  } catch (error) {
    dashboardStatus.textContent = error.message;
    listingStatus.textContent = 'Listings could not be loaded.';
    orderStatus.textContent = 'Orders could not be loaded.';
  }
}

loadFisherDashboard();
