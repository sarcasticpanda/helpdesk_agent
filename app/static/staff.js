// Staff workspace helpers. Everything here is optional: every page works without JavaScript.

// Keep what an agent is typing in this browser until it is sent, so leaving the page,
// translating a message or a failed send never loses a reply. The text is kept with its
// mode (reply or internal note), so a note always comes back as a note. Kept text expires
// after a week, and signing out clears it.
const box = document.querySelector('textarea[data-draft-key]');
if (box) {
    const key = box.dataset.draftKey;
    const WEEK = 7 * 24 * 60 * 60 * 1000;
    const modeInputs = box.form.querySelectorAll('input[name="visibility"][type="radio"]');
    const currentMode = () => {
        const checked = box.form.querySelector('input[name="visibility"]:checked, input[name="visibility"][type="hidden"]');
        return checked ? checked.value : 'public';
    };
    const store = {
        get: () => {
            try {
                const kept = JSON.parse(localStorage.getItem(key));
                if (kept && typeof kept.text === 'string' && Date.now() - kept.saved < WEEK) return kept;
                localStorage.removeItem(key);
            } catch { /* old format, private mode, or nothing kept */ }
            return null;
        },
        set: (text) => {
            try {
                if (text) localStorage.setItem(key, JSON.stringify({ text, mode: currentMode(), saved: Date.now() }));
                else localStorage.removeItem(key);
            } catch { /* private mode or full storage */ }
        },
    };
    const kept = store.get();
    if (box.hasAttribute('data-draft-sent')) {
        store.set('');
        // Drop "?done=replied" from the address, so a reload or a later Back doesn't treat new text as sent too.
        const url = new URL(window.location.href);
        url.searchParams.delete('done');
        window.history.replaceState(window.history.state, '', url);
    } else if (!box.value.trim() && kept && kept.text.trim()) {
        box.value = kept.text;
        // Put the kept text back in the mode it was written in. If that mode isn't offered here
        // (only notes are allowed on a shared ticket), the text goes back as a note.
        const wanted = [...modeInputs].find((input) => input.value === kept.mode);
        if (wanted) wanted.checked = true;
        const note = document.createElement('p');
        note.className = 'draft-status';
        note.setAttribute('role', 'status');
        note.textContent = currentMode() === 'internal' ? 'Restored the internal note you were writing. ' : 'Restored the reply you were writing. ';
        const discard = document.createElement('button');
        discard.type = 'button';
        discard.className = 'button secondary small-button';
        discard.textContent = 'Clear it';
        discard.addEventListener('click', () => { box.value = ''; store.set(''); note.remove(); box.focus(); });
        note.append(discard);
        box.before(note);
    } else if (box.value.trim()) {
        store.set(box.value);  // text the server sent back, such as a draft or a reply that failed to send
    }
    let timer;
    box.addEventListener('input', () => {
        clearTimeout(timer);
        timer = setTimeout(() => store.set(box.value), 300);
    });
    modeInputs.forEach((input) => input.addEventListener('change', () => store.set(box.value)));

    // Ctrl+Enter (or Cmd+Enter) sends from the message box.
    box.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            box.form.requestSubmit(box.form.querySelector('[data-send]'));
        }
    });
}

// Queues: fold the five list filters behind "More filters" unless one of them is set,
// so the list starts near the top of the page. Without JavaScript every filter shows.
const toggle = document.querySelector('.filter-toggle');
if (toggle) {
    const form = toggle.form;
    const more = document.getElementById(toggle.getAttribute('aria-controls'));
    const isSet = [...more.querySelectorAll('select')].some((select) => select.selectedIndex > 0);  // first option means "any", or the usual sort
    const show = (open) => {
        form.classList.toggle('collapsed', !open);
        toggle.setAttribute('aria-expanded', String(open));
        toggle.lastChild.textContent = open ? 'Fewer filters' : 'More filters';
    };
    toggle.hidden = false;
    show(isSet);
    toggle.addEventListener('click', () => show(toggle.getAttribute('aria-expanded') !== 'true'));
}

// On a phone the queue list scrolls sideways; bring the current one into view.
const currentQueue = document.querySelector('.queue-nav [aria-current]');
if (currentQueue) {
    const nav = currentQueue.parentElement;
    if (nav.scrollWidth > nav.clientWidth) nav.scrollLeft = currentQueue.offsetLeft - nav.offsetLeft - 16;
}

// On a narrow screen the sidebar folds into a top bar with a Menu button. Without JavaScript it stays open.
const menu = document.querySelector('.menu-toggle');
if (menu) {
    const sidebar = menu.closest('.sidebar');
    const narrow = window.matchMedia('(max-width: 960px)');
    const open = (yes) => {
        sidebar.classList.toggle('menu-closed', !yes);
        menu.setAttribute('aria-expanded', String(yes));
    };
    const fit = () => {
        menu.hidden = !narrow.matches;
        open(!narrow.matches);
    };
    fit();
    narrow.addEventListener('change', fit);
    menu.addEventListener('click', () => open(menu.getAttribute('aria-expanded') !== 'true'));
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && narrow.matches && menu.getAttribute('aria-expanded') === 'true') {
            open(false);
            menu.focus();
        }
    });
}

// A page that answers a form (a new temporary password, for example) swaps its address for the plain page,
// so reloading it shows the page again instead of sending the form a second time.
const clean = document.querySelector('[data-clean-url]');
if (clean) window.history.replaceState(window.history.state, '', clean.dataset.cleanUrl);

// Browsers skip autofocus when the address ends in #section, as it does after saving a team or a saved reply,
// and their own jump to that section moves focus back to the page. Once the page has loaded and jumped,
// move focus to the message or error the page marked, so it is seen and announced.
const marked = window.location.hash && document.querySelector('[autofocus]');
if (marked) {
    const focusMarked = () => window.requestAnimationFrame(() => { if (document.activeElement !== marked) marked.focus(); });
    if (document.readyState === 'complete') focusMarked(); else window.addEventListener('load', focusMarked, { once: true });
}

// Tables that scroll sideways on a narrow screen take a Tab stop, so the keyboard can scroll them.
// Tables that fit don't need one.
const scrollers = document.querySelectorAll('.table-scroll[tabindex]');
if (scrollers.length) {
    const tabStops = () => scrollers.forEach((box) => {
        if (box.scrollWidth > box.clientWidth) box.setAttribute('tabindex', '0'); else box.removeAttribute('tabindex');
    });
    tabStops();
    window.addEventListener('resize', tabStops);
}

// Buttons that remove something ask first. Without JavaScript they act straight away.
document.addEventListener('submit', (event) => {
    const message = event.submitter && event.submitter.dataset.confirm;
    if (message && !window.confirm(message)) event.preventDefault();
});

// While a form is being sent, its button says so and a second click does nothing. The button is marked
// aria-disabled rather than disabled, because a disabled button would drop its own name and value from the form.
// After a short wait a spinner shows; the AI buttons show the assistant at work instead.
document.addEventListener('submit', (event) => {
    if (event.defaultPrevented) return;
    const form = event.target;
    if (form.method.toLowerCase() !== 'post') return;
    if (form.dataset.busy) { event.preventDefault(); return; }
    form.dataset.busy = 'true';
    const button = event.submitter;
    if (!button) return;
    button.setAttribute('aria-disabled', 'true');
    const label = button.querySelector('.busy-text');
    window.setTimeout(() => {
        if (!form.dataset.busy) return;
        button.classList.add('is-busy');
        if (label && button.dataset.busyLabel) {
            label.dataset.idle = label.textContent;
            label.textContent = button.dataset.busyLabel;
        }
        const status = button.dataset.assistant && document.querySelector(`[data-assistant-status="${button.dataset.assistant}"]`);
        if (status) status.hidden = false;
    }, 200);
});
// Coming back with the Back button shows the page as it was left, so undo the busy state.
window.addEventListener('pageshow', (event) => {
    if (!event.persisted) return;
    document.querySelectorAll('form[data-busy]').forEach((form) => delete form.dataset.busy);
    document.querySelectorAll('.is-busy, [aria-disabled="true"]').forEach((button) => {
        button.classList.remove('is-busy');
        button.removeAttribute('aria-disabled');
        const label = button.querySelector('.busy-text[data-idle]');
        if (label) label.textContent = label.dataset.idle;
    });
    document.querySelectorAll('[data-assistant-status]').forEach((status) => { status.hidden = true; });
});
