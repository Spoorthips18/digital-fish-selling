(() => {
  const apiBase = window.SEA_BASKET_CONFIG?.API_BASE_URL || '';
  const header = document.querySelector('.site-header');
  if (!header) return;

  const root = document.createElement('div');
  root.className = 'notification-root';
  root.innerHTML = `
    <button class="notification-bell" type="button" aria-label="Notifications" aria-expanded="false" aria-controls="notification-panel">
      <span aria-hidden="true">🔔</span><span class="notification-badge" hidden></span>
    </button>
    <section class="notification-panel" id="notification-panel" aria-label="Notifications" hidden>
      <div class="notification-panel-head"><h2>Notifications</h2><button class="notification-mark-all" type="button">Mark all as read</button></div>
      <div class="notification-list" aria-live="polite"><p class="notification-state">Loading notifications…</p></div>
    </section>`;
  const profile = header.querySelector('.profile-chip');
  if (profile) header.insertBefore(root, profile);
  else header.append(root);
  const bell = root.querySelector('.notification-bell');
  const badge = root.querySelector('.notification-badge');
  const panel = root.querySelector('.notification-panel');
  const list = root.querySelector('.notification-list');
  const markAll = root.querySelector('.notification-mark-all');
  let requestActive = false;
  let role = document.body.dataset.allowedRole || '';

  const iconFor = (item) => item.reference_type === 'order' ? '🛒'
    : item.notification_type.includes('voice_message') ? '🎙' : '✉';
  const showState = (message, isError = false) => {
    const state = document.createElement('p');
    state.className = `notification-state${isError ? ' is-error' : ''}`;
    state.textContent = message;
    list.replaceChildren(state);
  };
  const formatDate = (value) => {
    if (!value) return '';
    const date = new Date(`${String(value).replace(' ', 'T')}Z`);
    if (Number.isNaN(date.getTime())) return value;
    const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
    if (seconds < 60) return 'Just now';
    if (seconds < 3600) return `${Math.floor(seconds / 60)} minute${Math.floor(seconds / 60) === 1 ? '' : 's'} ago`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)} hour${Math.floor(seconds / 3600) === 1 ? '' : 's'} ago`;
    return date.toLocaleString();
  };
  const destinationFor = async (item) => {
    if (item.reference_type === 'message') {
      const url = new URL('messages.html', window.location.href);
      if (item.sender_id) url.searchParams.set('recipient_id', item.sender_id);
      if (item.related_order_id) url.searchParams.set('order_id', item.related_order_id);
      url.searchParams.set('message_id', item.reference_id);
      return url.href;
    }
    if (!role) {
      try {
        const response = await fetch(`${apiBase}/api/users/profile`, { credentials: 'include' });
        const data = response.ok ? await response.json() : null;
        role = data?.user?.role || '';
      } catch {
        role = '';
      }
    }
    const fisherman = role === 'fisherman' || document.body.dataset.allowedRole === 'fisherman';
    const page = fisherman ? 'fisher-orders.html' : 'customer-orders.html';
    return `${page}?order_id=${encodeURIComponent(item.reference_id)}#order-${encodeURIComponent(item.reference_id)}`;
  };
  const render = (items) => {
    if (!items.length) {
      showState('No notifications yet.');
      return;
    }
    const rows = items.map((item) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `notification-row${item.is_read ? '' : ' is-unread'}`;
      button.setAttribute('aria-label', `${item.title}. ${item.description}`);
      const icon = document.createElement('span');
      icon.className = 'notification-icon';
      icon.setAttribute('aria-hidden', 'true');
      icon.textContent = iconFor(item);
      const copy = document.createElement('span');
      copy.className = 'notification-copy';
      const title = document.createElement('strong');
      title.textContent = item.title;
      const description = document.createElement('span');
      description.textContent = item.description;
      const time = document.createElement('time');
      time.textContent = formatDate(item.created_at);
      copy.append(title, description, time);
      const dot = document.createElement('span');
      dot.className = 'notification-unread-dot';
      dot.setAttribute('aria-hidden', 'true');
      button.append(icon, copy, dot);
      button.addEventListener('click', async () => {
        try {
          if (!item.is_read) {
            const response = await fetch(`${apiBase}/api/notifications/${item.notification_id}/read`, {
              method: 'PATCH', credentials: 'include'
            });
            if (!response.ok) throw new Error('Could not mark the notification as read.');
          }
          window.location.href = await destinationFor(item);
        } catch (error) {
          showState(error.message, true);
        }
      });
      return button;
    });
    list.replaceChildren(...rows);
  };
  const refresh = async () => {
    if (requestActive || document.hidden) return;
    requestActive = true;
    try {
      const response = await fetch(`${apiBase}/api/notifications?limit=30`, { credentials: 'include' });
      const result = await response.json().catch(() => ({}));
      if (response.status === 401) {
        root.remove();
        return;
      }
      if (!response.ok) throw new Error(result.error || 'Could not load notifications.');
      const count = Number(result.unread_count || 0);
      badge.textContent = count > 99 ? '99+' : String(count);
      badge.hidden = count === 0;
      if (panel.hidden === false) render(result.notifications || []);
    } catch (error) {
      if (!panel.hidden) showState(error.message, true);
    } finally {
      requestActive = false;
    }
  };
  const openPanel = async () => {
    const opening = panel.hidden;
    panel.hidden = !opening;
    bell.setAttribute('aria-expanded', String(opening));
    if (opening) {
      showState('Loading notifications…');
      try {
        const response = await fetch(`${apiBase}/api/notifications?limit=30`, { credentials: 'include' });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(result.error || 'Could not load notifications.');
        const count = Number(result.unread_count || 0);
        badge.textContent = count > 99 ? '99+' : String(count);
        badge.hidden = count === 0;
        render(result.notifications || []);
      } catch (error) {
        showState(error.message, true);
      }
    }
  };

  bell.addEventListener('click', openPanel);
  markAll.addEventListener('click', async () => {
    markAll.disabled = true;
    try {
      const response = await fetch(`${apiBase}/api/notifications/read-all`, {
        method: 'PATCH', credentials: 'include'
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || 'Could not mark notifications as read.');
      await refresh();
      if (!panel.hidden) {
        const reload = await fetch(`${apiBase}/api/notifications?limit=30`, { credentials: 'include' });
        const data = await reload.json().catch(() => ({}));
        if (reload.ok) render(data.notifications || []);
      }
    } catch (error) {
      showState(error.message, true);
    } finally {
      markAll.disabled = false;
    }
  });
  document.addEventListener('click', (event) => {
    if (!root.contains(event.target) && !panel.hidden) {
      panel.hidden = true;
      bell.setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !panel.hidden) {
      panel.hidden = true;
      bell.setAttribute('aria-expanded', 'false');
      bell.focus();
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refresh();
  });
  fetch(`${apiBase}/api/users/profile`, { credentials: 'include' })
    .then((response) => response.ok ? response.json() : null)
    .then((data) => { if (data?.user?.role) role = data.user.role; })
    .catch(() => {});
  refresh();
  window.setInterval(refresh, 5000);
})();
