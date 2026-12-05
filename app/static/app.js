(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const state = { rooms: [], selected: null, params: null, photo: 0, booking: null };
  const today = new Date(); today.setMinutes(today.getMinutes() - today.getTimezoneOffset());
  const dateAt = (days) => { const d = new Date(today); d.setDate(d.getDate() + days); return d.toISOString().slice(0, 10); };
  $('check-in').value = dateAt(15); $('check-out').value = dateAt(18);
  $('book-in').value = $('check-in').value; $('book-out').value = $('check-out').value;
  const format = (value) => Number(value).toLocaleString('ru-RU', { maximumFractionDigits: 2 });
  const plural = (value, one, few, many) => { const n = Math.abs(value) % 100, last = n % 10; return n > 10 && n < 20 ? many : last > 1 && last < 5 ? few : last === 1 ? one : many; };
  const message = (error) => typeof error === 'string' ? error : (error?.detail || 'Не удалось выполнить запрос. Попробуйте ещё раз.');
  async function request(path, options) {
    const response = await fetch(path, options);
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(message(body));
    return body;
  }
  function show(screen) {
    document.querySelectorAll('.screen').forEach((el) => el.classList.remove('on'));
    $('s' + screen).classList.add('on'); window.scrollTo(0, 0);
  }
  document.addEventListener('click', (event) => {
    const link = event.target.closest('[data-screen]');
    if (link) {
      event.preventDefault();
      if (link.dataset.screen === '2' && !state.params) { $('search-form').requestSubmit(); return; }
      show(link.dataset.screen);
    }
    const roomLink = event.target.closest('[data-room]');
    if (roomLink) openRoom(Number(roomLink.dataset.room));
  });
  $('search-form').addEventListener('submit', async (event) => {
    event.preventDefault(); $('home-message').textContent = '';
    const checkIn = $('check-in').value, checkOut = $('check-out').value, guests = Number($('guests').value);
    if (!checkIn || !checkOut || checkOut <= checkIn || guests < 1) { $('home-message').textContent = 'Укажите корректные даты и количество гостей.'; return; }
    state.params = { checkIn, checkOut, guests, city: $('city').value.trim() };
    try {
      state.rooms = await request(`/api/rooms/search?check_in=${encodeURIComponent(checkIn)}&check_out=${encodeURIComponent(checkOut)}&guests=${guests}`);
      renderResults(); show(2);
    } catch (error) { $('home-message').textContent = message(error); }
  });
  function facts(room) { return `${room.category} · до ${room.capacity} гостей`; }
  function price(room) { return `${format(room.nightly_rate)} ₸ <small>/ ночь</small>`; }
  function roomCard(room, compact = false) {
    const card = document.createElement('article'); card.className = compact ? 'card' : 'card row';
    const photo = document.createElement('div'); photo.className = 'ph';
    const label = document.createElement('span'); label.textContent = 'Фото номера'; photo.append(label);
    const content = document.createElement('div'); content.className = 'cb';
    const title = document.createElement('h3'); title.textContent = room.name;
    const detail = document.createElement('div'); detail.className = 'mut'; detail.textContent = facts(room);
    const priceEl = document.createElement('div'); priceEl.className = 'price'; priceEl.innerHTML = price(room);
    const button = document.createElement('button'); button.className = 'btn'; button.type = 'button'; button.dataset.room = String(room.id); button.textContent = compact ? 'Посмотреть номер' : 'Выбрать';
    content.append(title, detail);
    if (!compact) { const end = document.createElement('div'); end.className = 'end'; end.append(priceEl, button); content.append(end); }
    else content.append(priceEl, button);
    card.append(photo, content); return card;
  }
  function renderResults() {
    const p = state.params;
    const nights = Math.round((new Date(p.checkOut) - new Date(p.checkIn)) / 86400000);
    $('search-summary').innerHTML = `<b>${escapeHtml(p.city || 'Все отели')}</b> · ${shortDate(p.checkIn)}–${shortDate(p.checkOut)} · ${p.guests} ${plural(p.guests, 'гость', 'гостя', 'гостей')} · ${nights} ${plural(nights, 'ночь', 'ночи', 'ночей')}`;
    const max = $('max-price').value === '' ? Infinity : Number($('max-price').value);
    const rooms = state.rooms.filter((room) => Number(room.nightly_rate) <= max);
    $('count').textContent = `Найдено: ${rooms.length}`;
    const root = $('results'); root.replaceChildren();
    if (!rooms.length) { const empty = document.createElement('div'); empty.className = 'card cb'; empty.textContent = 'Подходящих свободных номеров не найдено. Измените даты, число гостей или цену.'; root.append(empty); }
    else rooms.forEach((room) => root.append(roomCard(room)));
  }
  function escapeHtml(text) { return text.replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
  function shortDate(value) { const d = new Date(`${value}T00:00:00`); return new Intl.DateTimeFormat('ru-RU', { day:'numeric', month:'short' }).format(d); }
  $('max-price').addEventListener('input', renderResults);
  function slide(index) {
    state.photo = (index + 3) % 3;
    const colors = [['#6b7a8f','#c3cddb'],['#0e6f78','#8fd0d6'],['#6a3d7a','#d9a6e8']];
    $('big').style.background = `linear-gradient(135deg,${colors[state.photo].join(',')})`;
    $('photo-label').textContent = `Фото ${state.photo + 1} из 3`;
    $('thumbs').replaceChildren(...colors.map((pair, index) => {
      const button = document.createElement('button'); button.type = 'button'; button.className = index === state.photo ? 'on' : '';
      button.style.background = `linear-gradient(135deg,${pair.join(',')})`; button.setAttribute('aria-label', `Фото ${index + 1}`); button.addEventListener('click', () => slide(index)); return button;
    }));
  }
  $('prev').addEventListener('click', () => slide(state.photo - 1)); $('next').addEventListener('click', () => slide(state.photo + 1));
  async function openRoom(id) {
    try {
      state.selected = await request(`/api/rooms/${id}`);
      $('room-name').textContent = state.selected.name; $('room-facts').textContent = facts(state.selected);
      $('room-description').textContent = state.selected.description; $('room-price').innerHTML = price(state.selected);
      $('amenities').replaceChildren(...state.selected.amenities.map((item) => { const chip = document.createElement('span'); chip.textContent = item; return chip; }));
      if (state.params) { $('book-in').value = state.params.checkIn; $('book-out').value = state.params.checkOut; $('book-guests').value = state.params.guests; }
      $('booking-message').style.display = 'none'; slide(0); calculate(); show(3);
    } catch (error) { $('home-message').textContent = message(error); show(1); }
  }
  function calculate() {
    const nights = Math.round((new Date($('book-out').value) - new Date($('book-in').value)) / 86400000);
    const valid = Number.isInteger(nights) && nights > 0 && state.selected;
    $('nights').textContent = valid ? `${nights} ${plural(nights, 'ночь', 'ночи', 'ночей')} × ${format(state.selected.nightly_rate)} ₸` : 'Проверьте даты';
    $('total').textContent = valid ? `${format(nights * Number(state.selected.nightly_rate))} ₸` : '—';
    $('booking-message').style.display = 'none'; return valid ? nights : 0;
  }
  $('book-in').addEventListener('change', calculate); $('book-out').addEventListener('change', calculate);
  $('book').addEventListener('click', async () => {
    const nights = calculate(), button = $('book');
    if (!nights) return;
    const emailInput = $('book-email');
    if (!emailInput.checkValidity()) { emailInput.reportValidity(); return; }
    const guests = Number($('book-guests').value);
    if (guests < 1 || guests > state.selected.capacity) { $('booking-message').textContent = `Вместимость номера — до ${state.selected.capacity} гостей.`; $('booking-message').style.display = 'block'; return; }
    button.disabled = true; button.textContent = 'Отправляем…';
    try {
      const result = await request('/api/bookings', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({room_id:state.selected.id,check_in:$('book-in').value,check_out:$('book-out').value,guests,email:emailInput.value.trim()}) });
      state.booking = { id: result.id, token: result.access_token };
      $('payment-actions').hidden = false;
      $('pay').hidden = false; $('decline').hidden = false;
      $('download-receipt').hidden = true; $('resend-receipt').hidden = true;
      const mailStatus = result.confirmation_email_sent === false ? ' Бронирование сохранено, но письмо не отправлено; проверьте настройки SMTP.' : ' Письмо о бронировании отправлено.';
      $('booking-message').textContent = `Бронирование №${result.id} создано. Статус: ${result.status}. Итог: ${format(result.total_price)} ₸.${mailStatus}`;
      $('booking-message').style.display = 'block';
    } catch (error) { $('booking-message').textContent = message(error); $('booking-message').style.display = 'block'; }
    finally { button.disabled = false; button.textContent = 'Забронировать'; }
  });
  async function runPayment(outcome) {
    if (!state.booking) return;
    const button = outcome === 'SUCCEEDED' ? $('pay') : $('decline');
    button.disabled = true;
    try {
      const result = await request(`/api/bookings/${state.booking.id}/payment`, {
        method:'POST', headers:{'Content-Type':'application/json','X-Booking-Access-Token':state.booking.token},
        body:JSON.stringify({outcome}),
      });
      if (result.payment?.status === 'SUCCEEDED') {
        $('payment-message').textContent = result.receipt_email_sent === false
          ? `Оплата прошла в демонстрационном режиме. Чек ${result.receipt_number} сохранён, но письмо не отправлено. Его можно скачать или отправить повторно.`
          : `Демонстрационная оплата прошла. Чек ${result.receipt_number} отправлен на ${$('book-email').value.trim()}.`;
        $('payment-message').style.display = 'block';
        $('pay').hidden = true; $('decline').hidden = true;
        $('download-receipt').hidden = false;
        $('resend-receipt').hidden = result.receipt_email_sent !== false;
      } else {
        $('payment-message').textContent = 'Демонстрационная оплата отклонена. Бронирование сохранено, чек не создавался. Можно повторить попытку.';
        $('payment-message').style.display = 'block';
      }
    } catch (error) {
      $('payment-message').textContent = message(error);
      $('payment-message').style.display = 'block';
    } finally { button.disabled = false; }
  }
  $('pay').addEventListener('click', () => runPayment('SUCCEEDED'));
  $('decline').addEventListener('click', () => runPayment('FAILED'));
  $('download-receipt').addEventListener('click', async () => {
    if (!state.booking) return;
    try {
      const response = await fetch(`/api/bookings/${state.booking.id}/receipt`, {headers:{'X-Booking-Access-Token':state.booking.token}});
      if (!response.ok) throw new Error(message(await response.json().catch(() => ({}))));
      const blob = await response.blob(), url = URL.createObjectURL(blob), anchor = document.createElement('a');
      anchor.href = url; anchor.download = `receipt-${state.booking.id}.pdf`; anchor.click(); URL.revokeObjectURL(url);
    } catch (error) { $('payment-message').textContent = message(error); }
  });
  $('resend-receipt').addEventListener('click', async () => {
    if (!state.booking) return;
    const button = $('resend-receipt'); button.disabled = true;
    try {
      const result = await request(`/api/bookings/${state.booking.id}/receipt/resend`, {
        method:'POST', headers:{'X-Booking-Access-Token':state.booking.token},
      });
      $('payment-message').textContent = result.receipt_email_sent
        ? `Чек ${result.receipt_number} отправлен повторно.`
        : 'Оплата и чек сохранены, но отправить письмо не удалось. Проверьте настройки SMTP и повторите попытку.';
      $('resend-receipt').hidden = result.receipt_email_sent === true;
    } catch (error) { $('payment-message').textContent = message(error); }
    finally { $('payment-message').style.display = 'block'; button.disabled = false; }
  });
  request(`/api/rooms/search?check_in=${dateAt(15)}&check_out=${dateAt(18)}&guests=1`).then((rooms) => {
    const root = $('popular'); root.replaceChildren(); rooms.slice(0, 3).forEach((room) => root.append(roomCard(room, true)));
    if (!rooms.length) { const empty = document.createElement('p'); empty.className = 'mut'; empty.textContent = 'Пока нет доступных номеров для показа.'; root.append(empty); }
  }).catch((error) => { $('home-message').textContent = message(error); });
})();
