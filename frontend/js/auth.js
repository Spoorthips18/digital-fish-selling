const authForms = document.querySelectorAll('[data-auth-form]');

authForms.forEach((form) => {
  form.addEventListener('submit', (event) => {
    event.preventDefault();

    const message = form.querySelector('[data-form-message]');
    message.textContent = 'This form is ready for backend connection. No account details were sent or saved.';
  });
});
