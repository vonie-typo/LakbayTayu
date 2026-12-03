/* LakbayTayu PH trip planner: traveler profile, itinerary, map & route, bookings, budget.
   Loaded after script.js, so it can use apiFetch, showScreen, escapeHtml, DEST, TRIPS, etc.
   All data lives on the server (see core/views.py); every change returns the whole trip again. */

const CFG = JSON.parse(document.getElementById('planner-config').textContent);
let PROFILE = null;          // the traveler profile
let TRIP = null;             // the open trip: { trip, items, bookings, members, expenses, summary, settlement }
let tripTab = 'itinerary';
let selectedDay = null;      // ISO date shown in the itinerary
let FORM = null;             // the inline form that is open: { kind: 'item'|'booking'|'expense', id: number|null }
let formPlace = null;        // place picked for an itinerary item: { name, lat, lng }
let placeResults = [];

// ------------------------------------------------------------------ small helpers
function escapeAttr(str){
  return escapeHtml(String(str == null ? '' : str)).replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function pad2(n){ return String(n).padStart(2, '0'); }
function isoDate(d){ return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()); }
function money(n){
  if(n === null || n === undefined) return '–';
  const v = Number(n);
  return '₱' + v.toLocaleString('en-PH', { minimumFractionDigits: v % 1 ? 2 : 0, maximumFractionDigits: 2 });
}
function fmtTime(t){
  if(!t) return '';
  const [h, m] = t.split(':').map(Number);
  return ((h % 12) || 12) + ':' + pad2(m) + ' ' + (h >= 12 ? 'PM' : 'AM');
}
function fmtShort(iso){
  return new Date(iso + 'T00:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}
function fmtLong(iso){
  return new Date(iso + 'T00:00:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
}
function tripDays(){
  const out = [];
  const d = new Date(TRIP.trip.start + 'T00:00:00');
  const end = new Date(TRIP.trip.end + 'T00:00:00');
  while(d <= end && out.length < 120){ out.push(isoDate(d)); d.setDate(d.getDate() + 1); }
  return out;
}
function memberName(id){
  const m = TRIP.members.find(x => x.id === id);
  return m ? m.name : 'Someone';
}
function addHour(t){
  const [h, m] = t.split(':').map(Number);
  return pad2(Math.min(h + 1, 23)) + ':' + pad2(m);
}
function setVal(id, value){ const el = document.getElementById(id); if(el) el.value = value == null ? '' : value; }
function getVal(id){ const el = document.getElementById(id); return el ? el.value.trim() : ''; }
function formError(msg){
  const el = document.getElementById('form-error');
  if(!el) return alert(msg);
  el.textContent = msg;
  el.classList.add('show');
}

// ------------------------------------------------------------------ profile (load / hub / editor)
async function loadProfile(){
  try{
    const data = await apiFetch(PROFILE_URL, 'GET');
    PROFILE = data.profile;
  }catch(e){ if(e.status === 401) window.location.reload(); }
  return PROFILE;
}

function dietLabels(keys){
  return keys.map(k => (CFG.dietary.find(d => d.key === k) || { label: k }).label);
}

function openPlanner(){ showScreen('planner'); }

function renderPlanner(){
  paintPlanner();
  Promise.all([loadTrips(), loadProfile()]).then(paintPlanner);
}

function paintPlanner(){
  const card = document.getElementById('planner-profile-card');
  const list = document.getElementById('planner-trips');
  if(!card || !list) return;

  if(PROFILE){
    const bits = [];
    bits.push(`<span class="chip">${escapeHtml(CFG.paces.find(p => p.key === PROFILE.pace).label)} pace</span>`);
    if(PROFILE.budget_limit != null) bits.push(`<span class="chip">Budget ${money(PROFILE.budget_limit)}</span>`);
    dietLabels(PROFILE.dietary).forEach(l => bits.push(`<span class="chip">${escapeHtml(l)}</span>`));
    card.innerHTML = `
      <div class="profile-summary">
        <div class="ps-top"><h4>Traveler profile</h4><button class="mini-btn" onclick="openTraveler()">Edit</button></div>
        <div class="chip-row">${bits.join('')}</div>
      </div>`;
  }else{
    card.innerHTML = '';
  }

  if(TRIPS.length === 0){
    list.innerHTML = '<p class="empty-note">No trips yet. Tap "Plan a new trip" to start your first itinerary.</p>';
    return;
  }
  const upcoming = TRIPS.filter(t => t.status === 'upcoming').sort((a, b) => a.start.localeCompare(b.start));
  const past = TRIPS.filter(t => t.status === 'completed');
  const row = t => `
    <div class="trip-row clickable" onclick="openTrip(${Number(t.id)})">
      <div class="top-line"><h4>${escapeHtml(t.name)}</h4><span class="right">${tripCountdown(t) ? `<span class="trip-countdown small">${tripCountdown(t)}</span>` : ''}<span class="trip-badge ${t.status}">${t.status === 'upcoming' ? 'Upcoming' : 'Completed'}</span></span></div>
      <p>${formatDateRange(t.start, t.end)} · ${escapeHtml(t.destination)}</p>
      ${t.budget != null || t.spent ? `<p class="sub">${t.spent ? 'Spent ' + money(t.spent) : ''}${t.spent && t.budget != null ? ' of ' : ''}${t.budget != null ? (t.spent ? '' : 'Budget ') + money(t.budget) : ''}</p>` : ''}
    </div>`;
  list.innerHTML = upcoming.map(row).join('') +
    (past.length ? '<div class="sub-title">Past trips</div>' + past.map(row).join('') : '');
}

function openTraveler(){ showScreen('traveler'); }

function renderChipSelect(elId, options, selected, multi){
  const el = document.getElementById(elId);
  el.dataset.multi = multi ? '1' : '';
  el.innerHTML = options.map(o =>
    `<span class="opt ${selected.includes(o.key) ? 'on' : ''}" data-key="${escapeAttr(o.key)}">${escapeHtml(o.label)}</span>`).join('');
}
function readChipSelect(elId){
  return Array.from(document.querySelectorAll('#' + elId + ' .opt.on')).map(e => e.dataset.key);
}
document.addEventListener('click', function(e){
  const opt = e.target.closest && e.target.closest('.chip-select .opt');
  if(!opt) return;
  const box = opt.parentElement;
  if(box.dataset.multi){ opt.classList.toggle('on'); }
  else{ box.querySelectorAll('.opt').forEach(o => o.classList.remove('on')); opt.classList.add('on'); }
});

async function renderTraveler(){
  if(!PROFILE) await loadProfile();
  if(!PROFILE) return;
  clearError('tp-error'); clearError('tp-success');
  setVal('tp-home', PROFILE.home_city);
  setVal('tp-travelers', PROFILE.default_travelers);
  setVal('tp-budget', PROFILE.budget_limit);
  setVal('tp-diet-notes', PROFILE.dietary_notes);
  setVal('tp-notes', PROFILE.travel_notes);
  renderChipSelect('tp-pace', CFG.paces, [PROFILE.pace], false);
  renderChipSelect('tp-dietary', CFG.dietary, PROFILE.dietary, true);
  renderChipSelect('tp-interests', CFG.interests, PROFILE.interests, true);

  const past = TRIPS.filter(t => t.status === 'completed');
  document.getElementById('tp-past-trips').innerHTML = past.length === 0
    ? '<p class="empty-note" style="padding:0 20px 10px;">Finished trips will appear here with what you spent.</p>'
    : past.map(t => `
      <div class="trip-row clickable" onclick="openTrip(${Number(t.id)})">
        <div class="top-line"><h4>${escapeHtml(t.name)}</h4></div>
        <p>${formatDateRange(t.start, t.end)} · ${escapeHtml(t.destination)}${t.spent ? ' · Spent ' + money(t.spent) : ''}</p>
      </div>`).join('');
}

async function saveTraveler(){
  clearError('tp-error'); clearError('tp-success');
  const pace = readChipSelect('tp-pace')[0] || 'balanced';
  const payload = {
    home_city: getVal('tp-home'),
    default_travelers: parseInt(getVal('tp-travelers'), 10) || 1,
    budget_limit: getVal('tp-budget') === '' ? null : getVal('tp-budget'),
    pace: pace,
    dietary: readChipSelect('tp-dietary'),
    dietary_notes: getVal('tp-diet-notes'),
    interests: readChipSelect('tp-interests'),
    travel_notes: getVal('tp-notes')
  };
  try{
    const data = await apiFetch(PROFILE_URL, 'POST', payload);
    PROFILE = data.profile;
    showSuccess('tp-success', 'Profile saved.');
  }catch(e){
    if(e.status === 401){ window.location.reload(); return; }
    showError('tp-error', e.message || 'Could not save your profile.');
  }
}

function fillOriginSelect(){
  const sel = document.getElementById('plan-origin');
  if(!sel) return;
  sel.innerHTML = '<option value="">Not set</option>' +
    CFG.gateways.map(g => `<option value="${escapeAttr(g.key)}">${escapeHtml(g.name)}</option>`).join('');
  const home = ((PROFILE && PROFILE.home_city) || '').toLowerCase();
  const guess = CFG.gateways.find(g => home && home.includes(g.key));
  if(guess) sel.value = guess.key;
}

// ------------------------------------------------------------------ open a trip
async function openTrip(id, isNew){
  try{
    TRIP = await apiFetch(TRIPS_URL + Number(id) + '/', 'GET');
  }catch(e){ handleApiError(e); return; }
  if(!PROFILE) await loadProfile();
  const days = tripDays();
  const today = isoDate(new Date());
  selectedDay = days.includes(today) ? today : days[0];
  tripTab = 'itinerary';
  FORM = null; formPlace = null; placeResults = [];
  mapDay = 'all'; mapMode = 'driving';
  if(isNew === true) screenHistory = screenHistory.filter(n => n !== 'plan-trip');
  WEATHER = null;
  showScreen('trip');
  renderTrip();
  loadWeather();
  loadCyclones();
}

function renderTrip(){
  if(!TRIP) return;
  const t = TRIP.trip;
  document.getElementById('trip-title').textContent = t.name;

  const chips = [`<span class="chip">${formatDateRange(t.start, t.end)}</span>`,
                 `<span class="chip">${escapeHtml(t.destination)}</span>`,
                 `<span class="chip">${t.travelers} traveler${t.travelers === 1 ? '' : 's'}</span>`];
  if(PROFILE){
    chips.push(`<span class="chip">${escapeHtml(CFG.paces.find(p => p.key === PROFILE.pace).label)} pace</span>`);
    if(PROFILE.dietary.length) chips.push(`<span class="chip diet">Food: ${escapeHtml(dietLabels(PROFILE.dietary).join(', '))}</span>`);
  }
  if(t.ended_early) chips.push('<span class="chip ended">Ended early</span>');
  // "End trip early" only while the trip is in progress (it has started and is not completed yet)
  const inProgress = t.status === 'upcoming' && t.start <= isoDate(new Date());
  const printUrl = TRIP_PRINT_URL.replace('/0/', '/' + t.id + '/');
  document.getElementById('trip-header').innerHTML = `<div class="chip-row trip-head-chips">${chips.join('')}${
    inProgress ? '<button class="end-trip-btn" onclick="endTripEarly()">End trip early</button>' : ''}<a class="print-trip-btn" href="${printUrl}" target="_blank" rel="noopener">&#128424; Print itinerary</a></div>
    <div id="trip-alerts"></div>`;
  paintCycloneAlert();

  document.querySelectorAll('#trip-tabs span').forEach(s => s.classList.toggle('active', s.dataset.tab === tripTab));
  document.querySelectorAll('.trip-pane').forEach(p => p.classList.toggle('active', p.id === 'pane-' + tripTab));
  renderItinerary();
  renderBookings();
  renderBudget();
  if(tripTab === 'map') renderMap();
}

function setTripTab(tab){
  tripTab = tab;
  FORM = null;
  renderTrip();
}

// calls the API, swaps in the fresh trip data, redraws; returns true on success
async function endTripEarly(){
  const t = TRIP.trip;
  if(!confirm(`End "${t.name}" today? It will be marked Completed and move to Past trips. ` +
              'Activities planned after today stay saved but no longer show in the itinerary.')) return;
  const ok = await tripCall('update/', { end_early: true });
  if(ok) renderTripReminder();
}

async function tripCall(path, payload){
  try{
    const data = await apiFetch(TRIPS_URL + TRIP.trip.id + '/' + path, 'POST', payload);
    TRIP = data;
    FORM = null; formPlace = null; placeResults = [];
    loadTrips();                      // keeps the trip lists (spent totals, names) fresh
    renderTrip();
    return true;
  }catch(e){
    if(e.status === 401){ window.location.reload(); return false; }
    formError(e.message || 'Something went wrong.');
    return false;
  }
}

// ------------------------------------------------------------------ itinerary
function selectDay(iso){ selectedDay = iso; FORM = null; renderItinerary(); }

function itemsFor(day){ return TRIP.items.filter(i => i.day === day); }

function renderItinerary(){
  const pane = document.getElementById('pane-itinerary');
  const days = tripDays();
  const dayChips = days.map((d, idx) =>
    `<span class="day-chip ${d === selectedDay ? 'active' : ''}" onclick="selectDay('${d}')"><b>Day ${idx + 1}</b>${fmtShort(d)}${itemsFor(d).length ? ' · ' + itemsFor(d).length : ''}<i class="dc-wx" data-day="${d}"></i></span>`).join('');

  const items = itemsFor(selectedDay);
  const pace = PROFILE ? PROFILE.pace : 'balanced';
  const limit = CFG.pace_limits[pace];
  const paceLabel = CFG.paces.find(p => p.key === pace).label.toLowerCase();
  let hint = '';
  if(items.length > limit){
    hint = `<p class="pace-hint warn">That is more than a ${paceLabel} day usually fits (about ${limit} activities).</p>`;
  }else{
    hint = `<p class="pace-hint">${items.length} of about ${limit} activities for a ${paceLabel} pace.</p>`;
  }

  let prevEnd = null;
  const rows = items.map(i => {
    const overlap = prevEnd && i.start_time < prevEnd;
    prevEnd = i.end_time || i.start_time;
    return `
      <div class="it-row">
        <div class="it-time">${fmtTime(i.start_time)}${i.end_time ? '<span>' + fmtTime(i.end_time) + '</span>' : ''}</div>
        <div class="it-body">
          <h4>${escapeHtml(i.title)}</h4>
          ${i.location_name ? `<p>&#128205; ${escapeHtml(i.location_name)}</p>` : '<p class="muted">No map pin</p>'}
          ${i.notes ? `<p class="note">${escapeHtml(i.notes)}</p>` : ''}
          ${overlap ? '<p class="warn-text">Overlaps the activity before it</p>' : ''}
        </div>
        <div class="row-actions">
          <button onclick="showItemForm(${i.id})" aria-label="Edit">&#9998;</button>
          <button onclick="deleteItem(${i.id})" aria-label="Delete">&#10005;</button>
        </div>
      </div>`;
  }).join('');

  pane.innerHTML = `
    <div class="day-strip">${dayChips}</div>
    <div class="day-head"><h4>${fmtLong(selectedDay)}</h4><button class="mini-btn" onclick="showItemForm(null)">+ Add activity</button></div>
    <div id="day-weather" aria-live="polite"></div>
    ${hint}
    <div id="item-form-slot"></div>
    ${rows || '<p class="empty-note" style="padding:6px 0 14px;">Nothing planned for this day yet.</p>'}`;

  paintWeather();
  if(FORM && FORM.kind === 'item') drawItemForm();
}

// ------------------------------------------------------------------ weather forecast (Open-Meteo, through the server)
let WEATHER = null;          // { tripId, days: {iso: day}, note, season, available, error, loading }

async function loadWeather(){
  const id = TRIP.trip.id;
  WEATHER = { tripId: id, loading: true, days: {} };
  paintWeather();
  try{
    const data = await apiFetch(TRIPS_URL + id + '/weather/', 'GET');
    if(!TRIP || TRIP.trip.id !== id) return;
    WEATHER = Object.assign({ tripId: id }, data);
  }catch(e){
    if(!TRIP || TRIP.trip.id !== id) return;
    WEATHER = { tripId: id, days: {}, error: true, note: 'The weather forecast could not be loaded right now.' };
  }
  paintWeather();
}

// fills the weather spots of the itinerary without redrawing it (so an open form keeps what was typed)
function paintWeather(){
  const box = document.getElementById('day-weather');
  if(!box || !TRIP) return;
  const w = WEATHER && WEATHER.tripId === TRIP.trip.id ? WEATHER : null;
  document.querySelectorAll('.dc-wx').forEach(el => {
    const day = w && w.days[el.dataset.day];
    el.textContent = day ? `${day.icon} ${day.max}°` : '';
    el.title = day ? `${day.text}, ${day.min}–${day.max}°C` : '';
    el.classList.toggle('alert', !!(day && day.warnings.length));
  });
  if(!w || w.loading){ box.innerHTML = '<div class="wx-card wx-quiet">Loading the weather forecast…</div>'; return; }
  const day = w.days[selectedDay];
  if(day){
    const facts = [];
    if(day.rain_chance !== null) facts.push(`Rain ${day.rain_chance}%`);
    if(day.rain_mm) facts.push(`${day.rain_mm} mm`);
    if(day.wind !== null) facts.push(`Wind ${day.wind} km/h`);
    box.innerHTML = `
      <div class="wx-card${day.warnings.length ? ' has-alert' : ''}">
        <span class="wx-icon" aria-hidden="true">${day.icon}</span>
        <div class="wx-main">
          <b>${escapeHtml(day.text)} · ${day.min}–${day.max}°C</b>
          <span>${facts.join(' · ')}</span>
        </div>
      </div>
      ${day.warnings.map(x => `<p class="wx-warn ${x.level}">${x.level === 'storm' ? '&#9888;&#65039;' : '&#9748;'} ${escapeHtml(x.text)}</p>`).join('')}`;
    return;
  }
  const lines = [];
  if(w.note) lines.push(escapeHtml(w.note));
  if(w.season && !w.error && TRIP.trip.status !== 'completed') lines.push(escapeHtml(w.season));
  box.innerHTML = lines.length ? `<div class="wx-card wx-quiet"><span class="wx-icon" aria-hidden="true">&#127780;&#65039;</span><div class="wx-main"><span>${lines.join('<br>')}</span></div></div>` : '';
}

// ------------------------------------------------------------------ typhoon alerts (GDACS, read straight from the browser)
// PythonAnywhere cannot reach GDACS, but GDACS allows browsers to read it, so the page asks it directly.
const CYCLONE_URL = 'https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?eventlist=TC';
const PAR_BOX = { latMin: 4, latMax: 25, lngMin: 114, lngMax: 135 };   // about PAGASA's area of responsibility
let CYCLONES = null;           // [] = none active; null = not loaded (or could not be loaded)
let cyclonesAt = 0;

function cycloneNearPhilippines(f){
  const p = f.properties || {};
  const ended = Date.parse((p.todate || '') + 'Z');
  const active = p.iscurrent === 'true' || p.iscurrent === true || (ended && Date.now() - ended < 36 * 3600 * 1000);
  if(!active) return false;
  const [lng, lat] = (f.geometry && f.geometry.coordinates) || [];
  const inBox = lat >= PAR_BOX.latMin && lat <= PAR_BOX.latMax && lng >= PAR_BOX.lngMin && lng <= PAR_BOX.lngMax;
  const hitsPH = (p.affectedcountries || []).some(c => c.iso3 === 'PHL');
  return inBox || hitsPH;
}

async function loadCyclones(){
  if(CYCLONES && Date.now() - cyclonesAt < 30 * 60 * 1000){ paintCycloneAlert(); return; }
  try{
    const res = await fetch(CYCLONE_URL, { credentials: 'omit', headers: { 'Accept': 'application/json' } });
    if(!res.ok) throw new Error('GDACS ' + res.status);
    const data = await res.json();
    CYCLONES = (data.features || []).filter(cycloneNearPhilippines).map(f => ({
      name: (f.properties.eventname || f.properties.name || 'Tropical cyclone').replace(/-\d+$/, ''),
      level: f.properties.alertlevel || '',
      wind: (f.properties.severitydata || {}).severitytext || '',
      report: (f.properties.url || {}).report || 'https://www.gdacs.org/',
    }));
    cyclonesAt = Date.now();
  }catch(e){
    CYCLONES = null;            // no alert box when GDACS cannot be reached; the forecast still warns about storm winds
  }
  paintCycloneAlert();
}

function paintCycloneAlert(){
  const box = document.getElementById('trip-alerts');
  if(!box || !TRIP) return;
  if(!CYCLONES || !CYCLONES.length || TRIP.trip.status === 'completed'){ box.innerHTML = ''; return; }
  box.innerHTML = CYCLONES.map(c => `
    <div class="typhoon-alert" role="alert">
      <b>&#127744; Typhoon alert: ${escapeHtml(c.name)} is in or near the Philippines</b>
      <span>${c.wind ? escapeHtml(c.wind) + '. ' : ''}Check PAGASA for wind signals in ${escapeHtml(TRIP.trip.destination)} before you travel; ferries and flights may be cancelled.</span>
      <span class="ta-links"><a href="https://www.pagasa.dost.gov.ph/tropical-cyclone/severe-weather-bulletin" target="_blank" rel="noopener">PAGASA bulletin &#8599;</a>
      <a href="${escapeAttr(c.report)}" target="_blank" rel="noopener">GDACS report &#8599;</a></span>
    </div>`).join('');
}

function showItemForm(id){
  FORM = { kind: 'item', id: id };
  const item = id ? TRIP.items.find(i => i.id === id) : null;
  formPlace = item && item.lat != null ? { name: item.location_name, lat: item.lat, lng: item.lng } : null;
  placeResults = [];
  drawItemForm();
}

function drawItemForm(){
  const slot = document.getElementById('item-form-slot');
  if(!slot) return;
  const item = FORM.id ? TRIP.items.find(i => i.id === FORM.id) : null;
  const dest = TRIP.trip.destination_key ? DEST[TRIP.trip.destination_key] : null;
  const ideas = dest ? dest.chips.map((c, i) => `<span class="chip idea" onclick="useIdea(${i})">${escapeHtml(c)}</span>`).join('') : '';
  const spots = dest && dest.spots && dest.spots.length
    ? dest.spots.map((sp, i) => `<span class="chip idea spot" onclick="useSpot(${i})">&#128205; ${escapeHtml(sp.name)}</span>`).join('') : '';
  const prior = itemsFor(selectedDay).slice(-1)[0];
  const startDefault = item ? item.start_time : (prior ? (prior.end_time || addHour(prior.start_time)) : '09:00');
  const dayOptions = tripDays().map(d => `<option value="${d}">${fmtLong(d)}</option>`).join('');

  slot.innerHTML = `
    <div class="inline-form">
      <h4>${item ? 'Edit activity' : 'New activity'}</h4>
      ${ideas ? `<div class="ideas-label">Ideas for ${escapeHtml(dest.name)}</div><div class="chip-row ideas">${ideas}</div>` : ''}
      ${spots ? `<div class="ideas-label">Popular tourist spots in ${escapeHtml(dest.name)} <span>tap one to fill in the activity and its place on the map</span></div><div class="chip-row ideas spots">${spots}</div>` : ''}
      <div class="field"><label>WHAT</label><input type="text" id="f-title" maxlength="120" placeholder="e.g. Island hopping"></div>
      <div class="field"><label>DAY</label><select id="f-day">${dayOptions}</select></div>
      <div class="two-col">
        <div class="field"><label>START</label><input type="time" id="f-start"></div>
        <div class="field"><label>END (OPTIONAL)</label><input type="time" id="f-end"></div>
      </div>
      <div class="field"><label>PLACE (FOR THE MAP)</label>
        <div class="search-row"><input type="text" id="f-place" placeholder="Search a place, e.g. Puka Shell Beach"><button class="mini-btn" type="button" onclick="searchPlace()">Find</button></div>
        <div id="place-picked"></div>
        <div id="place-results"></div>
      </div>
      <div class="field"><label>NOTES</label><input type="text" id="f-notes" maxlength="300" placeholder="e.g. bring cash, meet at the pier"></div>
      <div class="auth-error" id="form-error"></div>
      <div class="form-actions">
        <button class="btn-primary small" onclick="saveItem()">Save</button>
        <button class="btn-ghost" onclick="closeForm()">Cancel</button>
      </div>
    </div>`;
  setVal('f-title', item ? item.title : '');
  setVal('f-day', item ? item.day : selectedDay);
  setVal('f-start', startDefault);
  setVal('f-end', item ? item.end_time : '');
  setVal('f-notes', item ? item.notes : '');
  drawPlacePicked();
}

// A popular tourist spot fills in the activity, its place (so it gets a pin on the map) and, if empty, the notes.
function useSpot(i){
  const dest = TRIP.trip.destination_key ? DEST[TRIP.trip.destination_key] : null;
  const sp = dest && dest.spots && dest.spots[i];
  if(!sp) return;
  setVal('f-title', 'Visit ' + sp.name);
  if(sp.lat != null) formPlace = { name: sp.name, lat: sp.lat, lng: sp.lng };
  if(!getVal('f-notes') && sp.note) setVal('f-notes', sp.note);
  drawPlacePicked();
  document.querySelectorAll('.chip.spot').forEach((el, n) => el.classList.toggle('picked', n === i));
}

function closeForm(){ FORM = null; formPlace = null; placeResults = []; renderTrip(); }

function useIdea(i){
  const dest = DEST[TRIP.trip.destination_key];
  if(dest && dest.chips[i]) setVal('f-title', dest.chips[i]);
}

function drawPlacePicked(){
  const el = document.getElementById('place-picked');
  if(!el) return;
  el.innerHTML = formPlace
    ? `<div class="picked">&#128205; ${escapeHtml(formPlace.name)} <span onclick="clearPlace()">&#10005;</span></div>`
    : '';
}
function clearPlace(){ formPlace = null; drawPlacePicked(); }

// Place search uses OpenStreetMap's free Nominatim service, straight from the browser.
async function searchPlace(){
  const q = getVal('f-place');
  const out = document.getElementById('place-results');
  if(q.length < 3){ out.innerHTML = '<p class="hint">Type at least 3 letters.</p>'; return; }
  out.innerHTML = '<p class="hint">Searching…</p>';
  const d = TRIP.trip.dest;
  let url = 'https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&countrycodes=ph&q=' + encodeURIComponent(q);
  if(d) url += `&viewbox=${d.lng - 1.5},${d.lat + 1.5},${d.lng + 1.5},${d.lat - 1.5}`;   // prefer results near the destination
  try{
    const res = await fetch(url, { headers: { 'Accept': 'application/json' } });
    if(!res.ok) throw new Error('bad status');
    const data = await res.json();
    placeResults = data.map(r => ({ name: r.display_name.split(',').slice(0, 3).join(',').trim(), lat: Number(r.lat), lng: Number(r.lon) }));
    out.innerHTML = placeResults.length
      ? placeResults.map((p, i) => `<div class="result" onclick="pickPlace(${i})">${escapeHtml(p.name)}</div>`).join('')
      : '<p class="hint">No places found. Try a different spelling.</p>';
  }catch(e){
    out.innerHTML = '<p class="hint">Could not search right now. Check your connection and try again.</p>';
  }
}
function pickPlace(i){
  formPlace = placeResults[i];
  placeResults = [];
  document.getElementById('place-results').innerHTML = '';
  drawPlacePicked();
}

async function saveItem(){
  const payload = {
    title: getVal('f-title'), day: getVal('f-day'), start_time: getVal('f-start'), end_time: getVal('f-end'),
    notes: getVal('f-notes'),
    location_name: formPlace ? formPlace.name : '', lat: formPlace ? formPlace.lat : null, lng: formPlace ? formPlace.lng : null
  };
  if(payload.day) selectedDay = payload.day;
  await tripCall(FORM.id ? 'items/' + FORM.id + '/' : 'items/', payload);
}
async function deleteItem(id){
  if(!confirm('Remove this activity?')) return;
  await tripCall('items/' + id + '/delete/', {});
}

// ------------------------------------------------------------------ map & route
let leafletMap = null, mapLayer = null, mapDay = 'all', mapMode = 'driving', mapToken = 0;
const routeCache = new Map();

function setMapDay(v){ mapDay = v; renderMap(); }
function setMapMode(v){ mapMode = v; renderMap(); }

function haversineKm(a, b){
  const R = 6371, rad = x => x * Math.PI / 180;
  const dLat = rad(b.lat - a.lat), dLng = rad(b.lng - a.lng);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

function mapPoints(){
  const t = TRIP.trip, days = tripDays(), pts = [];
  const firstDay = mapDay === 'all' || mapDay === days[0];
  if(firstDay && t.origin) pts.push({ kind: 'origin', label: t.origin.name, lat: t.origin.lat, lng: t.origin.lng });
  if(firstDay && t.dest) pts.push({ kind: 'dest', label: t.dest.name + ' (arrival)', lat: t.dest.lat, lng: t.dest.lng });
  TRIP.items.filter(i => i.lat != null && (mapDay === 'all' || i.day === mapDay))
    .forEach(i => pts.push({ kind: 'stop', label: i.title + (i.location_name ? ' · ' + i.location_name : ''), lat: i.lat, lng: i.lng }));
  return pts;
}

async function fetchLeg(a, b){
  const key = [a.lat, a.lng, b.lat, b.lng].join(',');
  if(routeCache.has(key)) return routeCache.get(key);
  let leg = { km: haversineKm(a, b), min: null, coords: [[a.lat, a.lng], [b.lat, b.lng]], drive: false };
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 8000);
  try{
    const url = `https://router.project-osrm.org/route/v1/driving/${a.lng},${a.lat};${b.lng},${b.lat}?overview=full&geometries=geojson&steps=true`;
    const res = await fetch(url, { signal: ctrl.signal });
    const data = await res.json();
    if(data.code === 'Ok' && data.routes && data.routes[0]){
      const r = data.routes[0];
      // OSRM sometimes "drives" across the sea on a ferry line (e.g. Manila to Palawan, ~85 h).
      // Treat any leg that uses a ferry as a flight/ferry leg (dashed straight line) instead of a car trip.
      const usesFerry = (r.legs || []).some(l => (l.steps || []).some(s => s.mode === 'ferry'));
      if(!usesFerry){
        leg = { km: r.distance / 1000, min: r.duration / 60, coords: r.geometry.coordinates.map(c => [c[1], c[0]]), drive: true };
      }
    }
  }catch(e){ /* no road route (other island, offline, busy server): keep the straight line */ }
  clearTimeout(timer);
  routeCache.set(key, leg);
  return leg;
}

function gmapsLink(a, b){
  return `https://www.google.com/maps/dir/?api=1&origin=${a.lat},${a.lng}&destination=${b.lat},${b.lng}&travelmode=${mapMode}`;
}

function fmtDuration(min){
  if(min < 60) return Math.max(1, Math.round(min)) + ' min';
  return Math.floor(min / 60) + ' h ' + Math.round(min % 60) + ' min';
}

async function renderMap(){
  const token = ++mapToken;
  const days = tripDays();
  document.getElementById('map-controls').innerHTML = `
    <select onchange="setMapDay(this.value)">
      <option value="all" ${mapDay === 'all' ? 'selected' : ''}>All days</option>
      ${days.map((d, i) => `<option value="${d}" ${mapDay === d ? 'selected' : ''}>Day ${i + 1} · ${fmtShort(d)}</option>`).join('')}
    </select>
    <div class="seg">
      <span class="${mapMode === 'driving' ? 'active' : ''}" onclick="setMapMode('driving')">Driving</span>
      <span class="${mapMode === 'transit' ? 'active' : ''}" onclick="setMapMode('transit')">Transit</span>
    </div>`;

  const status = document.getElementById('map-status');
  const segBox = document.getElementById('map-segments');
  const pts = mapPoints();

  if(typeof L === 'undefined'){
    status.textContent = 'The map could not load. Check your internet connection and reload the page.';
  }else{
    if(!leafletMap){
      leafletMap = L.map('trip-map', { scrollWheelZoom: false }).setView([12.5, 122.5], 5);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'
      }).addTo(leafletMap);
      mapLayer = L.layerGroup().addTo(leafletMap);
    }
    setTimeout(() => leafletMap.invalidateSize(), 50);
    mapLayer.clearLayers();
  }

  if(pts.length === 0){
    status.textContent = 'Nothing to show yet. Set a starting point when planning, or add activities with a place.';
    segBox.innerHTML = '';
    return;
  }
  status.textContent = pts.length === 1 ? 'Add more activities with a place to see a route.' : 'Finding routes…';

  // markers
  if(typeof L !== 'undefined'){
    let stopNo = 0;
    const bounds = [];
    pts.forEach(p => {
      const label = p.kind === 'origin' ? 'A' : p.kind === 'dest' ? '★' : String(++stopNo);
      const icon = L.divIcon({ className: '', html: `<div class="map-pin ${p.kind}">${label}</div>`, iconSize: [28, 28], iconAnchor: [14, 14] });
      L.marker([p.lat, p.lng], { icon: icon }).addTo(mapLayer).bindPopup(escapeHtml(p.label));
      bounds.push([p.lat, p.lng]);
    });
    leafletMap.fitBounds(bounds, { padding: [30, 30], maxZoom: 14 });
  }

  // routes between consecutive points
  const legs = await Promise.all(pts.slice(1).map((p, i) => fetchLeg(pts[i], p)));
  if(token !== mapToken) return;       // a newer render started

  let totalKm = 0;
  const rows = legs.map((leg, i) => {
    const a = pts[i], b = pts[i + 1];
    totalKm += leg.km;
    if(typeof L !== 'undefined'){
      L.polyline(leg.coords, { color: leg.drive ? '#e5692c' : '#8fd14f', weight: 4, opacity: .9, dashArray: leg.drive ? null : '8 8' }).addTo(mapLayer);
    }
    const detail = leg.drive
      ? `${leg.km.toFixed(1)} km · about ${fmtDuration(leg.min)} by car`
      : `about ${Math.round(leg.km)} km in a straight line · no road route found (likely a flight or ferry)`;
    return `
      <div class="seg-row">
        <div class="seg-main"><h5>${escapeHtml(a.label)} &rarr; ${escapeHtml(b.label)}</h5><p>${detail}</p></div>
        <a class="mini-btn" href="${gmapsLink(a, b)}" target="_blank" rel="noopener">${mapMode === 'transit' ? 'Transit' : 'Driving'} directions</a>
      </div>`;
  });
  segBox.innerHTML = rows.length
    ? rows.join('') + `<p class="seg-total">Total: ${totalKm.toFixed(1)} km${legs.some(l => !l.drive) ? ' (includes straight-line legs)' : ''}</p>`
    : '';
  status.textContent = rows.length ? 'Solid orange lines follow roads. Dashed green lines are straight-line estimates.' : status.textContent;
}

// ------------------------------------------------------------------ bookings
const BOOKING_WORDS = {
  flight: ['Departs', 'Arrives'], hotel: ['Check-in', 'Check-out'],
  car: ['Pick-up', 'Drop-off'], tour: ['Starts', 'Ends']
};

function renderBookings(){
  const pane = document.getElementById('pane-bookings');
  const rows = TRIP.bookings.map(b => {
    const w = BOOKING_WORDS[b.kind];
    const when1 = `${w[0]} ${fmtShort(b.start_date)}${b.start_time ? ', ' + fmtTime(b.start_time) : ''}`;
    const when2 = (b.end_date || b.end_time)
      ? `${w[1]} ${b.end_date ? fmtShort(b.end_date) : fmtShort(b.start_date)}${b.end_time ? ', ' + fmtTime(b.end_time) : ''}` : '';
    return `
      <div class="book-card ${b.kind}">
        <div class="book-top"><span class="kind-tag">${escapeHtml(b.kind_label)}</span>
          <span class="row-actions"><button onclick="showBookingForm(${b.id})" aria-label="Edit">&#9998;</button><button onclick="deleteBooking(${b.id})" aria-label="Delete">&#10005;</button></span></div>
        <h4>${escapeHtml(b.title)}</h4>
        ${b.provider ? `<p>${escapeHtml(b.provider)}</p>` : ''}
        <p>${when1}${when2 ? ' &rarr; ' + when2 : ''}</p>
        ${b.confirmation ? `<p class="conf">Confirmation: <b>${escapeHtml(b.confirmation)}</b> <button class="mini-btn" onclick="copyConf(this, ${b.id})">Copy</button></p>` : ''}
        ${b.cost != null ? `<p>${money(b.cost)}</p>` : ''}
        ${b.notes ? `<p class="note">${escapeHtml(b.notes)}</p>` : ''}
        ${b.url ? `<a class="mini-btn" href="${escapeAttr(b.url)}" target="_blank" rel="noopener noreferrer">Open booking</a>` : ''}
      </div>`;
  }).join('');
  pane.innerHTML = `
    <div class="day-head"><h4>Bookings &amp; reservations</h4><button class="mini-btn" onclick="showBookingForm(null)">+ Add</button></div>
    <div id="booking-form-slot"></div>
    ${rows || '<p class="empty-note" style="padding:6px 0 14px;">Add your flights, hotels, vehicle rentals and tours with their confirmation numbers.</p>'}
    <section class="rent-box" id="rent-box" aria-labelledby="rent-title"></section>`;
  if(FORM && FORM.kind === 'booking') drawBookingForm();
  drawRentals();
}

// ------------------------------------------------------------------ vehicle rentals (core/rentals.py)
// Real rental shops near the destination (OpenStreetMap) with typical prices for the vehicle and the number of
// hours or days chosen. Prices are estimates: shops do not publish live prices.
const RENTALS_CACHE = {};
let RENT = null;                 // { vehicle, unit: 'hours'|'days', amount }

function rentVehicle(){
  const data = RENTALS_CACHE[TRIP.trip.destination_key];
  return data && (data.vehicles.find(v => v.key === RENT.vehicle) || data.vehicles[0]);
}
// typical total for the chosen time: day rate x days, or hour rate x hours but never more than the day rate
function rentEstimate(v, unit, n){
  if(unit === 'days') return { lo: v.day[0] * n, hi: v.day[1] * n, capped: false };
  const days = Math.ceil(n / 24);
  const lo = Math.min(v.hour[0] * n, v.day[0] * days), hi = Math.min(v.hour[1] * n, v.day[1] * days);
  return { lo, hi, capped: lo < v.hour[0] * n || hi < v.hour[1] * n };
}
function rentAmountText(unit, n){ return `${n} ${unit === 'days' ? (n === 1 ? 'day' : 'days') : (n === 1 ? 'hour' : 'hours')}`; }
function fmtDistance(m){
  if(typeof m !== 'number') return '';
  return m < 1000 ? Math.round(m / 10) * 10 + ' m away' : (m / 1000).toFixed(1) + ' km away';
}

async function drawRentals(){
  const box = document.getElementById('rent-box');
  const key = TRIP && TRIP.trip.destination_key;
  if(!box) return;
  if(!key){ box.innerHTML = ''; return; }
  if(!RENT || RENT.trip !== TRIP.trip.id){
    RENT = { trip: TRIP.trip.id, vehicle: 'motorbike', unit: 'days', amount: Math.min(30, tripDays().length) };
  }
  if(!RENTALS_CACHE[key]){
    box.innerHTML = `<div class="day-head"><h4 id="rent-title">Vehicle rentals</h4></div>
      <p class="b-suggest-note">Looking for rental shops near ${escapeHtml(TRIP.trip.destination)}…</p>`;
    try{
      RENTALS_CACHE[key] = await apiFetch(RENTALS_URL.replace('/x/', '/' + encodeURIComponent(key) + '/'), 'GET');
    }catch(e){
      box.innerHTML = `<div class="day-head"><h4 id="rent-title">Vehicle rentals</h4></div>
        <p class="b-suggest-note">Rental shops could not be loaded right now. Please try again later.</p>`;
      return;
    }
    if(!document.getElementById('rent-box') || TRIP.trip.destination_key !== key) return;   // moved on meanwhile
  }
  paintRentals();
}

function paintRentals(){
  const box = document.getElementById('rent-box');
  const data = box && RENTALS_CACHE[TRIP.trip.destination_key];
  if(!data) return;
  const v = rentVehicle();
  const est = rentEstimate(v, RENT.unit, RENT.amount);
  const rate = RENT.unit === 'days' ? `${priceRange(v.day[0], v.day[1])} a day` : `${priceRange(v.hour[0], v.hour[1])} an hour`;
  const shops = data.shops.filter(sh => sh.vehicles.includes(v.key));
  const others = data.shops.length - shops.length;
  const max = RENT.unit === 'days' ? 30 : 72;
  box.innerHTML = `
    <div class="day-head"><h4 id="rent-title">Vehicle rentals</h4></div>
    <p class="rent-sub">Rental shops near ${escapeHtml(TRIP.trip.destination)} and what renting usually costs. Pick a vehicle and how long you need it.</p>
    <div class="chip-select rent-vehicles" role="radiogroup" aria-label="Vehicle">${data.vehicles.map(x => `
      <button type="button" class="opt${x.key === v.key ? ' on' : ''}" role="radio" aria-checked="${x.key === v.key}" onclick="setRent('vehicle', '${x.key}')">${escapeHtml(x.label)}</button>`).join('')}
    </div>
    <div class="rent-controls">
      <div class="rent-seg" role="radiogroup" aria-label="Rent by">
        <button type="button" class="${RENT.unit === 'hours' ? 'on' : ''}" role="radio" aria-checked="${RENT.unit === 'hours'}" onclick="setRent('unit', 'hours')">By the hour</button>
        <button type="button" class="${RENT.unit === 'days' ? 'on' : ''}" role="radio" aria-checked="${RENT.unit === 'days'}" onclick="setRent('unit', 'days')">By the day</button>
      </div>
      <div class="rent-stepper">
        <button type="button" aria-label="Less" onclick="setRent('amount', ${RENT.amount - 1})" ${RENT.amount <= 1 ? 'disabled' : ''}>&minus;</button>
        <label><input type="number" id="rent-amount" min="1" max="${max}" value="${RENT.amount}" aria-label="Number of ${RENT.unit}" onchange="setRent('amount', this.value)"> ${RENT.unit}</label>
        <button type="button" aria-label="More" onclick="setRent('amount', ${RENT.amount + 1})" ${RENT.amount >= max ? 'disabled' : ''}>+</button>
      </div>
    </div>
    <div class="rent-price" aria-live="polite">
      <div><span class="rent-total">≈ ${priceRange(est.lo, est.hi)}</span>
        <span class="rent-for">${escapeHtml(v.label)} for ${rentAmountText(RENT.unit, RENT.amount)}</span></div>
      <p>Typical rate ${rate}${est.capped ? '; long hourly rentals are charged the day rate' : ''}. ${escapeHtml(v.note)}</p>
    </div>
    <p class="b-suggest-title">${shops.length ? `${shops.length} shop${shops.length === 1 ? '' : 's'} renting this nearby` : 'Shops nearby'}
      <span>Prices are estimates; confirm with the shop</span></p>
    ${shops.length ? `<div class="rent-shops">${shops.map(sh => rentShopCard(sh, data.shops.indexOf(sh), est)).join('')}</div>`
      : `<p class="rent-empty">No shops renting ${escapeHtml(v.label.toLowerCase())} near ${escapeHtml(TRIP.trip.destination)} are listed on OpenStreetMap yet${others ? ` (${others} shop${others === 1 ? '' : 's'} rent other vehicles)` : ''}. Ask your hotel, or search online.</p>`}
    <a class="rent-search" href="${escapeAttr(data.search_url)}" target="_blank" rel="noopener noreferrer">Search rental shops on Google Maps &#8599;</a>
    <p class="rent-source">Shop list from OpenStreetMap.</p>`;
}

function rentShopCard(sh, i, est){
  const link = sh.website ? { href: sh.website, text: 'Website' }
    : { href: 'https://www.google.com/search?q=' + encodeURIComponent(`${sh.name} ${TRIP.trip.destination} Philippines`), text: 'Find online' };
  const meta = [sh.kind, fmtDistance(sh.distance)].filter(Boolean).join(' · ');
  return `<div class="rent-shop">
    <div class="rent-shop-main">
      <b>${escapeHtml(sh.name)}</b>
      <span>${escapeHtml(meta)}</span>
      ${sh.address ? `<span>${escapeHtml(sh.address)}</span>` : ''}
      ${sh.phone ? `<a class="rent-phone" href="tel:${escapeAttr(sh.phone.replace(/[^+\d]/g, ''))}">${escapeHtml(sh.phone)}</a>` : ''}
    </div>
    <div class="rent-shop-side">
      <strong>≈ ${priceRange(est.lo, est.hi)}</strong>
      <div class="rent-shop-btns">
        <a class="b-link" href="${escapeAttr(link.href)}" target="_blank" rel="noopener noreferrer">${link.text} &#8599;</a>
        <button type="button" class="mini-btn" onclick="bookRental(${i})">Add booking</button>
      </div>
    </div>
  </div>`;
}

function setRent(field, value){
  if(field === 'vehicle') RENT.vehicle = value;
  if(field === 'unit' && RENT.unit !== value){
    RENT.unit = value;
    RENT.amount = value === 'days' ? Math.min(30, tripDays().length) : 4;
  }
  if(field === 'amount'){
    const max = RENT.unit === 'days' ? 30 : 72;
    const n = parseInt(value, 10);
    RENT.amount = Math.max(1, Math.min(max, isNaN(n) ? 1 : n));
  }
  paintRentals();
}

// "Add booking" on a shop: open the booking form filled in as a vehicle rental with the estimated cost
function bookRental(i){
  const data = RENTALS_CACHE[TRIP.trip.destination_key];
  const sh = data && data.shops[i];
  if(!sh) return;
  const v = rentVehicle();
  const est = rentEstimate(v, RENT.unit, RENT.amount);
  const start = new Date(TRIP.trip.start + 'T09:00:00');
  const end = new Date(start);
  if(RENT.unit === 'days') end.setDate(end.getDate() + RENT.amount);
  else end.setHours(end.getHours() + RENT.amount);
  showBookingForm(null);
  setVal('b-kind', 'car');
  drawBookingSuggestions();
  setVal('b-title', `${v.label} rental`);
  setVal('b-provider', sh.name);
  setVal('b-sdate', TRIP.trip.start);
  setVal('b-stime', '09:00');
  setVal('b-edate', isoDate(end));
  setVal('b-etime', pad2(end.getHours()) + ':' + pad2(end.getMinutes()));
  setVal('b-cost', midPrice(est.lo, est.hi));
  if(sh.website) setVal('b-url', sh.website);
  setVal('b-notes', [`${rentAmountText(RENT.unit, RENT.amount)} at a typical ${priceRange(est.lo, est.hi)} (estimate; confirm with the shop)`,
                     sh.address, sh.phone].filter(Boolean).join(' · ').slice(0, 300));
  const slot = document.getElementById('booking-form-slot');
  if(slot) slot.scrollIntoView({ behavior: 'smooth', block: 'start' });
  const conf = document.getElementById('b-conf');
  if(conf) conf.focus({ preventScroll: true });
}

function copyConf(btn, id){
  const b = TRIP.bookings.find(x => x.id === id);
  if(!b || !navigator.clipboard) return;
  navigator.clipboard.writeText(b.confirmation).then(() => {
    btn.textContent = 'Copied';
    setTimeout(() => { btn.textContent = 'Copy'; }, 1500);
  });
}

function showBookingForm(id){ FORM = { kind: 'booking', id: id }; drawBookingForm(); }

function drawBookingForm(){
  const slot = document.getElementById('booking-form-slot');
  if(!slot) return;
  const b = FORM.id ? TRIP.bookings.find(x => x.id === FORM.id) : null;
  slot.innerHTML = `
    <div class="inline-form">
      <h4>${b ? 'Edit booking' : 'New booking'}</h4>
      <div class="field"><label>TYPE</label><select id="b-kind">${CFG.booking_kinds.map(k => `<option value="${k.key}">${escapeHtml(k.label)}</option>`).join('')}</select></div>
      <div class="field"><label>TITLE</label><input type="text" id="b-title" maxlength="120" placeholder="e.g. Cebu Pacific 5J 391 or Hotel name"></div>
      <div id="b-suggest" class="b-suggest" aria-live="polite"></div>
      <div class="field"><label>PROVIDER (OPTIONAL)</label><input type="text" id="b-provider" maxlength="80"></div>
      <div class="field"><label>CONFIRMATION NUMBER</label><input type="text" id="b-conf" maxlength="60"></div>
      <div class="two-col">
        <div class="field"><label id="b-l1">START DATE</label><input type="date" id="b-sdate"></div>
        <div class="field"><label>TIME</label><input type="time" id="b-stime"></div>
      </div>
      <div class="two-col">
        <div class="field"><label>END DATE</label><input type="date" id="b-edate"></div>
        <div class="field"><label>TIME</label><input type="time" id="b-etime"></div>
      </div>
      <div class="field"><label>COST (&#8369;, OPTIONAL)</label><input type="number" id="b-cost" min="0" step="0.01"></div>
      <div class="field"><label>LINK (OPTIONAL)</label><input type="url" id="b-url" maxlength="300" placeholder="https://"></div>
      <div class="field"><label>NOTES</label><input type="text" id="b-notes" maxlength="300"></div>
      ${b ? '' : '<label class="check-row"><input type="checkbox" id="b-addexp"> Also add the cost to my expenses</label>'}
      <div class="auth-error" id="form-error"></div>
      <div class="form-actions">
        <button class="btn-primary small" onclick="saveBooking()">Save</button>
        <button class="btn-ghost" onclick="closeForm()">Cancel</button>
      </div>
    </div>`;
  setVal('b-kind', b ? b.kind : 'hotel');
  setVal('b-title', b ? b.title : '');
  setVal('b-provider', b ? b.provider : '');
  setVal('b-conf', b ? b.confirmation : '');
  setVal('b-sdate', b ? b.start_date : TRIP.trip.start);
  setVal('b-stime', b ? b.start_time : '');
  setVal('b-edate', b ? b.end_date : '');
  setVal('b-etime', b ? b.end_time : '');
  setVal('b-cost', b ? b.cost : '');
  setVal('b-url', b ? b.url : '');
  setVal('b-notes', b ? b.notes : '');
  document.getElementById('b-kind').addEventListener('change', drawBookingSuggestions);
  drawBookingSuggestions();
}

// ------------------------------------------------------------------ typical costs (estimates from core/costs.py)
// Each destination carries typical price ranges in pesos. They pre-fill bookings and the budget, always labelled
// as estimates: LakbayTayu PH does not book or quote real prices.
function destCosts(){
  const k = TRIP && TRIP.trip.destination_key;
  return k && DEST[k] && DEST[k].costs && DEST[k].costs.hotel ? DEST[k].costs : null;
}
function tripNights(){ return Math.max(1, tripDays().length - 1); }
function midPrice(lo, hi){ return Math.round((Number(lo) + Number(hi)) / 2 / 50) * 50 || Number(lo); }
function priceRange(lo, hi){ return Number(lo) === Number(hi) ? money(lo) : money(lo) + '–' + money(hi); }
// what one cost item adds up to for this trip: per person x travelers, per day x days, otherwise once
function itemTotal(it, travelers, days){
  const m = midPrice(it.low, it.high);
  if(it.unit.startsWith('per person')) return m * travelers;
  if(it.unit === 'per day') return m * days;
  return m;
}
// which typical prices fit each booking type
const KIND_ITEMS = {
  flight: it => it.category === 'transport' && it.unit === 'per person one way',
  car: it => it.category === 'transport' && it.unit !== 'per person one way',
  tour: it => it.category === 'activities',
};
// a hotel's likely price band: 4-5 stars upscale, 3 stars or a resort mid-range, hostels and guest houses budget,
// other hotels budget to the low end of mid-range
function hotelBand(h, c){
  const type = (h.category || '').toLowerCase();
  if((h.stars || 0) >= 4) return { label: 'upscale', range: c.hotel.upscale };
  if((h.stars || 0) === 3 || /resort/.test(type)) return { label: 'mid-range', range: c.hotel.mid };
  if(/hostel|guest|motel|apartment|inn|lodge|pension|dorm/.test(type + ' ' + (h.name || '').toLowerCase()))
    return { label: 'budget', range: c.hotel.budget };
  return { label: 'budget to mid-range', range: [c.hotel.budget[0], c.hotel.mid[0]] };
}
// booking sites' home pages are not the hotel's own site, so those get the search link instead
const BOOKING_SITES = /(^|\.)(booking|agoda|airbnb|expedia|tripadvisor|traveloka|trivago|hotels|facebook)\.com$/i;
function hotelLink(h){
  let own = !!h.website;
  try{
    const u = new URL(h.website);
    if(BOOKING_SITES.test(u.hostname) && (u.pathname === '/' || u.pathname === '')) own = false;
  }catch(e){ own = false; }
  if(own) return { href: h.website, text: 'Website' };
  const q = encodeURIComponent(`${h.name} ${TRIP.trip.destination} Philippines hotel`);
  return { href: 'https://www.google.com/search?q=' + q, text: 'Find online' };
}

// Bookings suggest what fits the chosen type: hotels near the destination (with website and nightly price), or the
// destination's typical flight, transport and tour prices. Tapping one fills in the booking.
const NEARBY_CACHE = {};

async function drawBookingSuggestions(){
  const box = document.getElementById('b-suggest');
  if(!box) return;
  const key = TRIP && TRIP.trip.destination_key;
  const kind = getVal('b-kind');
  const c = destCosts();
  if(!key){ box.innerHTML = ''; return; }

  if(kind !== 'hotel'){
    const items = c ? c.items.map((it, i) => ({ it, i })).filter(x => KIND_ITEMS[kind] && KIND_ITEMS[kind](x.it)) : [];
    box.innerHTML = items.length ? `
      <p class="b-suggest-title">Typical prices for ${escapeHtml(TRIP.trip.destination)} <span>Estimates; tap one to fill in the title and cost</span></p>
      <div class="b-suggest-list">${items.map(({ it, i }) => `
        <div class="b-suggest-item"><button type="button" class="b-pick" onclick="pickCostItem(${i})">
          <b>${escapeHtml(it.label)}</b><span>${priceRange(it.low, it.high)} ${escapeHtml(it.unit)}</span></button></div>`).join('')}</div>` : '';
    return;
  }

  if(!NEARBY_CACHE[key]){
    box.innerHTML = '<p class="b-suggest-note">Looking for hotels near ' + escapeHtml(TRIP.trip.destination) + '…</p>';
    try{
      const data = await apiFetch(PLACE_INFO_URL.replace('/x/', '/' + encodeURIComponent(key) + '/'), 'GET');
      NEARBY_CACHE[key] = { hotels: data.hotels || [], rated: data.places_source === 'foursquare' };
    }catch(e){
      box.innerHTML = '';
      return;
    }
  }
  if(getVal('b-kind') !== 'hotel' || !document.getElementById('b-suggest')) return;   // the form changed meanwhile
  const { hotels, rated } = NEARBY_CACHE[key];
  if(!hotels.length){ box.innerHTML = ''; return; }
  box.innerHTML = `
    <p class="b-suggest-title">${rated ? 'Top rated hotels' : 'Hotels'} near ${escapeHtml(TRIP.trip.destination)} <span>Tap one to fill in the booking; prices are estimates</span></p>
    <div class="b-suggest-list">${hotels.map((h, i) => {
      const meta = [h.category, typeof h.distance === 'number' ? (h.distance < 1000 ? Math.round(h.distance / 10) * 10 + ' m' : (h.distance / 1000).toFixed(1) + ' km') : '']
        .filter(Boolean).join(' · ');
      const stars = h.rating != null ? `★ ${Number(h.rating).toFixed(1)}` : (h.stars ? '★'.repeat(Math.min(5, h.stars)) : '');
      const band = c ? hotelBand(h, c) : null;
      const link = hotelLink(h);
      return `<div class="b-suggest-item${getVal('b-title') === h.name ? ' picked' : ''}">
        <button type="button" class="b-pick" onclick="pickHotelSuggestion(${i})">
          <b>${escapeHtml(h.name)}</b><span>${escapeHtml(meta)}</span>${stars ? `<em>${stars}</em>` : ''}
          ${band ? `<strong class="b-price">≈ ${priceRange(band.range[0], band.range[1])} / night</strong>` : ''}
        </button>
        <a class="b-link" href="${escapeAttr(link.href)}" target="_blank" rel="noopener noreferrer">${link.text} &#8599;</a>
      </div>`;
    }).join('')}</div>`;
}
// kept for older calls
const drawHotelSuggestions = drawBookingSuggestions;

function pickHotelSuggestion(i){
  const key = TRIP && TRIP.trip.destination_key;
  const h = key && NEARBY_CACHE[key] && NEARBY_CACHE[key].hotels[i];
  if(!h) return;
  setVal('b-title', h.name);
  if(hotelLink(h).text === 'Website') setVal('b-url', h.website);
  const c = destCosts();
  const nights = tripNights();
  const notes = [h.address];
  if(c){
    const nightly = midPrice(...hotelBand(h, c).range);
    if(!getVal('b-cost')) setVal('b-cost', nightly * nights);
    notes.push(`About ${money(nightly)} a night x ${nights} night${nights === 1 ? '' : 's'} (estimate; check the hotel)`);
  }
  if(!getVal('b-notes')) setVal('b-notes', notes.filter(Boolean).join(' · '));
  if(!getVal('b-edate')) setVal('b-edate', TRIP.trip.end);
  document.querySelectorAll('.b-suggest-item').forEach((el, n) => el.classList.toggle('picked', n === i));
  document.getElementById('b-conf').focus();
}

function pickCostItem(idx){
  const c = destCosts();
  const it = c && c.items[idx];
  if(!it) return;
  const t = TRIP.trip;
  setVal('b-title', it.label);
  setVal('b-cost', itemTotal(it, Math.max(1, t.travelers || 1), tripDays().length));
  setVal('b-notes', `Typical price ${priceRange(it.low, it.high)} ${it.unit} (estimate; check the provider)`);
  document.querySelectorAll('.b-suggest-item').forEach(el => {
    const b = el.querySelector('b');
    el.classList.toggle('picked', !!b && b.textContent === it.label);
  });
  document.getElementById('b-conf').focus();
}

// Budget: add the destination's typical costs for this trip as estimated expenses in one step.
async function addEstimatedCosts(){
  const c = destCosts();
  if(!c) return;
  const t = TRIP.trip;
  const travelers = Math.max(1, t.travelers || 1), days = tripDays().length, nights = tripNights();
  const rooms = Math.ceil(travelers / 2);
  const list = [];
  list.push({ category: 'lodging', estimated: midPrice(...c.hotel.mid) * nights * rooms,
              description: `Hotel, mid-range, ${nights} night${nights === 1 ? '' : 's'}${rooms > 1 ? ', ' + rooms + ' rooms' : ''} (estimate)` });
  list.push({ category: 'food', estimated: midPrice(...c.food) * travelers * days,
              description: `Meals for ${travelers}, ${days} day${days === 1 ? '' : 's'} (estimate)` });
  const there = c.items.find(KIND_ITEMS.flight);
  if(there) list.push({ category: 'transport', estimated: midPrice(there.low, there.high) * travelers * 2,
                        description: `${there.label}, round trip (estimate)` });
  const around = c.items.find(KIND_ITEMS.car);
  if(around) list.push({ category: 'transport',
                         estimated: around.unit === 'per ride' ? midPrice(around.low, around.high) * 2 * days : itemTotal(around, travelers, days),
                         description: `${around.label} (estimate)` });
  c.items.filter(KIND_ITEMS.tour).slice(0, 2).forEach(it =>
    list.push({ category: 'activities', estimated: itemTotal(it, travelers, days), description: `${it.label} (estimate)` }));
  const fees = c.items.filter(it => it.category === 'other');
  if(fees.length) list.push({ category: 'other', estimated: fees.reduce((sum, it) => sum + itemTotal(it, travelers, days), 0),
                              description: 'Entrance and environmental fees (estimate)' });
  const total = list.reduce((sum, e) => sum + e.estimated, 0);
  const again = TRIP.expenses.some(e => /\(estimate\)$/.test(e.description));
  if(!confirm(`${again ? 'Estimated costs were already added to this trip. Add them again?\n\n' : ''}` +
              `Add ${list.length} estimated expenses for ${t.destination}: about ${money(total)} for ${travelers} ` +
              `traveler${travelers === 1 ? '' : 's'} and ${days} day${days === 1 ? '' : 's'}?\n\n` +
              'These are typical prices, not quotes. Edit them as you book.')) return;
  try{
    for(const e of list) await apiFetch(TRIPS_URL + Number(t.id) + '/expenses/', 'POST', e);
    TRIP = await apiFetch(TRIPS_URL + Number(t.id) + '/', 'GET');
    loadTrips();
    renderTrip();
  }catch(e){ handleApiError(e); }
}

async function saveBooking(){
  const addExp = document.getElementById('b-addexp');
  const payload = {
    kind: getVal('b-kind'), title: getVal('b-title'), provider: getVal('b-provider'), confirmation: getVal('b-conf'),
    start_date: getVal('b-sdate'), start_time: getVal('b-stime'), end_date: getVal('b-edate'), end_time: getVal('b-etime'),
    cost: getVal('b-cost'), url: getVal('b-url'), notes: getVal('b-notes'), add_expense: !!(addExp && addExp.checked)
  };
  await tripCall(FORM.id ? 'bookings/' + FORM.id + '/' : 'bookings/', payload);
}
async function deleteBooking(id){
  if(!confirm('Remove this booking?')) return;
  await tripCall('bookings/' + id + '/delete/', {});
}

// ------------------------------------------------------------------ budget & expenses
function renderBudget(){
  const pane = document.getElementById('pane-budget');
  const s = TRIP.summary;
  const hasLimit = s.limit != null;
  const pct = hasLimit && s.limit > 0 ? Math.min(100, s.actual / s.limit * 100) : 0;
  const tone = !hasLimit ? '' : s.actual > s.limit ? 'over' : pct >= 80 ? 'close' : '';
  const scale = Math.max(1, ...s.by_category.map(c => Math.max(c.estimated, c.actual)));

  const cats = s.by_category.map(c => `
    <div class="cat-row">
      <div class="cat-top"><span>${escapeHtml(c.label)}</span><span>${money(c.actual)} <i>of ${money(c.estimated)} est.</i></span></div>
      <div class="bar est"><div style="width:${c.estimated / scale * 100}%"></div></div>
      <div class="bar act ${c.actual > c.estimated && c.estimated > 0 ? 'over' : ''}"><div style="width:${c.actual / scale * 100}%"></div></div>
    </div>`).join('');

  const expenses = TRIP.expenses.map(e => {
    const catLabel = (CFG.expense_categories.find(c => c.key === e.category) || { label: e.category }).label;
    const who = e.paid_by ? 'Paid by ' + escapeHtml(memberName(e.paid_by)) : 'Payer not set';
    const split = e.split_with.length ? 'Split ' + e.split_with.length + ' ways' : 'Split with everyone';
    return `
      <div class="exp-row">
        <div class="exp-main"><h4>${escapeHtml(e.description)}</h4>
          <p>${escapeHtml(catLabel)} · ${who} · ${split}</p></div>
        <div class="exp-amt"><b>${e.actual != null ? money(e.actual) : '–'}</b><span>est. ${money(e.estimated)}</span></div>
        <div class="row-actions"><button onclick="showExpenseForm(${e.id})" aria-label="Edit">&#9998;</button><button onclick="deleteExpense(${e.id})" aria-label="Delete">&#10005;</button></div>
      </div>`;
  }).join('');

  const members = TRIP.members.map(m =>
    `<span class="chip member">${escapeHtml(m.name)}${m.is_owner ? '' : ` <b onclick="removeMember(${m.id})">&#10005;</b>`}</span>`).join('');

  const transfers = TRIP.settlement.transfers.map(t =>
    `<li><b>${escapeHtml(memberName(t.from))}</b> pays <b>${escapeHtml(memberName(t.to))}</b> ${money(t.amount)}</li>`).join('');
  const share = TRIP.members.length > 1
    ? `<p class="hint">Spent so far per person if split evenly: ${money(s.actual / TRIP.members.length)}</p>` : '';

  pane.innerHTML = `
    <div class="budget-card ${tone}">
      <div class="bc-grid">
        <div><span>Budget limit</span><b>${hasLimit ? money(s.limit) : 'Not set'}</b></div>
        <div><span>Estimated</span><b>${money(s.estimated)}</b></div>
        <div><span>Spent</span><b>${money(s.actual)}</b></div>
        <div><span>${hasLimit && s.remaining < 0 ? 'Over by' : 'Left'}</span><b>${hasLimit ? money(Math.abs(s.remaining)) : '–'}</b></div>
      </div>
      ${hasLimit ? `<div class="progress"><div style="width:${pct}%"></div></div>` : ''}
      ${hasLimit && s.projected_remaining < 0 && s.remaining >= 0 ? '<p class="warn-text">Your estimates already go over the budget limit.</p>' : ''}
      <div class="search-row" style="margin-top:12px;">
        <input type="number" id="budget-input" min="0" step="100" placeholder="Set budget limit (₱)">
        <button class="mini-btn" onclick="saveBudget()">Save</button>
      </div>
      <div class="auth-error" id="budget-error"></div>
    </div>

    <div class="sub-title">By category</div>
    <div class="legend-line"><span class="lg est"></span> Estimated <span class="lg act"></span> Actual</div>
    ${cats}

    <div class="day-head"><h4>Expenses</h4><span class="head-btns">${destCosts() ? '<button class="mini-btn ghost" onclick="addEstimatedCosts()">Add estimated costs</button>' : ''}<button class="mini-btn" onclick="showExpenseForm(null)">+ Add expense</button></span></div>
    <div id="expense-form-slot"></div>
    ${expenses || '<p class="empty-note" style="padding:6px 0 14px;">No expenses yet. Add an estimate now and the real amount once you pay.</p>'}

    <div class="sub-title">Group &amp; sharing</div>
    <div class="chip-row" style="margin-bottom:10px;">${members}</div>
    <div class="search-row"><input type="text" id="member-name" maxlength="60" placeholder="Add a travel companion">
      <button class="mini-btn" onclick="addMember()">Add</button></div>
    <div class="auth-error" id="member-error"></div>
    ${share}
    ${transfers ? `<div class="settle"><h5>Settle up</h5><ul>${transfers}</ul></div>`
                : '<p class="hint">Nothing to settle yet. Pick who paid when you add an expense with an actual amount.</p>'}`;
  if(hasLimit) setVal('budget-input', s.limit);
  if(FORM && FORM.kind === 'expense') drawExpenseForm();
}

async function saveBudget(){
  const raw = getVal('budget-input');
  const el = document.getElementById('budget-error');
  el.classList.remove('show');
  try{
    TRIP = await apiFetch(TRIPS_URL + TRIP.trip.id + '/update/', 'POST', { budget: raw === '' ? null : raw });
    loadTrips();
    renderTrip();
  }catch(e){
    if(e.status === 401){ window.location.reload(); return; }
    el.textContent = e.message; el.classList.add('show');
  }
}

async function addMember(){
  const el = document.getElementById('member-error');
  el.classList.remove('show');
  const name = getVal('member-name');
  if(!name) return;
  try{
    TRIP = await apiFetch(TRIPS_URL + TRIP.trip.id + '/members/', 'POST', { name: name });
    renderTrip();
  }catch(e){
    if(e.status === 401){ window.location.reload(); return; }
    el.textContent = e.message; el.classList.add('show');
  }
}
async function removeMember(id){
  if(!confirm('Remove this person from the trip? Expenses they paid will show "Payer not set".')) return;
  await tripCall('members/' + id + '/delete/', {});
}

function showExpenseForm(id){ FORM = { kind: 'expense', id: id }; drawExpenseForm(); }

function drawExpenseForm(){
  const slot = document.getElementById('expense-form-slot');
  if(!slot) return;
  const e = FORM.id ? TRIP.expenses.find(x => x.id === FORM.id) : null;
  const checked = e && e.split_with.length ? e.split_with : TRIP.members.map(m => m.id);
  slot.innerHTML = `
    <div class="inline-form">
      <h4>${e ? 'Edit expense' : 'New expense'}</h4>
      <div class="field"><label>CATEGORY</label><select id="x-cat">${CFG.expense_categories.map(c => `<option value="${c.key}">${escapeHtml(c.label)}</option>`).join('')}</select></div>
      <div class="field"><label>WHAT FOR</label><input type="text" id="x-desc" maxlength="120" placeholder="e.g. Dinner at the beach"></div>
      <div class="two-col">
        <div class="field"><label>ESTIMATED (&#8369;)</label><input type="number" id="x-est" min="0" step="0.01"></div>
        <div class="field"><label>ACTUAL (&#8369;)</label><input type="number" id="x-act" min="0" step="0.01"></div>
      </div>
      <div class="field"><label>PAID BY</label><select id="x-paid"><option value="">Not set</option>${TRIP.members.map(m => `<option value="${m.id}">${escapeHtml(m.name)}</option>`).join('')}</select></div>
      <div class="field"><label>SPLIT BETWEEN</label>
        <div class="check-list">${TRIP.members.map(m => `<label class="check-row"><input type="checkbox" class="x-split" value="${m.id}" ${checked.includes(m.id) ? 'checked' : ''}> ${escapeHtml(m.name)}</label>`).join('')}</div>
      </div>
      <div class="field"><label>DATE (OPTIONAL)</label><input type="date" id="x-date"></div>
      <div class="auth-error" id="form-error"></div>
      <div class="form-actions">
        <button class="btn-primary small" onclick="saveExpense()">Save</button>
        <button class="btn-ghost" onclick="closeForm()">Cancel</button>
      </div>
    </div>`;
  setVal('x-cat', e ? e.category : 'food');
  setVal('x-desc', e ? e.description : '');
  setVal('x-est', e && e.estimated ? e.estimated : '');
  setVal('x-act', e && e.actual != null ? e.actual : '');
  setVal('x-paid', e && e.paid_by ? e.paid_by : '');
  setVal('x-date', e ? e.date : '');
}

async function saveExpense(){
  const boxes = Array.from(document.querySelectorAll('.x-split'));
  const picked = boxes.filter(b => b.checked).map(b => Number(b.value));
  if(picked.length === 0){ formError('Pick at least one person to split with.'); return; }
  const payload = {
    category: getVal('x-cat'), description: getVal('x-desc'), estimated: getVal('x-est'), actual: getVal('x-act'),
    paid_by: getVal('x-paid') || null,
    split_with: picked.length === boxes.length ? [] : picked,     // empty = everyone
    date: getVal('x-date')
  };
  await tripCall(FORM.id ? 'expenses/' + FORM.id + '/' : 'expenses/', payload);
}
async function deleteExpense(id){
  if(!confirm('Remove this expense?')) return;
  await tripCall('expenses/' + id + '/delete/', {});
}

// load the profile once at start-up so defaults (travelers, budget, pace) are ready
loadProfile();
