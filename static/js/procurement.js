/* Small client-side helpers for the purchase-history view. */
(function () {
  'use strict';
  var form = document.querySelector('[data-testid="add-supplier-form"]');
  if (form) form.addEventListener('submit', function (event) {
    var name = form.elements.name.value.trim();
    if (!name) { event.preventDefault(); form.elements.name.focus(); }
  });
})();