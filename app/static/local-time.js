// Show <time datetime> values in the reader's own time zone and page language. The server's UTC text is the fallback.
const pageLanguage = document.documentElement.lang || 'en';
const timeFormat = new Intl.DateTimeFormat(pageLanguage, {
    dateStyle: 'medium', timeStyle: 'short', ...(pageLanguage === 'en' ? {} : { hourCycle: 'h23' }),
});

for (const element of document.querySelectorAll('time[datetime]')) {
    const moment = new Date(element.dateTime);
    if (!Number.isNaN(moment.getTime())) {
        element.title = element.textContent;
        element.textContent = timeFormat.format(moment);
    }
}
