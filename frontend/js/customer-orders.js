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

function customerOrderCard(order) {
  const card = document.createElement('article');
  card.className = 'customer-order-card';
  const header = document.createElement('div');
  header.className = 'customer-order-heading';
  appendOrderText(header, 'h2', '', `Order #${order.order_id}`);
  appendOrderText(header, 'span', 'order-status-badge', (order.order_status || 'pending').replaceAll('_', ' '));
  card.append(header);

  const lines = document.createElement('div');
  lines.className = 'customer-order-items';
  (order.items || []).forEach((item) => {
    appendOrderText(lines, 'p', '', `${item.fish_name} — ${item.quantity} kg at ₹${Number(item.price).toLocaleString('en-IN')} per kg`);
    appendOrderText(lines, 'p', 'customer-order-fisher', `Fisher: ${item.fisherman_name || 'Local fisher'}${item.pickup_location ? ` · Pickup: ${item.pickup_location}` : ''}`);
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
    link.textContent = 'Message or send a voice message';
    card.append(link);
  }
  return card;
}

async function loadCustomerOrders() {
  try {
    const response = await fetch(`${ordersApiBase}/api/orders`, { credentials: 'include' });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || `Could not load orders (${response.status}).`);
    const orders = result.orders || [];
    customerOrdersContainer.replaceChildren(...orders.map(customerOrderCard));
    customerOrdersStatus.textContent = orders.length
      ? `${orders.length} ${orders.length === 1 ? 'order' : 'orders'} found.`
      : 'You have not placed any orders yet.';
  } catch (error) {
    customerOrdersStatus.textContent = error.message;
  }
}

loadCustomerOrders();
