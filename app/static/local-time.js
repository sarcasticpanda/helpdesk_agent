// Show <time datetime> values in the reader's own time zone and page language. The server's UTC text is the fallback.
const timeFormat = new Intl.DateTimeFormat(document.documentElement.lang || 'en', { dateStyle: 'medium', timeStyle: 'short' });

for (const element of document.querySelectorAll('time[datetime]')) {
    const moment = new Date(element.dateTime);
    if (!Number.isNaN(moment.getTime())) {
        element.title = element.textContent;
        element.textContent = timeFormat.format(moment);
    }
}
