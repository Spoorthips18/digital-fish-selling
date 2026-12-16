const ordersApiBase = window.SEA_BASKET_CONFIG?.API_BASE_URL || '';
const customerOrdersContainer = document.querySelector('[data-customer-orders]');
const customerOrdersStatus = document.querySelector('[data-customer-orders-status]');

function appendOrderText(parent, tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = value;
  parent.append(element);
  return element;
}

function customerStatus(orderStatus) {
  return ({ confirmed: 'Accepted', cancelled: 'Cancelled' })[orderStatus] || orderStatus || 'Pending';
}

function formatOrderDate(value) {
  if (!value) return 'Date unavailable';
  const parsed = new Date(`${String(value).replace(' ', 'T')}Z`);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function customerOrderCard(order) {
  const card = document.createElement('article');
  card.className = 'customer-order-card';
  card.id = `order-${order.order_id}`;
  const header = document.createElement('div');
  header.className = 'customer-order-heading';
  appendOrderText(header, 'h2', '', `Order #${order.order_id}`);
  appendOrderText(header, 'span', `order-status-badge status-${order.order_status}`, customerStatus(order.order_status));
  card.append(header);
  appendOrderText(card, 'p', 'order-date', `Placed: ${formatOrderDate(order.created_at)}`);

  const lines = document.createElement('div');
  lines.className = 'customer-order-items';
  (order.items || []).forEach((item) => {
    const row = document.createElement('div');
    row.className = 'portal-order-item';
    if (item.image_path) {
      const image = document.createElement('img');
      image.src = `${ordersApiBase}/api/fish/${item.fish_id}/image`;
      image.alt = `${item.fish_name} catch`;
      image.className = 'portal-order-photo';
      row.append(image);
    }
    const details = document.createElement('div');
    appendOrderText(details, 'strong', '', item.fish_name);
    appendOrderText(details, 'p', '', `${item.quantity} kg at ₹${Number(item.price).toLocaleString('en-IN')} per kg`);
    appendOrderText(details, 'p', 'customer-order-fisher', `Fisher: ${item.fisherman_name || 'Local fisher'}${item.pickup_location ? ` · Pickup: ${item.pickup_location}` : ''}`);
    row.append(details);
    lines.append(row);
  });
  card.append(lines);
  appendOrderText(card, 'p', 'customer-order-total', `Total: ₹${Number(order.total_amount).toLocaleString('en-IN')}`);

  const fisher = order.items?.[0];
  if (fisher?.fisherman_id) {
    const messageUrl = new URL('messages.html', window.location.href);
    messageUrl.searchParams.set('recipient_id', fisher.fisherman_id);
    messageUrl.searchParams.set('order_id', order.order_id);
    const link = document.createElement('a');
    link.href = messageUrl.href;
    link.className = 'button button-primary order-message-link';
    link.textContent = 'Message Fisherman';
    card.append(link);
  }
  return card;
}

async function loadCustomerOrders({ quiet = false } = {}) {
  if (!quiet) customerOrdersStatus.textContent = 'Loading your orders...';
  try {
    const response = await fetch(`${ordersApiBase}/api/orders`, { credentials: 'include' });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || `Could not load orders (${response.status}).`);
    const orders = result.orders || [];
    customerOrdersContainer.replaceChildren(...orders.map(customerOrderCard));
    const requestedOrder = new URLSearchParams(window.location.search).get('order_id');
    if (requestedOrder) document.getElementById(`order-${requestedOrder}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    customerOrdersStatus.textContent = orders.length
      ? `${orders.length} ${orders.length === 1 ? 'order' : 'orders'} found.`
      : 'You have not placed any orders yet. Browse available fish to place your first order.';
  } catch (error) {
    customerOrdersStatus.textContent = error.message;
  }
}

document.querySelector('[data-refresh-customer-orders]').addEventListener('click', loadCustomerOrders);
loadCustomerOrders();
window.setInterval(() => loadCustomerOrders({ quiet: true }), 15000);
