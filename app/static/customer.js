const copyButton = document.querySelector('[data-copy-link]');
const copyStatus = document.querySelector('[data-copy-status]');

if (copyButton && copyStatus && navigator.clipboard) {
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
