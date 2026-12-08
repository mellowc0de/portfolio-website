const inquiryForm = document.querySelector('#inquiry-form');
const serviceSelect = document.querySelector('#service');
const projectMessage = document.querySelector('#project-message');
const formStatus = document.querySelector('#form-status');

document.querySelectorAll('[data-service]').forEach((link) => {
  link.addEventListener('click', () => {
    serviceSelect.value = link.dataset.service;
  });
});

inquiryForm.addEventListener('submit', (event) => {
  event.preventDefault();
  const message = projectMessage.value.trim();
  if (!message) {
    projectMessage.setCustomValidity('Please share a little about your project.');
    projectMessage.reportValidity();
    return;
  }
  const subject = `Project inquiry: ${serviceSelect.value}`;
  const body = `Hi Adam,\n\nI'm interested in ${serviceSelect.value.toLowerCase()}.\n\n${message}\n\n`;
  formStatus.textContent = 'Your email draft is ready to open. If your email app doesn’t open, email adamalcala1988@gmail.com directly. Your message is still here to copy.';
  window.location.href = `mailto:adamalcala1988@gmail.com?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
});

projectMessage.addEventListener('input', () => {
  projectMessage.setCustomValidity('');
  formStatus.textContent = '';
});

// Keep the button disabled until submission handling is installed.
// Without JavaScript, the direct email link remains available.
inquiryForm.querySelector('button[type="submit"]').disabled = false;
