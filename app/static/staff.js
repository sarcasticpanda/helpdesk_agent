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
