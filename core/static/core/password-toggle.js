// Password boxes on every page (login, sign up, reset, settings, admin).
//
// 1. Dots without a password box: boxes with class pw-mask are text boxes drawn as dots. Chrome ignores
//    autocomplete="off" on type="password" and keeps offering every login saved for this address;
//    without a password box it offers none. A browser that cannot draw the dots gets a normal password box.
// 2. An eye button to show / hide the password.
// 3. "Caps Lock is on" under the boxes, when the page has an element with id caps-hint.
// 4. Buttons with data-busy-text say so after the form is sent and cannot be pressed twice.
(function(){
  var EYE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.9 17.9A10.9 10.9 0 0112 19C5 19 1 12 1 12a18.5 18.5 0 015.1-5.9M9.9 4.2A10.7 10.7 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.2 3.2M1 1l22 22"/><path d="M14.1 14.1a3 3 0 11-4.2-4.2"/></svg>';

  // 1. dots
  var dotsWork = window.CSS && CSS.supports && CSS.supports('-webkit-text-security', 'disc');
  document.querySelectorAll('input.pw-mask').forEach(function (f) {
    if (!dotsWork) { f.type = 'password'; f.classList.remove('pw-mask'); return; }
    // while hidden, copying or cutting must not hand out the password as plain text (pasting still works)
    ['copy', 'cut'].forEach(function (ev) {
      f.addEventListener(ev, function (e) { if (!f.classList.contains('pw-shown')) e.preventDefault(); });
    });
  });

  // 2. eye button
  document.querySelectorAll('input[type="password"], input.pw-mask').forEach(function(input){
    var wrap = document.createElement('div');
    wrap.className = 'pw-wrap';
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'pw-toggle';
    btn.setAttribute('aria-label', 'Show password');
    btn.innerHTML = EYE;
    wrap.appendChild(btn);

    btn.addEventListener('click', function(){
      var masked = input.classList.contains('pw-mask');
      var show = masked ? !input.classList.contains('pw-shown') : input.type === 'password';
      if (masked) input.classList.toggle('pw-shown', show);
      else input.type = show ? 'text' : 'password';
      btn.innerHTML = show ? EYE_OFF : EYE;
      btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      input.focus();
    });
  });

  // 3. Caps Lock warning
  var capsHint = document.getElementById('caps-hint');
  if (capsHint) {
    document.querySelectorAll('input.pw-mask, input[type="password"]').forEach(function (f) {
      function check(e) { if (e.getModifierState) capsHint.hidden = !e.getModifierState('CapsLock'); }
      f.addEventListener('keydown', check);
      f.addEventListener('keyup', check);
      f.addEventListener('blur', function () { capsHint.hidden = true; });
    });
  }

  // 4. busy buttons
  document.querySelectorAll('button[data-busy-text]').forEach(function (btn) {
    var label = btn.textContent;
    if (!btn.form) return;
    btn.form.addEventListener('submit', function () {
      btn.disabled = true; btn.setAttribute('aria-busy', 'true'); btn.textContent = btn.dataset.busyText;
    });
    // coming back with the Back button shows the normal button again
    window.addEventListener('pageshow', function () {
      btn.disabled = false; btn.removeAttribute('aria-busy'); btn.textContent = label;
    });
  });
})();
