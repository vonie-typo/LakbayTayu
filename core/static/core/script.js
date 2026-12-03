const NAV_TABS = ['home','places','tips','profile'];
  const ICONS = {
    home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/></svg>',
    places: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s7-6.5 7-12a7 7 0 10-14 0c0 5.5 7 12 7 12z"/><circle cx="12" cy="10" r="2.5"/></svg>',
    tips: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"/></svg>',
    profile: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.5 3.6-7 8-7s8 2.5 8 7"/></svg>'
  };
  const LABELS = { home:'Home', places:'Places', tips:'Tips', profile:'Profile' };

  // Settings: a 5th tab in the phone bottom bar, pinned to the bottom of the desktop sidebar
  const SETTINGS_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M18.7 5.3l-1.8 1.8M7.1 16.9l-1.8 1.8"/></svg>';

  // the nav for one screen; `active` is the tab to highlight
  function navHtml(active){
    return NAV_TABS.map(t=>`<div class="navitem ${t===active?'active':''}" onclick="showScreen('${t}')">${ICONS[t]}<span>${LABELS[t]}</span></div>`).join('')
      + `<div class="navitem nav-settings ${active==='settings'?'active':''}" onclick="showScreen('settings')">${SETTINGS_ICON}<span>Settings</span></div>`;
  }

  // build navlinks + bottomnav for each of the 4 primary screens
  NAV_TABS.forEach(current=>{
    const nl = document.getElementById('navlinks-'+current);
    if(nl){
      nl.innerHTML = NAV_TABS.map(t=>`<span class="${t===current?'active':''}" onclick="showScreen('${t}')">${LABELS[t]}</span>`).join('');
    }
    const bn = document.getElementById('bottomnav-'+current);
    if(bn) bn.innerHTML = navHtml(current);
  });

  // the other screens share the same nav, highlighting the closest tab
  // (on phones, plan-trip and detail have no bottom bar; their nav only shows as the desktop sidebar)
  [['saved','profile'],['history','profile'],['settings','settings'],
   ['plan-trip','home'],['planner','home'],['trip','home'],['traveler','profile'],['detail','places']].forEach(([id,active])=>{
    const bn = document.getElementById('bottomnav-'+id);
    if(bn) bn.innerHTML = navHtml(active);
  });

  // ============ NAVIGATION ============
  let screenHistory = [];   // the screens you've visited, oldest first

  function showScreen(name, skipHistory = false){
    const current = document.querySelector('#phoneApp .screen.active');
    const currentName = current ? current.id.replace('screen-','') : null;

    // remember where we came from (unless we're going back)
    if(!skipHistory && currentName && currentName !== name){
      screenHistory.push(currentName);
    }

    document.querySelectorAll('#phoneApp .screen').forEach(s=>s.classList.remove('active'));
    document.getElementById('screen-'+name).classList.add('active');
    if(name === 'history') renderTripHistory();
    if(name === 'home') renderHomeExtras();
    if(name === 'tips') renderChecklist();
    if(name === 'settings') resetChangePasswordForm();
    if(name === 'saved') renderSaved();
    if(name === 'planner' && typeof renderPlanner === 'function') renderPlanner();
    if(name === 'traveler' && typeof renderTraveler === 'function') renderTraveler();
  }

  function goBack(){
    const previous = screenHistory.pop() || 'home';   // 'home' if there's nothing saved
    showScreen(previous, true);                        // true = don't record this move
  }

  // ============ MESSAGES ============
  function showError(elId, msg){
    const el = document.getElementById(elId);
    el.textContent = msg;
    el.classList.add('show');
  }
  function clearError(elId){
    const el = document.getElementById(elId);
    el.textContent = '';
    el.classList.remove('show');
  }
  // same idea as showError, used for green "success" messages
  function showSuccess(elId, msg){
    showError(elId, msg);
  }

  // ============ CHANGE PASSWORD (talks to Django) ============
  // Two steps: the passwords are checked and a code is emailed (step 1), then the code saves it (step 2).
  function showPasswordStep(step){
    document.getElementById('cp-step1').hidden = step !== 1;
    document.getElementById('cp-step2').hidden = step !== 2;
  }
  function resetChangePasswordForm(){
    ['cp-current','cp-new','cp-confirm','cp-code'].forEach(id=>{
      const el = document.getElementById(id);
      if(el) el.value = '';
    });
    clearError('cp-error');
    clearError('cp-otp-error');
    clearError('cp-success');
    stopResendCountdown();
    showPasswordStep(1);
  }

  let resendTimer = null;
  function stopResendCountdown(){
    clearTimeout(resendTimer);
    const btn = document.getElementById('cp-resend');
    if(btn){ btn.disabled = false; btn.textContent = 'Send a new code'; }
  }
  function startResendCountdown(seconds){
    const btn = document.getElementById('cp-resend');
    clearTimeout(resendTimer);
    const tick = () => {
      if(seconds > 0){ btn.disabled = true; btn.textContent = `Send a new code (${seconds}s)`; seconds -= 1; resendTimer = setTimeout(tick, 1000); }
      else stopResendCountdown();
    };
    tick();
  }

  async function postPassword(fields){
    const res = await fetch(CHANGE_PASSWORD_URL, {
      method: 'POST',
      headers: { 'X-CSRFToken': CSRF_TOKEN },
      body: new URLSearchParams(fields)
    });
    return res.json();
  }

  let changingPassword = false;   // ignore extra clicks while a request is on its way
  async function handleChangePassword(){
    if(changingPassword) return;
    clearError('cp-error');
    clearError('cp-success');

    const current = document.getElementById('cp-current').value;
    const newPw = document.getElementById('cp-new').value;
    const confirmPw = document.getElementById('cp-confirm').value;

    if(!current || !newPw || !confirmPw){
      showError('cp-error', 'Please fill in every field.');
      return;
    }
    if(newPw !== confirmPw){
      showError('cp-error', 'New passwords do not match.');
      return;
    }

    changingPassword = true;
    const btn = document.getElementById('cp-submit');
    btn.disabled = true; btn.textContent = 'Sending code…';
    try{
      const data = await postPassword({ current: current, new: newPw, confirm: confirmPw });
      if(!data.ok){
        showError('cp-error', data.error);
        return;
      }
      // the passwords stay in step 1's boxes only until the code is checked; clear them now
      ['cp-current','cp-new','cp-confirm'].forEach(id => { document.getElementById(id).value = ''; });
      document.getElementById('cp-otp-email').textContent = data.email;
      document.getElementById('cp-code').value = '';
      clearError('cp-otp-error');
      showPasswordStep(2);
      startResendCountdown(60);
      document.getElementById('cp-code').focus();
    }catch(e){
      showError('cp-error', 'Something went wrong. Please try again.');
    }finally{
      changingPassword = false;
      btn.disabled = false; btn.textContent = 'Update password';
    }
  }

  async function verifyPasswordCode(){
    if(changingPassword) return;
    clearError('cp-otp-error');
    const code = document.getElementById('cp-code').value.replace(/\D/g, '');
    if(code.length !== 6){
      showError('cp-otp-error', 'Enter the 6-digit code from the email.');
      return;
    }
    changingPassword = true;
    const btn = document.getElementById('cp-verify');
    btn.disabled = true;
    try{
      const data = await postPassword({ action: 'verify', code: code });
      if(!data.ok){
        showError('cp-otp-error', data.error);
        if(/expired|start again|fill in the form/i.test(data.error) && !/new code/i.test(data.error)){
          setTimeout(resetChangePasswordForm, 2500);
        }
        return;
      }
      resetChangePasswordForm();
      showSuccess('cp-success', 'Password updated.');
    }catch(e){
      showError('cp-otp-error', 'Something went wrong. Please try again.');
    }finally{
      changingPassword = false;
      btn.disabled = false;
    }
  }

  async function resendPasswordCode(){
    if(changingPassword) return;
    clearError('cp-otp-error');
    changingPassword = true;
    try{
      const data = await postPassword({ action: 'resend' });
      if(!data.ok){ showError('cp-otp-error', data.error); return; }
      document.getElementById('cp-code').value = '';
      startResendCountdown(60);
      showSuccess('cp-success', 'We sent a new code to ' + data.email + '.');
    }catch(e){
      showError('cp-otp-error', 'Something went wrong. Please try again.');
    }finally{
      changingPassword = false;
    }
  }

  async function cancelPasswordChange(){
    resetChangePasswordForm();
    try{ await postPassword({ action: 'cancel' }); }catch(e){ /* nothing was changed anyway */ }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const box = document.getElementById('cp-code');
    if(box){
      box.addEventListener('input', () => { box.value = box.value.replace(/\D/g, '').slice(0, 6); });
      box.addEventListener('keydown', e => { if(e.key === 'Enter') verifyPasswordCode(); });
    }
  });

  // ============ SERVER DATA: TRIPS & SAVED DESTINATIONS ============
  // Stored in the database (see core/views.py), so they follow the user to any device.
  let TRIPS = [];
  let SAVED = [];
  let currentDetailKey = null;

  // Changes (POST etc.) that are still on their way to the server. If the same change is sent again
  // before the first one finishes (a double click, a second tap on a slow connection), the caller gets
  // the first request's result instead of sending a duplicate, so no record is created twice.
  const pendingChanges = new Map();

  function apiFetch(url, method, payload){
    if(method === 'GET') return sendApiRequest(url, method, payload);
    const key = method + ' ' + url + ' ' + JSON.stringify(payload === undefined ? null : payload);
    if(pendingChanges.has(key)) return pendingChanges.get(key);
    const request = sendApiRequest(url, method, payload);
    pendingChanges.set(key, request);
    const done = () => pendingChanges.delete(key);
    request.then(done, done);
    return request;
  }

  async function sendApiRequest(url, method, payload){
    const opts = {
      method: method,
      credentials: 'same-origin',
      headers: { 'X-CSRFToken': CSRF_TOKEN, 'Accept': 'application/json' }
    };
    if(payload !== undefined){
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(payload);
    }
    const res = await fetch(url, opts);
    let data = {};
    try{ data = await res.json(); }catch(e){}
    if(!res.ok){
      const err = new Error(data.error || 'Request failed');
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function handleApiError(e){
    if(e && e.status === 401){ window.location.reload(); return; }   // session expired -> login page
    alert((e && e.message) || 'Something went wrong. Please try again.');
  }

  async function loadTrips(){
    try{
      const data = await apiFetch(TRIPS_URL, 'GET');
      TRIPS = Array.isArray(data.trips) ? data.trips : [];
    }catch(e){ if(e.status === 401) window.location.reload(); }
  }

  async function loadSaved(){
    try{
      const data = await apiFetch(SAVED_URL, 'GET');
      SAVED = Array.isArray(data.saved) ? data.saved : [];
    }catch(e){ if(e.status === 401) window.location.reload(); }
  }

  async function deleteTrip(id){
    if(!confirm('Delete this trip?')) return;
    try{
      await apiFetch(TRIP_DELETE_URL.replace('/0/', '/' + id + '/'), 'POST');
      await loadTrips();
      renderTripHistory();
      renderUpcomingTripCard();
    }catch(e){ handleApiError(e); }
  }

  async function toggleSaved(key){
    if(!key) return;
    try{
      const data = await apiFetch(SAVED_URL, 'POST', { key: key });
      if(data.saved){
        SAVED.unshift({ key: key, saved_at: data.saved_at || new Date().toISOString() });
      }else{
        SAVED = SAVED.filter(s => s.key !== key);
      }
      renderSaved();
      updateSaveButton();
    }catch(e){ handleApiError(e); }
  }

  function renderSaved(){
    const list = document.getElementById('saved-list');
    if(!list) return;
    const items = SAVED.filter(s => DEST[s.key]);
    if(items.length === 0){
      list.innerHTML = '<p class="empty-note">No saved destinations yet. Open a destination and tap Save.</p>';
      return;
    }
    list.innerHTML = items.map(s => {
      const d = DEST[s.key];
      const when = new Date(s.saved_at).toLocaleDateString('en-US', { month:'short', day:'numeric', year:'numeric' });
      return `
        <div class="saved-row">
          ${d.img ? `<img src="${d.img}" alt="">` : `<div class="img-ph cat-${d.cat}" style="width:54px;height:54px;border-radius:10px;flex-shrink:0;"></div>`}
          <div class="info"><h4>${escapeHtml(d.name)}</h4><span>${escapeHtml(d.loc.split('\n')[0])} · Saved ${when}</span></div>
          <span class="remove" onclick="toggleSaved('${s.key}')" title="Remove">&#10005;</span>
        </div>`;
    }).join('');
  }

  function updateSaveButton(){
    const btn = document.getElementById('detail-save-btn');
    if(!btn || !currentDetailKey) return;
    const saved = SAVED.some(s => s.key === currentDetailKey);
    btn.textContent = saved ? '♥ Saved' : '♡ Save destination';
    btn.classList.toggle('saved', saved);
  }

  // ============ TRIP PLANNER ============
  function formatDateRange(startStr, endStr){
    const opts = { month:'short', day:'numeric' };
    const start = new Date(startStr + 'T00:00:00');
    const end = new Date(endStr + 'T00:00:00');
    const startLabel = start.toLocaleDateString('en-US', opts);
    const endLabel = end.toLocaleDateString('en-US', { ...opts, year:'numeric' });
    const days = Math.round((end - start) / 86400000) + 1;
    return `${startLabel} – ${endLabel} · ${days} day${days===1?'':'s'}`;
  }

  function renderTripHistory(){
    const list = document.getElementById('trip-history-list');
    if(!list) return;
    if(TRIPS.length === 0){
      list.innerHTML = '<p class="empty-note">No trips yet. Tap + to plan your first one.</p>';
      return;
    }
    list.innerHTML = TRIPS.map(t => `
      <div class="trip-row clickable" onclick="openTrip(${Number(t.id)})">
        <div class="top-line">
          <h4>${escapeHtml(t.name)}</h4>
          <span class="right">
            ${tripCountdown(t) ? `<span class="trip-countdown small">${tripCountdown(t)}</span>` : ''}
            <span class="trip-badge ${t.status}">${t.status === 'upcoming' ? 'Upcoming' : 'Completed'}</span>
            <button class="trip-delete" onclick="event.stopPropagation(); deleteTrip(${Number(t.id)})" aria-label="Delete trip">&#10005;</button>
          </span>
        </div>
        <p>${formatDateRange(t.start, t.end)} · ${escapeHtml(t.destination)} · ${t.travelers} traveler${t.travelers==1?'':'s'}</p>
      </div>
    `).join('');
  }

  function escapeHtml(str){
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  function openPlanTrip(){
    clearError('plan-error');
    document.getElementById('plan-destination').selectedIndex = 0;
    document.getElementById('plan-other-wrap').style.display = 'none';
    document.getElementById('plan-destination-other').value = '';
    document.getElementById('plan-name').value = '';
    document.getElementById('plan-start').value = '';
    document.getElementById('plan-end').value = '';
    document.getElementById('plan-travelers').value = (typeof PROFILE !== 'undefined' && PROFILE && PROFILE.default_travelers) || 1;
    document.getElementById('plan-budget').value = (typeof PROFILE !== 'undefined' && PROFILE && PROFILE.budget_limit) || '';
    fillOriginSelect();
    showScreen('plan-trip');
  }

  document.addEventListener('change', function(e){
    if(e.target && e.target.id === 'plan-destination'){
      document.getElementById('plan-other-wrap').style.display = e.target.value === '__other__' ? 'block' : 'none';
    }
  });

  async function handlePlanTrip(){
    clearError('plan-error');
    const destSelect = document.getElementById('plan-destination').value;
    const destOther = document.getElementById('plan-destination-other').value.trim();
    const destination = destSelect === '__other__' ? destOther : destSelect;
    const destKey = destSelect === '__other__' ? '' : (document.getElementById('plan-destination').selectedOptions[0].dataset.key || '');
    const originKey = document.getElementById('plan-origin').value;
    const budgetRaw = document.getElementById('plan-budget').value;
    const name = document.getElementById('plan-name').value.trim();
    const start = document.getElementById('plan-start').value;
    const end = document.getElementById('plan-end').value;
    const travelers = parseInt(document.getElementById('plan-travelers').value, 10);

    if(!destination){ showError('plan-error', 'Enter a destination.'); return; }
    if(!start || !end){ showError('plan-error', 'Pick a start and end date.'); return; }
    if(new Date(end) < new Date(start)){ showError('plan-error', 'End date must be after the start date.'); return; }
    if(!travelers || travelers < 1){ showError('plan-error', 'Enter at least 1 traveler.'); return; }

    try{
      const created = await apiFetch(TRIPS_URL, 'POST', {
        name: name, destination: destination, destination_key: destKey, start: start, end: end,
        travelers: travelers, origin_key: originKey, budget: budgetRaw === '' ? null : budgetRaw
      });
      await loadTrips();
      renderTripHistory();
      openTrip(created.trip.id, true);   // go straight into the new trip's itinerary
    }catch(e){
      if(e.status === 401){ window.location.reload(); return; }
      showError('plan-error', e.message || 'Could not save the trip. Please try again.');
    }
  }

  // Tips come from the database (managed in the admin area); only Live tips are sent.
  const DAILY_TIPS = JSON.parse(document.getElementById('tips-data').textContent);

  function renderHomeExtras(){
    renderUpcomingTripCard();
    renderHomeTip();
  }

  function renderUpcomingTripCard(){
    renderTripReminder();
    const container = document.getElementById('home-upcoming-trip');
    if(!container) return;
    const trips = TRIPS.filter(t => t.status === 'upcoming');
    if(trips.length === 0){
      container.innerHTML = `
        <div class="upcoming-trip-empty">
          <p>No upcoming trips yet.</p>
          <button onclick="openPlanner()">Plan a Trip</button>
        </div>`;
      return;
    }
    trips.sort((a,b)=> new Date(a.start) - new Date(b.start));
    const next = trips[0];
    const countdown = tripCountdown(next);
    container.innerHTML = `
      <div class="upcoming-trip-card">
        <div class="info">
          ${countdown ? `<span class="trip-countdown${daysUntil(next.start) <= REMINDER_DAYS ? ' soon' : ''}">${countdown}</span>` : ''}
          <h4>${escapeHtml(next.name)}</h4>
          <p>${formatDateRange(next.start, next.end)} · ${escapeHtml(next.destination)}</p>
        </div>
        <button class="view-btn" onclick="openTrip(${Number(next.id)})">View</button>
      </div>`;
  }

  // ============ TRIP COUNTDOWN AND IN-APP REMINDER ============
  // A trip that starts within REMINDER_DAYS (or is happening now) shows a reminder banner on Home.
  // It can be dismissed for the day, and turned off with "Trip reminders" in Settings.
  var REMINDER_DAYS = 7;          // var: the Home card may be drawn before this line runs

  function localDateStr(d = new Date()){
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  // whole days from today to a 'YYYY-MM-DD' date (negative = in the past)
  function daysUntil(dateStr){
    const target = new Date(dateStr + 'T00:00:00');
    const today = new Date(localDateStr() + 'T00:00:00');
    return Math.round((target - today) / 86400000);
  }

  function tripCountdown(t){
    const start = daysUntil(t.start), end = daysUntil(t.end);
    if(end < 0) return '';
    if(start > 1) return `Starts in ${start} days`;
    if(start === 1) return 'Starts tomorrow';
    if(start === 0) return 'Starts today';
    return `Day ${1 - start} of ${end - start + 1}`;
  }

  function reminderDismissKey(){ return 'lakbaytayu_reminder_dismissed_' + CURRENT_USER; }

  function renderTripReminder(){
    const box = document.getElementById('home-reminder');
    if(!box) return;
    const soon = getPrefs().trip_reminders === false ? null :
      TRIPS.filter(t => t.status === 'upcoming' && daysUntil(t.start) <= REMINDER_DAYS)
           .sort((a, b) => a.start.localeCompare(b.start))[0];
    let dismissed = null;
    try{ dismissed = localStorage.getItem(reminderDismissKey()); }catch(e){}
    if(!soon || dismissed === localDateStr() + ':' + soon.id){ box.innerHTML = ''; return; }

    const started = daysUntil(soon.start) <= 0 && daysUntil(soon.start) !== 0;
    const startLabel = new Date(soon.start + 'T00:00:00').toLocaleDateString('en-US', { weekday:'short', month:'short', day:'numeric' });
    const title = started ? 'Enjoy your trip!' : (daysUntil(soon.start) === 0 ? 'Your trip starts today!' : 'Trip coming up');
    const text = started
      ? `${escapeHtml(soon.name)}: ${tripCountdown(soon).toLowerCase()}. Check today's plan in the itinerary.`
      : `${escapeHtml(soon.name)} to ${escapeHtml(soon.destination)} ${tripCountdown(soon).toLowerCase()} (${startLabel}). Check your bookings and packing list.`;
    box.innerHTML = `
      <div class="trip-reminder" role="status">
        <span class="tr-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/></svg></span>
        <div class="tr-text"><b>${title}</b><span>${text}</span></div>
        <div class="tr-actions">
          <button class="tr-btn" onclick="openTrip(${Number(soon.id)})">View trip</button>
          <button class="tr-btn ghost" onclick="showScreen('tips')">Packing list</button>
        </div>
        <button class="tr-close" onclick="dismissTripReminder(${Number(soon.id)})" aria-label="Hide this reminder for today">&#10005;</button>
      </div>`;
  }

  function dismissTripReminder(id){
    try{ localStorage.setItem(reminderDismissKey(), localDateStr() + ':' + id); }catch(e){}
    renderTripReminder();
  }

  function renderHomeTip(){
    const card = document.getElementById('home-tip-card');
    if(!card) return;
    if(DAILY_TIPS.length === 0){            // no live tips: hide the card and its heading
      card.style.display = 'none';
      if(card.previousElementSibling) card.previousElementSibling.style.display = 'none';
      return;
    }
    const tip = DAILY_TIPS[new Date().getDate() % DAILY_TIPS.length];
    card.innerHTML = `<span class="tag">${escapeHtml(tip.tag)}</span><p>${escapeHtml(tip.text)}</p>`;
  }

  // ============ PACKING CHECKLIST ============
  // Packing items come from the database (managed in the admin area); only Live items are sent.
  const PACKING_ITEMS = JSON.parse(document.getElementById('packing-data').textContent);

  function getChecklistKey(){
    const email = CURRENT_USER;
    return email ? 'lakbaytayu_packing_' + email : null;
  }

  function getCheckedItems(){
    const key = getChecklistKey();
    if(!key) return [];
    try{
      const saved = JSON.parse(localStorage.getItem(key)) || [];
      // ignore ticks for items that were deleted or hidden since
      const known = PACKING_ITEMS.map(i => String(i.id));
      return saved.map(String).filter(id => known.includes(id));
    }
    catch(e){ return []; }
  }

  function saveCheckedItems(list){
    const key = getChecklistKey();
    if(!key) return;
    localStorage.setItem(key, JSON.stringify(list));
  }

  function renderChecklist(){
    const container = document.getElementById('packing-checklist');
    const progress = document.getElementById('checklist-progress');
    if(!container) return;
    const checked = getCheckedItems();
    container.innerHTML = PACKING_ITEMS.map(item => `
      <div class="checklist-item ${checked.includes(String(item.id)) ? 'checked' : ''}" onclick="toggleChecklistItem('${item.id}')">
        <div class="check-box"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><path d="M4 12l5 5L20 6"/></svg></div>
        <span>${escapeHtml(item.label)}</span>
      </div>
    `).join('');
    progress.textContent = `${checked.length} of ${PACKING_ITEMS.length} packed`;
  }

  function toggleChecklistItem(id){
    let checked = getCheckedItems();
    if(checked.includes(id)) checked = checked.filter(i => i !== id);
    else checked.push(id);
    saveCheckedItems(checked);
    renderChecklist();
  }

  function resetChecklist(){
    saveCheckedItems([]);
    renderChecklist();
  }

  // Destination content comes from core/destinations.py (one source of truth).
  const DEST = {};
  JSON.parse(document.getElementById('dest-data').textContent).forEach(d => {
    DEST[d.key] = { wiki: d.wiki, imgs: d.imgs || [], key: d.key, name: d.name, place: d.place, cat: d.category, lat: d.lat, lng: d.lng, loc: d.place + '\nPhilippines', img: d.img, about: d.about, chips: d.chips, tips: d.tips, spots: d.spots || [], costs: d.costs || {} };
  });

  function openDetail(key){
    const d = DEST[key];
    const hero = document.querySelector('#screen-detail .detail-hero');
    hero.className = 'detail-hero' + (d.imgs.length ? '' : ' img-ph cat-' + d.cat);
    buildHeroSlides(d);
    // escapeHtml: place names and highlights are typed in by admins, so they must never be read as HTML
    document.getElementById('detail-loc').innerHTML = escapeHtml(d.loc).replace('\n','<br>');
    document.getElementById('detail-name').textContent = d.name;
    document.getElementById('detail-about').textContent = d.about;
    document.getElementById('detail-chips').innerHTML = d.chips.map(c=>`<span class="chip">${escapeHtml(c)}</span>`).join('');
    document.getElementById('detail-tips-text').textContent = d.tips;
    renderDetailSpots(d);
    renderDetailCosts(d);
    currentDetailKey = key;
    updateSaveButton();
    loadLiveInfo(key);
    showScreen('detail');
  }

  // Popular tourist spots of a destination (curated list in core/spots.py), each with a map link
  function spotMapLink(sp){
    return sp.lat != null
      ? `https://www.google.com/maps/search/?api=1&query=${sp.lat},${sp.lng}`
      : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(sp.name)}`;
  }

  function renderDetailSpots(d){
    const label = document.getElementById('detail-spots-label');
    const list = document.getElementById('detail-spots');
    if(!list) return;
    const spots = d.spots || [];
    label.style.display = list.style.display = spots.length ? '' : 'none';
    list.innerHTML = spots.map((sp, i) => `
      <div class="spot-item">
        <span class="spot-num">${i + 1}</span>
        <div class="spot-main"><h5>${escapeHtml(sp.name)} <em>${escapeHtml(sp.kind || '')}</em></h5><span>${escapeHtml(sp.note || '')}</span></div>
        <a class="spot-map" href="${spotMapLink(sp)}" target="_blank" rel="noopener noreferrer" aria-label="Open ${escapeHtml(sp.name)} on the map">Map</a>
      </div>`).join('');
  }

  // Typical costs of a destination (estimates in pesos, core/costs.py)
  function pesoRange(lo, hi){
    const f = n => '₱' + Number(n).toLocaleString('en-PH');
    return Number(lo) === Number(hi) ? f(lo) : f(lo) + '–' + f(hi);
  }

  function renderDetailCosts(d){
    const label = document.getElementById('detail-costs-label');
    const box = document.getElementById('detail-costs');
    if(!box) return;
    const c = d.costs || {};
    if(!c.hotel){ label.style.display = box.style.display = 'none'; return; }
    label.style.display = box.style.display = '';
    const row = (name, value, unit) => `<div class="cost-row"><span>${escapeHtml(name)}</span><b>${value}</b><em>${escapeHtml(unit)}</em></div>`;
    const group = (title, cat) => {
      const items = (c.items || []).filter(it => it.category === cat);
      return items.length ? `<div class="cost-group"><h6>${title}</h6>${items.map(it => row(it.label, pesoRange(it.low, it.high), it.unit)).join('')}</div>` : '';
    };
    box.innerHTML = `
      <div class="cost-group"><h6>Hotels, per room per night</h6>
        ${row('Budget', pesoRange(...c.hotel.budget), 'per night')}
        ${row('Mid-range', pesoRange(...c.hotel.mid), 'per night')}
        ${row('Upscale', pesoRange(...c.hotel.upscale), 'per night')}
        ${row('Food', pesoRange(...c.food), 'per person per day')}
      </div>
      ${group('Getting there and around', 'transport')}
      ${group('Tours and activities', 'activities')}
      ${group('Fees', 'other')}
      <p class="cost-note">Typical prices to help you budget, not quotes. Check the current price with the airline, hotel or tour operator.</p>`;
  }

  // ============ LIVE INFO (Wikipedia + Foursquare, via our server) ============
  function formatDistance(m){
    if(typeof m !== 'number') return '';
    return m < 1000 ? `${Math.round(m / 10) * 10} m away` : `${(m / 1000).toFixed(1)} km away`;
  }

  // Foursquare gives visitor ratings ("Top rated"); OpenStreetMap only lists places ("nearby").
  function labelPlaceLists(source){
    const rated = source !== 'openstreetmap';
    document.getElementById('live-restaurants-label').textContent = rated ? 'Top rated restaurants' : 'Restaurants nearby';
    document.getElementById('live-hotels-label').textContent = rated ? 'Top rated hotels' : 'Hotels nearby';
  }

  function renderPlaceList(elId, items, source){
    const el = document.getElementById(elId);
    if(!items || items.length === 0){
      el.innerHTML = '<p class="empty-note">' + (source === '' ? 'Not available right now. Check your connection and open the place again later.' : 'Nothing found nearby right now.') + '</p>';
      return;
    }
    el.innerHTML = items.map(p => {
      let badge = '';
      if(p.rating !== null && p.rating !== undefined) badge = `<span class="rating" title="Visitor rating out of 10">★ ${Number(p.rating).toFixed(1)}</span>`;
      else if(p.stars) badge = `<span class="rating" title="${Number(p.stars)}-star hotel">${'★'.repeat(Math.min(5, Number(p.stars)))}</span>`;
      const meta = [p.category, p.address].filter(Boolean).map(escapeHtml).join(' · ');
      const dist = formatDistance(p.distance);
      const url = placeMapUrl(p);
      return `<a class="place-item" href="${escapeHtml(url)}" target="_blank" rel="noopener" aria-label="Open ${escapeHtml(p.name)} in Google Maps"><div class="pi-main"><h5>${escapeHtml(p.name)}</h5><span>${meta}</span>${dist ? `<span class="pi-dist">${dist}</span>` : ''}</div>${badge}<span class="pi-map" aria-hidden="true">Map &#8599;</span></a>`;
    }).join('');
  }

  // Google Maps search for the place by name and address (or the destination), which opens its listing
  function placeMapUrl(p){
    const dest = DEST[currentDetailKey];
    const where = p.address || (dest ? dest.name + ', ' + dest.place : '');
    const query = [p.name, where, 'Philippines'].filter(Boolean).join(', ');
    return 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(query);
  }

  async function loadLiveInfo(key){
    const wikiLabel = document.getElementById('live-wiki-label');
    const wiki = document.getElementById('live-wiki');
    wikiLabel.style.display = 'none';
    wiki.textContent = '';
    ['live-restaurants','live-hotels'].forEach(id => {
      document.getElementById(id).innerHTML = '<p class="empty-note">Loading…</p>';
    });
    try{
      const data = await apiFetch(PLACE_INFO_URL.replace('/x/', '/' + encodeURIComponent(key) + '/'), 'GET');
      if(currentDetailKey !== key) return;          // user already opened another destination
      if(data.wikipedia && data.wikipedia.extract){
        wikiLabel.style.display = '';
        wiki.textContent = data.wikipedia.extract;
        if(data.wikipedia.url){
          const a = document.createElement('a');
          a.href = data.wikipedia.url; a.target = '_blank'; a.rel = 'noopener';
          a.textContent = ' Read more';
          wiki.appendChild(a);
        }
      }
      addExtraPhotos(key, data.photos);
      addBrowserPhotos(key, 2 - (data.photos || []).length);   // server could not get them: ask Wikipedia from the browser
      const source = data.places_source || '';
      labelPlaceLists(source);
      renderPlaceList('live-restaurants', data.restaurants, source);
      renderPlaceList('live-hotels', data.hotels, source);
    }catch(e){
      if(e.status === 401){ window.location.reload(); return; }
      if(currentDetailKey !== key) return;
      addBrowserPhotos(key, 2);
      ['live-restaurants','live-hotels'].forEach(id => {
        document.getElementById(id).innerHTML = '<p class="empty-note">Could not load live info. Check your connection.</p>';
      });
    }
  }

  // ============ PLACES SEARCH & FILTER ============
  let placesActiveCat = 'all';

  function setPlacesCat(el){
    placesActiveCat = el.dataset.cat;
    document.querySelectorAll('#places-filters .chip-filter').forEach(c=>c.classList.remove('active'));
    el.classList.add('active');
    filterPlaces();
  }

  function filterPlaces(){
    const query = document.getElementById('places-search').value.trim().toLowerCase();
    const tiles = document.querySelectorAll('#places-grid .place-tile');
    let visibleCount = 0;
    tiles.forEach(tile=>{
      const matchesCat = placesActiveCat === 'all' || tile.dataset.cat === placesActiveCat;
      const matchesQuery = !query || tile.dataset.name.includes(query) || tile.textContent.toLowerCase().includes(query);
      const show = matchesCat && matchesQuery;
      tile.style.display = show ? '' : 'none';
      if(show) visibleCount++;
    });
    document.getElementById('places-empty').style.display = visibleCount === 0 ? 'block' : 'none';
  }

  function toggleDarkMode(el){
    el.classList.toggle('on');
    const isDark = el.classList.contains('on');
    setPref('dark_mode', isDark);
    document.getElementById('phoneApp').classList.toggle('light-mode', !isDark);
  }

  // ============ PREFERENCES (remembered on this device) ============
  const PREFS_KEY = 'lakbaytayu_prefs_' + CURRENT_USER;

  function getPrefs(){
    try{ return JSON.parse(localStorage.getItem(PREFS_KEY)) || {}; }
    catch(e){ return {}; }
  }

  function setPref(name, value){
    const prefs = getPrefs();
    prefs[name] = value;
    try{ localStorage.setItem(PREFS_KEY, JSON.stringify(prefs)); }catch(e){}
  }

  function togglePref(el){
    el.classList.toggle('on');
    setPref(el.dataset.pref, el.classList.contains('on'));
    if(el.dataset.pref === 'trip_reminders') renderTripReminder();
  }

  function applyPrefs(){
    const prefs = getPrefs();
    document.querySelectorAll('[data-pref]').forEach(el => {
      const name = el.dataset.pref;
      if(name in prefs) el.classList.toggle('on', !!prefs[name]);
    });
    const dark = prefs.dark_mode !== false;      // dark by default, as before
    document.getElementById('phoneApp').classList.toggle('light-mode', !dark);
  }

  // ============ PHOTO SLIDESHOWS (crossfade every few seconds, like a Telegram cover) ============
  const SLIDE_MS = 5000;
  const slideTimers = new WeakMap();

  function initSlides(box, delay, onChange){
    const old = slideTimers.get(box);
    if(old){ clearTimeout(old.start); clearInterval(old.tick); slideTimers.delete(box); }
    const imgs = Array.from(box.querySelectorAll('img'));
    if(imgs.length < 2) return;
    if(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    let i = Math.max(0, imgs.findIndex(x => x.classList.contains('active')));
    const state = {};
    state.start = setTimeout(() => {
      state.tick = setInterval(() => {
        if(document.hidden || !box.offsetParent) return;          // hidden tab/screen: wait
        const next = (i + 1) % imgs.length;
        if(!imgs[next].complete || !imgs[next].naturalWidth) return;   // next photo not loaded yet
        imgs[i].classList.remove('active');
        imgs[next].classList.add('active');
        i = next;
        if(onChange) onChange(i);
      }, SLIDE_MS);
    }, delay || 0);
    slideTimers.set(box, state);
  }

  // Detail photos: a sideways-scrolling strip with a visible scroll bar along the bottom of the cover.
  // It still moves on by itself every few seconds, until the visitor scrolls it themselves.
  let galleryTimer = null;

  function syncGalleryDots(){
    const box = document.getElementById('detail-slides');
    const dots = document.getElementById('detail-dots');
    const idx = Math.round(box.scrollLeft / Math.max(1, box.clientWidth));
    Array.from(dots.children).forEach((x, n) => x.classList.toggle('active', n === idx));
    const count = box.children.length;
    document.getElementById('gal-prev').hidden = count < 2 || idx <= 0;
    document.getElementById('gal-next').hidden = count < 2 || idx >= count - 1;
  }

  function galleryStep(dir){
    const box = document.getElementById('detail-slides');
    clearInterval(galleryTimer);                       // the visitor is in charge now
    const idx = Math.round(box.scrollLeft / Math.max(1, box.clientWidth));
    const next = Math.min(box.children.length - 1, Math.max(0, idx + dir));
    box.scrollTo({ left: next * box.clientWidth, behavior: 'smooth' });
  }

  function addGalleryPhoto(url, alt){
    const box = document.getElementById('detail-slides');
    const dots = document.getElementById('detail-dots');
    if(Array.from(box.children).some(im => im.getAttribute('src') === url)) return;
    const im = document.createElement('img');
    const dot = document.createElement('span');
    im.alt = alt || '';
    im.draggable = false;
    im.onerror = () => {
      // sharp 1280px copy not available: try the smaller one before giving up on the photo
      if(!im.dataset.retried && /\/1280px-/.test(im.src)){ im.dataset.retried = '1'; im.src = im.src.replace('/1280px-', '/640px-'); return; }
      im.remove(); dot.remove(); dots.style.display = box.children.length > 1 ? '' : 'none'; syncGalleryDots();
    };
    im.src = url;
    box.appendChild(im);
    dots.appendChild(dot);
    dots.style.display = box.children.length > 1 ? '' : 'none';
    syncGalleryDots();
  }

  function buildHeroSlides(d){
    const box = document.getElementById('detail-slides');
    const dots = document.getElementById('detail-dots');
    clearInterval(galleryTimer);
    box.innerHTML = '';
    dots.innerHTML = '';
    box.scrollLeft = 0;
    d.imgs.forEach((url, n) => addGalleryPhoto(url, n === 0 ? d.name : ''));
    dots.style.display = d.imgs.length > 1 ? '' : 'none';

    if(!box.dataset.wired){
      box.dataset.wired = '1';
      box.addEventListener('scroll', syncGalleryDots, { passive:true });
      // once the visitor takes over, stop moving the photos for them
      ['pointerdown','mousedown','touchstart','wheel','keydown'].forEach(ev =>
        box.addEventListener(ev, () => clearInterval(galleryTimer), { passive:true }));
    }
    if(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    galleryTimer = setInterval(() => {
      const n = box.children.length;
      if(n < 2 || document.hidden || !box.offsetParent) return;
      const next = (Math.round(box.scrollLeft / Math.max(1, box.clientWidth)) + 1) % n;
      box.scrollTo({ left: next * box.clientWidth, behavior: 'smooth' });
    }, SLIDE_MS);
  }

  // ---- photos fetched straight from Wikipedia by the browser (works even when the server can't reach it) ----
  const WIKI_API = 'https://en.wikipedia.org/api/rest_v1/page/';
  const PHOTO_SKIP = /map|flag|seal|logo|coat_of_arms|locator|location|icon|diagram|chart|graph|symbol|emblem|poster|portrait/i;
  const sharper = (src, w) => src.replace(/\/(\d+)px-([^/]+)$/, (m, n, f) => '/' + Math.max(Number(n), w) + 'px-' + f);

  async function browserWikiPhotos(title, limit){
    const res = await fetch(WIKI_API + 'media-list/' + encodeURIComponent(title.replace(/ /g, '_')));
    if(!res.ok) return [];
    const data = await res.json();
    const out = [];
    for(const it of (data.items || [])){
      if(it.type !== 'image' || it.showInGallery === false) continue;
      const name = (it.title || '').toLowerCase();
      if(!/\.(jpe?g|png|webp)$/.test(name) || PHOTO_SKIP.test(name)) continue;
      let src = ((it.srcset || []).slice(-1)[0] || {}).src || '';
      if(src.startsWith('//')) src = 'https:' + src;
      if(!/^https:\/\/(upload|thumb)\.wikimedia\.org\//.test(src)) continue;   // Wikimedia photo hosts only
      src = sharper(src, 1280);
      if(!out.includes(src)) out.push(src);
      if(out.length >= limit) break;
    }
    return out;
  }

  async function addBrowserPhotos(key, count){
    const d = DEST[key];
    if(!d || !d.wiki || count < 1) return;
    try{
      const urls = await browserWikiPhotos(d.wiki, count);
      addExtraPhotos(key, urls);
    }catch(e){ /* offline: the page just keeps the photos it has */ }
  }

  // Places-tab tiles that have no local photo: borrow the Wikipedia cover photo (one still picture, no fading)
  async function fillTilePhotos(){
    let cache = {};
    try{ cache = JSON.parse(localStorage.getItem('lakbaytayu_tile_photos') || '{}'); }catch(e){}
    const put = (tile, url) => {
      const ph = tile.querySelector('.img-ph');
      if(!ph || !url) return;
      const box = document.createElement('div');
      box.className = 'slides';
      const im = document.createElement('img');
      im.className = 'active'; im.alt = tile.dataset.name; im.loading = 'lazy';
      im.onerror = () => { if(/\/640px-/.test(im.src) && !im.dataset.retried){ im.dataset.retried = '1'; im.src = im.src.replace('/640px-', '/320px-'); } else { box.remove(); tile.prepend(ph); } };
      im.src = url;
      box.appendChild(im);
      ph.replaceWith(box);
    };
    for(const tile of document.querySelectorAll('#places-grid .place-tile')){
      if(!tile.querySelector('.img-ph') || !tile.dataset.wiki) continue;
      const key = tile.dataset.name;
      if(cache[key]){ put(tile, cache[key]); continue; }
      try{
        const res = await fetch(WIKI_API + 'summary/' + encodeURIComponent(tile.dataset.wiki.replace(/ /g, '_')));
        if(!res.ok) continue;
        const data = await res.json();
        const src = data.thumbnail && data.thumbnail.source;
        if(!src || !/\.(jpe?g|png|webp)(\/|$)/i.test(src)) continue;
        const url = sharper(src, 640);
        cache[key] = url;
        put(tile, url);
      }catch(e){ /* keep the coloured placeholder */ }
    }
    try{ localStorage.setItem('lakbaytayu_tile_photos', JSON.stringify(cache)); }catch(e){}
  }

  // photos that arrive from the server (2 extra per place) join the same strip
  function addExtraPhotos(key, urls){
    if(currentDetailKey !== key || !urls || !urls.length) return;
    const d = DEST[key];
    const hero = document.querySelector('#screen-detail .detail-hero');
    hero.classList.remove('img-ph', 'cat-' + d.cat);      // a place with no local photo gets a real cover now
    urls.forEach(u => addGalleryPhoto(u, d.name));
  }

 

  // ============ START UP ============
  fillTilePhotos();
  applyPrefs();
  showScreen('home');
  Promise.all([loadTrips(), loadSaved(), (typeof loadProfile === 'function' ? loadProfile() : null)]).then(() => {
    renderHomeExtras();
    renderTripHistory();
    renderSaved();
  });
