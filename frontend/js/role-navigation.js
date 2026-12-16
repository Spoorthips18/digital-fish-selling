const roleApiBase = window.SEA_BASKET_CONFIG?.API_BASE_URL || '';

async function configureRoleNavigation() {
  const response = await fetch(`${roleApiBase}/api/users/profile`, { credentials: 'include' });
  const result = await response.json().catch(() => ({}));
  const requiredRole = document.body.dataset.allowedRole;

  if (!response.ok) {
    if (requiredRole) window.location.replace('login.html');
    return;
  }

  const role = result.user?.role;
  if (!role) return;
  if (requiredRole && role !== requiredRole) {
    window.location.replace(role === 'fisherman' ? 'fisher-dashboard.html' : 'customer-dashboard.html');
    return;
  }

  const nav = document.querySelector('[data-role-navigation]');
  if (!nav) return;
  const links = role === 'fisherman'
    ? [['Dashboard', 'fisher-dashboard.html'], ['My catch', 'fisher-dashboard.html#my-catch'], ['Orders received', 'fisher-orders.html'], ['Messages', 'messages.html']]
    : [['Marketplace', 'customer-dashboard.html'], ['My Orders', 'customer-orders.html'], ['Messages', 'messages.html']];
  const currentPage = window.location.pathname.split('/').pop();
  nav.replaceChildren(...links.map(([label, href]) => {
    const link = document.createElement('a');
    link.href = href;
    link.textContent = label;
    if (href.split('#')[0] === currentPage) link.classList.add('active');
    return link;
  }));

  if (role === 'customer') {
    try {
      const ordersResponse = await fetch(`${roleApiBase}/api/orders`, { credentials: 'include' });
      const orderData = await ordersResponse.json().catch(() => ({}));
      const ordersLink = [...nav.querySelectorAll('a')].find((link) => link.getAttribute('href') === 'customer-orders.html');
      if (ordersResponse.ok && ordersLink && orderData.count > 0) {
        const badge = document.createElement('span');
        badge.className = 'nav-count';
        badge.textContent = orderData.count > 9 ? '9+' : String(orderData.count);
        badge.setAttribute('aria-label', `${orderData.count} orders`);
        ordersLink.append(badge);
      }
    } catch {
      // Keep navigation available if the order count cannot be loaded.
    }
  }
}

window.refreshMarketplaceNavigation = configureRoleNavigation;
configureRoleNavigation().catch(() => {
  // Other page code reports actionable API errors.
});
