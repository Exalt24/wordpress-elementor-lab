// Accordion for the FAQ module. The server renders every answer visible (aria-expanded="true"), so without JavaScript a visitor
// still reads every answer. This script then closes the panels that data-open="false" asks for and from then on each button
// toggles its own panel and keeps aria-expanded in step.
(function () {
  document.querySelectorAll('[data-faq]').forEach(function (list) {
    var buttons = list.querySelectorAll('.faq__button');
    buttons.forEach(function (btn, i) {
      var first = document.getElementById(btn.getAttribute('aria-controls'));
      if (first && first.getAttribute('data-open') === 'false') {
        first.hidden = true;
        btn.setAttribute('aria-expanded', 'false');
      }
      btn.addEventListener('click', function () {
        var open = btn.getAttribute('aria-expanded') === 'true';
        btn.setAttribute('aria-expanded', open ? 'false' : 'true');
        var panel = document.getElementById(btn.getAttribute('aria-controls'));
        if (panel) panel.hidden = open;
      });
      // Arrow keys, Home and End move between the question buttons, as in the WAI-ARIA accordion pattern.
      btn.addEventListener('keydown', function (e) {
        var to = null;
        if (e.key === 'ArrowDown') to = (i + 1) % buttons.length;
        else if (e.key === 'ArrowUp') to = (i - 1 + buttons.length) % buttons.length;
        else if (e.key === 'Home') to = 0;
        else if (e.key === 'End') to = buttons.length - 1;
        if (to !== null) { e.preventDefault(); buttons[to].focus(); }
      });
    });
  });
})();
