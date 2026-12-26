// Deskline is light unless someone switches on dark mode in the sidebar. The choice is kept in this browser.
// This file loads in <head> without defer, so the page is drawn in the right colours from the start.
(() => {
    const KEY = 'deskline-theme';
    const root = document.documentElement;
    try {
        if (localStorage.getItem(KEY) === 'dark') root.dataset.theme = 'dark';
    } catch { /* private mode: stay light */ }
    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
            const sync = () => button.setAttribute('aria-pressed', String(root.dataset.theme === 'dark'));
            sync();
            button.hidden = false;
            button.addEventListener('click', () => {
                const dark = root.dataset.theme !== 'dark';
                if (dark) root.dataset.theme = 'dark'; else delete root.dataset.theme;
                try { localStorage.setItem(KEY, dark ? 'dark' : 'light'); } catch { /* not kept */ }
                sync();
            });
        });
    });
})();
