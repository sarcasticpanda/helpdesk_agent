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

// Tickets on this device: the private ticket pages this browser opened, so the customer can find them again
// from the support page. Kept in this browser only, at most 10, newest first. "Forget these" clears the list.
// All the words come from data attributes, so they follow the page language.
const DEVICE = 'deskline-tickets';
const DEVICE_LIMIT = 10;
const PRIVATE_PATH = /^\/customer\/[A-Za-z0-9_-]{20,100}$/;
const deviceTickets = () => {
    try {
        const kept = JSON.parse(localStorage.getItem(DEVICE));
        return Array.isArray(kept) ? kept.filter((item) => item && typeof item.reference === 'string' && typeof item.subject === 'string'
            && typeof item.path === 'string' && PRIVATE_PATH.test(item.path)).slice(0, DEVICE_LIMIT) : [];
    } catch {
        return [];  // nothing kept, a damaged entry, or storage is off
    }
};

const opened = document.querySelector('[data-device-ticket]');
if (opened && PRIVATE_PATH.test(window.location.pathname)) {
    const entry = { reference: opened.dataset.reference, subject: opened.dataset.subject, path: window.location.pathname, at: new Date().toISOString() };
    const latest = [entry, ...deviceTickets().filter((item) => item.reference !== entry.reference)].slice(0, DEVICE_LIMIT);
    try {
        localStorage.setItem(DEVICE, JSON.stringify(latest));
    } catch { /* storage is off: the page works the same */ }
}

const shelf = document.querySelector('[data-device-tickets]');
const shelfTickets = shelf ? deviceTickets() : [];
if (shelf && shelfTickets.length) {
    const heading = document.createElement('h2');
    heading.id = 'device-title';
    heading.textContent = shelf.dataset.title;
    const hint = document.createElement('p');
    hint.className = 'muted small';
    hint.textContent = shelf.dataset.hint;
    const list = document.createElement('ul');
    list.className = 'mini-list';
    const language = document.documentElement.lang || 'en';
    shelfTickets.forEach((item) => {
        const link = document.createElement('a');
        link.href = `${item.path}?lang=${encodeURIComponent(language)}`;
        const reference = document.createElement('span');
        reference.className = 'reference';
        reference.textContent = item.reference;
        const subject = document.createElement('span');
        subject.dir = 'auto';
        subject.textContent = item.subject;
        link.append(reference, ' ', subject);
        const row = document.createElement('li');
        row.append(link);
        list.append(row);
    });
    const forget = document.createElement('button');
    forget.type = 'button';
    forget.className = 'button secondary small-button';
    forget.textContent = shelf.dataset.forget;
    const status = document.createElement('p');
    status.className = 'muted small';
    status.setAttribute('role', 'status');
    status.tabIndex = -1;
    forget.addEventListener('click', () => {
        try {
            localStorage.removeItem(DEVICE);
        } catch { /* storage is off, so nothing was kept */ }
        hint.remove();
        list.remove();
        forget.remove();
        status.textContent = shelf.dataset.forgotten;
        status.focus();
    });
    shelf.append(heading, hint, list, forget, status);
    shelf.hidden = false;
}
