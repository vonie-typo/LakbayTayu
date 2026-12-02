// Login pages always open with empty fields.
// Browsers (especially Chrome) may drop a saved username/password into the form when the page loads
// or when you come back with the Back button. Fields marked data-fresh are cleared shortly after the
// page is shown, unless the person has already started typing in them.
// (The dots, Caps Lock warning and busy button live in password-toggle.js, which every page loads.)
(function () {
  var fields = document.querySelectorAll('[data-fresh]');
  if (!fields.length) return;

  fields.forEach(function (f) {
    f.addEventListener('input', function () { f.dataset.touched = '1'; });
    f.addEventListener('keydown', function () { f.dataset.touched = '1'; });
  });

  function wipe() {
    fields.forEach(function (f) { if (!f.dataset.touched) f.value = ''; });
  }

  window.addEventListener('pageshow', function (e) {
    // Only a page restored with the Back button starts over; on a normal load the person may
    // already be typing before 'pageshow' fires, and what they typed must be kept.
    if (e.persisted) fields.forEach(function (f) { delete f.dataset.touched; });
    wipe();
    // autofill can arrive a moment after the page appears, so clear again a few times
    [150, 500, 1200].forEach(function (ms) { setTimeout(wipe, ms); });
  });
})();
