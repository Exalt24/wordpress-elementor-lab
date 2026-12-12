/* Stand-in for an ad network wrapper script: it only marks each ad slot as filled so a check can see the slot was reached. It loads nothing from outside. */
document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('.ad-slot').forEach(function (slot) { slot.setAttribute('data-filled', 'stand-in'); });
});
