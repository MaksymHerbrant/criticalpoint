/*
 * Спільна поведінка сторінок (підключається в base.html).
 *
 * Таблиця, ширша за екран, прокручується горизонтально. Щоб її можна було
 * прогорнути з клавіатури, вона має отримувати фокус (WCAG 2.1.1,
 * правило axe «scrollable-region-focusable»).
 */
(function () {
  "use strict";

  function markScrollableTables() {
    document.querySelectorAll(".table-data").forEach(function (table) {
      var scrollable = table.scrollWidth > table.clientWidth + 1;
      if (scrollable && !table.hasAttribute("tabindex")) {
        table.setAttribute("tabindex", "0");
        table.dataset.scrollFocus = "1";
      } else if (!scrollable && table.dataset.scrollFocus) {
        table.removeAttribute("tabindex");
        delete table.dataset.scrollFocus;
      }
    });
  }

  var timer;
  window.addEventListener("resize", function () {
    clearTimeout(timer);
    timer = setTimeout(markScrollableTables, 150);
  });
  markScrollableTables();
})();
