// Staff workspace helpers. Everything here is optional: every page works without JavaScript.

// Keep what an agent is typing in this browser until it is sent, so leaving the page,
// translating a message or a failed send never loses a reply.
const box = document.querySelector('textarea[data-draft-key]');
if (box) {
    const key = box.dataset.draftKey;
    const store = {
        get: () => { try { return localStorage.getItem(key); } catch { return null; } },
        set: (value) => { try { value ? localStorage.setItem(key, value) : localStorage.removeItem(key); } catch { /* private mode */ } },
    };
    if (box.hasAttribute('data-draft-sent')) {
        store.set('');
    } else if (!box.value.trim() && store.get()) {
        box.value = store.get();
        const note = document.createElement('p');
        note.className = 'draft-status';
        note.setAttribute('role', 'status');
        note.textContent = 'Restored the text you were writing. ';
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

    // Ctrl+Enter (or Cmd+Enter) sends from the message box.
    box.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            box.form.requestSubmit(box.form.querySelector('[data-send]'));
        }
    });
}
