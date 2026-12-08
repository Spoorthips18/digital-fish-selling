const authForms = document.querySelectorAll('[data-auth-form]');
const apiBaseUrl = window.SEA_BASKET_CONFIG?.API_BASE_URL || '';

authForms.forEach((form) => {
  form.addEventListener('submit', (event) => {
    event.preventDefault();

    const message = form.querySelector('[data-form-message]');
    const submitButton = form.querySelector('button[type="submit"]');
    const formData = new FormData(form);
    const isRegistration = Boolean(form.querySelector('#full-name'));
    const endpoint = isRegistration ? '/api/register' : '/api/login';
    const body = isRegistration
      ? {
          name: formData.get('fullName'),
          email: formData.get('email'),
          phone: formData.get('phone') || '',
          password: formData.get('password'),
          role: formData.get('role')
        }
      : {
          email: formData.get('email'),
          password: formData.get('password')
        };

    submitButton.disabled = true;
    message.textContent = isRegistration ? 'Creating your account...' : 'Signing in...';

    fetch(`${apiBaseUrl}${endpoint}`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    })
      .then(async (response) => {
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(result.error || `Request failed (${response.status}).`);
        return result;
      })
      .then((result) => {
        if (isRegistration) {
          message.textContent = `Account created. Your account ID is ${result.user.user_id}; share it with people who need to message you. Please sign in to continue.`;
          form.reset();
        } else {
          return fetch(`${apiBaseUrl}/api/users/profile`, { credentials: 'include' })
            .then(async (response) => {
              const profile = await response.json().catch(() => ({}));
              if (!response.ok) throw new Error(profile.error || 'Could not load your account.');
              window.location.href = profile.user.role === 'fisherman'
                ? 'fisher-dashboard.html'
                : 'customer-dashboard.html';
            });
        }
      })
      .catch((error) => {
        message.textContent = error instanceof TypeError
          ? 'Could not reach the backend. Check that Flask is running.'
          : error.message;
      })
      .finally(() => { submitButton.disabled = false; });
  });
});
