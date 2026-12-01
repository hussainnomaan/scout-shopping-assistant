'use strict';
// Log-in and sign-up form. The session cookie is HttpOnly: this script never sees it.
(() => {
  const $ = s => document.querySelector(s);
  const signup = location.pathname === '/signup';
  if (signup) {
    document.title = 'Scout — Create an account';
    $('#auth-title').innerHTML = 'A better match, <em>made yours.</em>';
    $('#auth-heading').textContent = 'Create an account';
    $('#auth-sub').textContent = 'Pick a username (or use your email) and a password of at least 8 characters.';
    $('#name-field').hidden = false;
    $('#password').autocomplete = 'new-password';
    $('#auth-submit').firstChild.textContent = 'Create account ';
    $('#auth-switch').innerHTML = 'Already have an account? <a href="/login">Log in</a>';
  }
  if (signup) fetch('/api/auth/config').then(r => r.json()).then(c => { $('#invite-field').hidden = !c.invite_required; }).catch(() => {});
  const show = message => { const el = $('#auth-error'); el.textContent = message; el.hidden = !message; };
  $('#auth-form').addEventListener('submit', async event => {
    event.preventDefault();
    const username = $('#username').value.trim(), password = $('#password').value;
    if (username.length < 3) return show('Enter a username or email of at least 3 characters.');
    if (signup && password.length < 8) return show('Use a password of at least 8 characters.');
    if (!password) return show('Enter your password.');
    const body = {username, password};
    if (signup && $('#display-name').value.trim()) body.display_name = $('#display-name').value.trim();
    if (signup && !$('#invite-field').hidden) body.invite_code = $('#invite-code').value.trim();
    $('#auth-submit').disabled = true; show('');
    try {
      const response = await fetch(signup ? '/api/auth/signup' : '/api/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the fields and try again.');
      location.replace('/');
    } catch (error) { show(error.message); $('#auth-submit').disabled = false; $('#password').select(); }
  });
})();
