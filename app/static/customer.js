const copyButton = document.querySelector('[data-copy-link]');
const copyStatus = document.querySelector('[data-copy-status]');

if (copyButton && copyStatus && !navigator.clipboard) {
    // Copying needs a secure (https) page. Without it, say where the link is instead.
    copyStatus.textContent = copyButton.dataset.fallback;
} else if (copyButton && copyStatus) {
    copyButton.hidden = false;
    copyButton.addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(window.location.href);
            copyStatus.textContent = copyButton.dataset.copied;
        } catch {
            copyStatus.textContent = copyButton.dataset.fallback;
        }
    });
}

// Changing the page language reloads the page. Carry what the customer typed across, so nothing is lost.
// It is kept in this tab only, and only until the page in the new language opens.
const form = document.querySelector('form[method="post"]');
const CARRY = 'deskline-typed';
if (form) {
    const target = new URL(form.action).pathname;
    const fields = () => [...form.elements].filter((field) => field.name && ['email', 'text', 'textarea'].includes(field.type));
    try {
        const kept = JSON.parse(sessionStorage.getItem(CARRY));
        sessionStorage.removeItem(CARRY);
        if (kept && kept.target === target) {
            fields().forEach((field) => { if (!field.value && kept.values[field.name]) field.value = kept.values[field.name]; });
        }
    } catch { /* nothing kept, or storage is off */ }
    document.querySelectorAll('.language-picker a').forEach((link) => link.addEventListener('click', (event) => {
        // A link opened in a new tab or window leaves this page as it is, so nothing is carried.
        if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        const values = Object.fromEntries(fields().filter((field) => field.value.trim()).map((field) => [field.name, field.value]));
        try {
            if (Object.keys(values).length) sessionStorage.setItem(CARRY, JSON.stringify({ target, values }));
        } catch { /* storage is off: the page still changes language */ }
    }));
}
