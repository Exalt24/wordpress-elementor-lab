// SCORM 1.2 runtime for one SCO: find the LMS API, resume where the learner stopped, score the quiz, report completion.
(function () {
  function findApi(win) {
    for (var i = 0; win && i < 10; i++) {
      if (win.API) return win.API;
      if (win.parent === win) break;
      win = win.parent;
    }
    return null;
  }
  var api = findApi(window) || (window.opener ? findApi(window.opener) : null);
  var live = !!api && api.LMSInitialize('') === 'true';
  var get = function (k) { return live ? api.LMSGetValue(k) : ''; };
  var set = function (k, v) { if (live) api.LMSSetValue(k, String(v)); };
  var save = function () { if (live) api.LMSCommit(''); };
  document.getElementById('offline').hidden = live;

  var started = Date.now();
  var pages = document.querySelectorAll('.page');
  var done = /^(passed|completed)$/.test(get('cmi.core.lesson_status'));
  if (!done) set('cmi.core.lesson_status', 'incomplete');
  var at = parseInt(get('cmi.core.lesson_location'), 10);
  if (!(at >= 0 && at < pages.length)) at = 0;

  function show(n) {
    at = n;
    pages.forEach(function (p, i) { p.hidden = i !== n; });
    document.getElementById('back').disabled = n === 0;
    document.getElementById('next').disabled = n === pages.length - 1;
    document.getElementById('count').textContent = 'Page ' + (n + 1) + ' of ' + pages.length;
    set('cmi.core.lesson_location', n);
    save();
  }
  document.getElementById('back').onclick = function () { show(at - 1); };
  document.getElementById('next').onclick = function () { show(at + 1); };

  document.querySelector('form').onsubmit = function (event) {
    event.preventDefault();
    var sets = document.querySelectorAll('fieldset');
    var right = 0, answered = 0, picks = [];
    sets.forEach(function (f) {
      var picked = f.querySelector('input:checked');
      picks.push(picked ? picked.value : '');
      if (picked) answered++;
      if (picked && picked.value === f.dataset.answer) right++;
    });
    var result = document.getElementById('result');
    if (answered < sets.length) { result.textContent = 'Answer every question first.'; return; }
    var score = Math.round((100 * right) / sets.length);
    var passed = score >= Number(document.body.dataset.pass);
    set('cmi.core.score.min', 0);
    set('cmi.core.score.max', 100);
    set('cmi.core.score.raw', score);
    set('cmi.core.lesson_status', passed ? 'passed' : 'failed');
    set('cmi.suspend_data', picks.join(','));
    save();
    result.textContent = 'You scored ' + score + '%. ' + (passed ? 'Passed.' : 'Read the lessons again and resubmit.');
  };

  var closed = false;
  function finish() {
    if (closed || !live) return;
    closed = true;
    var s = Math.floor((Date.now() - started) / 1000);
    var two = function (n) { return (n < 10 ? '0' : '') + n; };
    set('cmi.core.session_time', two(Math.floor(s / 3600)) + ':' + two(Math.floor(s / 60) % 60) + ':' + two(s % 60));
    set('cmi.core.exit', /^(passed|completed)$/.test(get('cmi.core.lesson_status')) ? '' : 'suspend');
    save();
    api.LMSFinish('');
  }
  window.addEventListener('pagehide', finish);
  window.addEventListener('beforeunload', finish);

  show(at);
})();
