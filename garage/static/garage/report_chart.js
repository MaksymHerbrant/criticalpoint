/*
 * Графіки показників у звіті тесту (KAN-35).
 * Дані приходять із сервера через json_script (#chart-data).
 * Пороги — пунктирні лінії, значення — точки: колір і форма залежать від стану
 * (норма — коло, попередження — трикутник, критично — ромб більшого розміру).
 */
(function () {
  "use strict";

  var source = document.getElementById("chart-data");
  if (!source || typeof window.Chart === "undefined") return;

  var groups = JSON.parse(source.textContent);
  var css = getComputedStyle(document.documentElement);
  function token(name) { return css.getPropertyValue(name).trim(); }

  var COLORS = {
    ok: token("--ok-lamp"),
    warning: token("--warn-lamp"),
    critical: token("--crit-lamp"),
    ink: token("--ink"),
    muted: token("--muted"),
    grid: token("--line-soft")
  };
  var SHAPES = { ok: "circle", warning: "triangle", critical: "rectRot" };
  var RADIUS = { ok: 6, warning: 7, critical: 9 };

  Chart.defaults.font.family = token("--font-body");
  Chart.defaults.font.size = 12;
  Chart.defaults.color = COLORS.muted;

  function thresholdDatasets(values, color, dash, label, xMin, xMax) {
    return (values || []).map(function (y) {
      return {
        type: "line",
        label: label,
        data: [{ x: xMin, y: y }, { x: xMax, y: y }],
        borderColor: color,
        borderWidth: 2,
        borderDash: dash,
        pointRadius: 0,
        pointHitRadius: 0,
        fill: false,
        order: 2
      };
    });
  }

  function tickLabel(point) {
    if (!point) return "";
    if (!point.position_label) return "Виміряно";
    return point.position_label.split(" "); // два рядки: «переднє» / «ліве»
  }

  groups.forEach(function (group) {
    var canvas = document.getElementById("chart-" + group.parameter);
    if (!canvas) return;

    var points = group.points;
    var xMin = 0.5;
    var xMax = points.length + 0.5;

    var datasets = []
      .concat(thresholdDatasets(group.thresholds.critical, COLORS.critical, [6, 4], "Критичний поріг", xMin, xMax))
      .concat(thresholdDatasets(group.thresholds.warning, COLORS.warning, [2, 3], "Поріг попередження", xMin, xMax));

    datasets.push({
      type: "scatter",
      label: "Значення",
      data: points.map(function (p) { return { x: p.x, y: p.value }; }),
      pointStyle: points.map(function (p) { return SHAPES[p.status]; }),
      pointRadius: points.map(function (p) { return RADIUS[p.status]; }),
      pointHoverRadius: points.map(function (p) { return RADIUS[p.status] + 2; }),
      pointBackgroundColor: points.map(function (p) { return COLORS[p.status]; }),
      pointBorderColor: COLORS.ink,
      pointBorderWidth: 1,
      order: 1
    });

    new Chart(canvas, {
      type: "scatter",
      data: { datasets: datasets },
      options: {
        animation: false,
        maintainAspectRatio: false,
        layout: { padding: { top: 6, right: 4 } },
        scales: {
          x: {
            type: "linear",
            min: xMin,
            max: xMax,
            grid: { display: false },
            border: { color: COLORS.grid },
            ticks: {
              stepSize: 1,
              autoSkip: false,
              callback: function (value) {
                return Number.isInteger(value) ? tickLabel(points[value - 1]) : "";
              }
            }
          },
          y: {
            min: group.y_min,
            max: group.y_max,
            grid: { color: COLORS.grid },
            border: { display: false },
            title: { display: true, text: group.unit }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            filter: function (item) { return item.dataset.type === "scatter"; },
            callbacks: {
              title: function (items) {
                var p = points[items[0].dataIndex];
                return p.position_label ? group.label + ", " + p.position_label : group.label;
              },
              label: function (item) {
                var p = points[item.dataIndex];
                return p.value + " " + group.unit + ": " + p.status_label.toLowerCase();
              }
            }
          }
        }
      }
    });

    var card = canvas.closest(".chart-card");
    if (card) card.classList.add("is-drawn");
  });
})();
