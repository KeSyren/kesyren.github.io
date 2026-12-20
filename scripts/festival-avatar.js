/* Automatically applies an elegant festival color treatment to the profile portrait.
   Uses the browser's local date and Intl Chinese calendar; no dependencies or network calls. */
(() => {
  'use strict';

  const frame = document.querySelector('.festival-avatar-frame');
  if (!frame) return;

  const DAY_MS = 24 * 60 * 60 * 1000;
  const dateOnly = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const dayDistance = (a, b) => Math.round((dateOnly(a) - dateOnly(b)) / DAY_MS);

  function lunarDate(date) {
    try {
      const formatter = new Intl.DateTimeFormat('en-u-ca-chinese-nu-latn', {
        month: 'numeric',
        day: 'numeric'
      });
      const parts = formatter.formatToParts(date);
      const monthText = parts.find(part => part.type === 'month')?.value || '';
      const dayText = parts.find(part => part.type === 'day')?.value || '';
      const month = Number.parseInt(monthText.replace(/[^0-9]/g, ''), 10);
      const day = Number.parseInt(dayText, 10);
      if (!Number.isFinite(month) || !Number.isFinite(day)) return null;
      return { month, day, leapMonth: /bis|leap/i.test(monthText) };
    } catch (_) {
      return null;
    }
  }

  function thanksgivingDate(year) {
    const firstDay = new Date(year, 10, 1);
    const firstThursday = 1 + ((4 - firstDay.getDay() + 7) % 7);
    return new Date(year, 10, firstThursday + 21);
  }

  function getFestival(now) {
    const lunar = lunarDate(now);
    if (lunar && !lunar.leapMonth) {
      if (lunar.month === 1 && lunar.day >= 1 && lunar.day <= 3) {
        return { id: 'spring-festival', name: '春节' };
      }
      if (lunar.month === 5 && lunar.day >= 4 && lunar.day <= 6) {
        return { id: 'dragon-boat', name: '端午节' };
      }
      if (lunar.month === 8 && lunar.day >= 14 && lunar.day <= 16) {
        return { id: 'mid-autumn', name: '中秋节' };
      }
    }

    const year = now.getFullYear();
    const month = now.getMonth();
    const day = now.getDate();

    if (month === 6 && day >= 3 && day <= 5) {
      return { id: 'independence-day', name: 'Independence Day' };
    }
    if ((month === 9 && day >= 30) || (month === 10 && day === 1)) {
      return { id: 'halloween', name: 'Halloween' };
    }
    const thanksgiving = thanksgivingDate(year);
    const thanksgivingOffset = dayDistance(now, thanksgiving);
    if (thanksgivingOffset >= 0 && thanksgivingOffset <= 3) {
      return { id: 'thanksgiving', name: 'Thanksgiving' };
    }
    if (month === 11 && day >= 24 && day <= 26) {
      return { id: 'christmas', name: 'Christmas' };
    }
    return null;
  }

  function applyFestival() {
    const festival = getFestival(new Date());
    if (!festival) {
      frame.removeAttribute('data-festival');
      frame.removeAttribute('title');
      frame.removeAttribute('aria-label');
      return;
    }
    frame.dataset.festival = festival.id;
    frame.title = festival.name + ' festival atmosphere';
    frame.setAttribute('aria-label', 'Profile portrait with ' + festival.name + ' color treatment');
  }

  applyFestival();
  // Refresh on tab return and periodically in case the page stays open across midnight.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') applyFestival();
  });
  window.addEventListener('pageshow', applyFestival);
  window.setInterval(applyFestival, 60 * 60 * 1000);
})();
