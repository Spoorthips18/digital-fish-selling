const fisherOrdersApi = window.SEA_BASKET_CONFIG?.API_BASE_URL || '';
const fisherOrdersList = document.querySelector('[data-fisher-orders]');
const fisherOrdersStatus = document.querySelector('[data-fisher-orders-status]');
const fisherOrdersEmpty = document.querySelector('[data-fisher-orders-empty]');
let receivedOrders = [];

function orderText(parent, tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = text;
  parent.append(element);
  return element;
}

function statusLabel(status) {
  return ({ confirmed: 'Accepted', cancelled: 'Cancelled' })[status] || status || 'Pending';
}

function orderDate(value) {
  if (!value) return 'Date unavailable';
  const parsed = new Date(`${String(value).replace(' ', 'T')}Z`);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function renderReceivedOrder(order) {
  const card = document.createElement('article');
  card.className = 'fisher-order-card';
  card.id = `order-${order.order_id}`;
  const heading = document.createElement('div');
  heading.className = 'fisher-order-heading';
  orderText(heading, 'h2', '', `Order #${order.order_id}`);
  const status = orderText(heading, 'span', `order-status-badge status-${order.order_status}`, statusLabel(order.order_status));
  status.dataset.orderStatus = '';
  card.append(heading);
  orderText(card, 'p', 'fisher-order-customer', `Customer: ${order.customer_name} · Account ${order.customer_id}`);
  orderText(card, 'p', 'order-date', `Placed: ${orderDate(order.created_at)}`);

  const items = document.createElement('div');
  items.className = 'portal-order-items';
  (order.items || []).forEach((item) => {
    const row = document.createElement('div');
    row.className = 'portal-order-item';
    if (item.image_path) {
      const image = document.createElement('img');
      image.src = `${fisherOrdersApi}/api/fish/${item.fish_id}/image`;
      image.alt = `${item.fish_name} catch`;
      image.className = 'portal-order-photo';
      row.append(image);
    }
    const details = document.createElement('div');
    orderText(details, 'strong', '', item.fish_name);
    orderText(details, 'p', '', `${item.quantity} kg · ₹${Number(item.price).toLocaleString('en-IN')} per kg`);
    row.append(details);
    items.append(row);
  });
  card.append(items);
  orderText(card, 'p', 'fisher-order-total', `Total: ₹${Number(order.total_amount).toLocaleString('en-IN')}`);

  const actions = document.createElement('div');
  actions.className = 'order-actions';
  if (order.order_status === 'pending') {
    actions.append(makeStatusButton(order, 'Accept order', 'confirmed'), makeStatusButton(order, 'Reject order', 'rejected', 'button-secondary'));
  } else if (order.order_status === 'confirmed') {
    actions.append(makeStatusButton(order, 'Mark completed', 'completed'));
  }
  const messageUrl = new URL('messages.html', window.location.href);
  messageUrl.searchParams.set('recipient_id', order.customer_id);
  messageUrl.searchParams.set('order_id', order.order_id);
  const message = document.createElement('a');
  message.href = messageUrl.href;
  message.className = 'button button-primary order-message-link';
  message.textContent = 'Message customer';
  actions.append(message);
  card.append(actions);
  return card;
}

function makeStatusButton(order, label, nextStatus, extraClass = '') {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = `button button-primary order-status-action ${extraClass}`.trim();
  button.textContent = label;
  button.addEventListener('click', async () => {
    const prompt = nextStatus === 'confirmed'
      ? `Accept order #${order.order_id}?`
      : nextStatus === 'rejected'
        ? `Reject order #${order.order_id}? The quantity will be returned to your available catch.`
        : `Mark order #${order.order_id} as completed?`;
    if (!window.confirm(prompt)) return;
    const orderCard = button.closest('.fisher-order-card');
    orderCard.querySelectorAll('button').forEach((actionButton) => { actionButton.disabled = true; });
    fisherOrdersStatus.textContent = `Updating order #${order.order_id}...`;
    try {
      const response = await fetch(`${fisherOrdersApi}/api/orders/${order.order_id}/status`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ order_status: nextStatus })
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || `Could not update order (${response.status}).`);
      order.order_status = result.order.order_status;
      renderReceivedOrders();
      fisherOrdersStatus.textContent = `Order #${order.order_id} updated to ${statusLabel(order.order_status)}.`;
    } catch (error) {
      fisherOrdersStatus.textContent = error.message;
      orderCard.querySelectorAll('button').forEach((actionButton) => { actionButton.disabled = false; });
    }
  });
  return button;
}

function renderReceivedOrders() {
  fisherOrdersList.replaceChildren(...receivedOrders.map(renderReceivedOrder));
  fisherOrdersEmpty.hidden = receivedOrders.length > 0;
}

async function loadReceivedOrders() {
  fisherOrdersStatus.textContent = 'Loading orders...';
  try {
    const response = await fetch(`${fisherOrdersApi}/api/orders`, { credentials: 'include' });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || `Could not load orders (${response.status}).`);
    receivedOrders = result.orders || [];
    renderReceivedOrders();
    const requestedOrder = new URLSearchParams(window.location.search).get('order_id');
    if (requestedOrder) document.getElementById(`order-${requestedOrder}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    fisherOrdersStatus.textContent = receivedOrders.length
      ? `${receivedOrders.length} ${receivedOrders.length === 1 ? 'order' : 'orders'} received.`
      : 'No orders received yet.';
  } catch (error) {
    fisherOrdersStatus.textContent = error.message;
  }
}

document.querySelector('[data-refresh-fisher-orders]').addEventListener('click', loadReceivedOrders);
loadReceivedOrders();
