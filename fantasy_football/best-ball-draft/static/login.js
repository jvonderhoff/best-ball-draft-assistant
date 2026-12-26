/* Shows a sign-in bar when the server refuses a change (app/auth.py). A bar, not a
 * redirect: leaving /rankings would lose unsaved edits. Sign in opens in a new tab,
 * then the same button works. */
(function () {
  var real = window.fetch;
  function bar() {
    if (document.getElementById('loginBar')) return;
    var d = document.createElement('div');
    d.id = 'loginBar';
    d.style.cssText = 'position:fixed;left:12px;right:12px;bottom:12px;z-index:9999;padding:12px 16px;'
      + 'background:#b45309;color:#fff;border-radius:8px;font:600 14px sans-serif';
    d.innerHTML = 'That did not go through: this browser is not signed in. '
      + '<a href="/login" target="_blank" rel="noopener" style="color:#fff;text-decoration:underline">Sign in</a>, then try again.';
    document.body.appendChild(d);
  }
  window.fetch = async function () {
    var r = await real.apply(this, arguments);
    if (r.status === 401 && new URL(r.url, location.href).origin === location.origin) {
      r.clone().json().then(function (b) { if (b && b.login) bar(); }).catch(function () {});
    } else if (r.ok && document.getElementById('loginBar') && (arguments[1] || {}).method) {
      document.getElementById('loginBar').remove();
    }
    return r;
  };
})();
