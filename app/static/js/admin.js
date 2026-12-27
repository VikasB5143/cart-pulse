/* Cart Pulse — Admin Dashboard JS (sidebar toggle + sales chart) */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }

    // Mobile admin sidebar toggle
    var btn = document.getElementById("adminSidebarToggle");
    var sidebar = document.getElementById("adminSidebar");
    if (btn && sidebar) {
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        sidebar.classList.toggle("open");
      });
      document.addEventListener("click", function (e) {
        if (window.innerWidth <= 860 && sidebar.classList.contains("open")) {
          if (!sidebar.contains(e.target) && e.target !== btn) {
            sidebar.classList.remove("open");
          }
        }
      });
    }

    // Dismissible flash alerts
    document.querySelectorAll("[data-dismiss-alert]").forEach(function (el) {
      el.addEventListener("click", function () {
        var alertEl = el.closest(".alert");
        if (alertEl) alertEl.remove();
      });
    });

    // Render SVG/Canvas sales bar+line chart using pure HTML5 Canvas (zero external CDN required)
    var canvas = document.getElementById("adminSalesChart");
    if (!canvas) return;
    var labels = JSON.parse(canvas.getAttribute("data-labels") || "[]");
    var values = JSON.parse(canvas.getAttribute("data-values") || "[]");
    drawSalesChart(canvas, labels, values);

    window.addEventListener("resize", function () {
      drawSalesChart(canvas, labels, values);
    });
  });

  function drawSalesChart(canvas, labels, values) {
    var parent = canvas.parentElement;
    var width = parent ? parent.clientWidth : 640;
    var height = parent ? parent.clientHeight : 250;
    var dpr = window.devicePixelRatio || 1;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    canvas.style.width = width + "px";
    canvas.style.height = height + "px";

    var ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, width, height);

    var padLeft = 58;
    var padRight = 18;
    var padTop = 20;
    var padBottom = 38;
    var plotW = width - padLeft - padRight;
    var plotH = height - padTop - padBottom;

    var maxVal = Math.max.apply(null, values.concat([100]));
    // Nice rounded ceiling
    var niceMax = Math.ceil(maxVal / 500) * 500;
    if (niceMax < 500) niceMax = 500;

    // Horizontal grid lines
    ctx.strokeStyle = "#EAECF0";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#667085";
    ctx.font = "11px Inter, system-ui, sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";

    var steps = 4;
    for (var s = 0; s <= steps; s++) {
      var frac = s / steps;
      var y = padTop + plotH - frac * plotH;
      ctx.beginPath();
      ctx.moveTo(padLeft, y);
      ctx.lineTo(width - padRight, y);
      ctx.stroke();
      var labelVal = Math.round(niceMax * frac);
      ctx.fillText("₹" + labelVal.toLocaleString("en-IN"), padLeft - 8, y);
    }

    if (!labels.length) return;
    var slotW = plotW / labels.length;
    var barW = Math.max(8, Math.min(28, slotW * 0.56));

    // Bars
    for (var i = 0; i < values.length; i++) {
      var val = values[i];
      var h = (val / niceMax) * plotH;
      var x = padLeft + i * slotW + (slotW - barW) / 2;
      var barY = padTop + plotH - h;

      ctx.fillStyle = val > 0 ? "#00BFA6" : "#EAECF0";
      var r = Math.min(5, barW / 2, Math.max(0, h));
      ctx.beginPath();
      ctx.moveTo(x, padTop + plotH);
      ctx.lineTo(x, barY + r);
      ctx.quadraticCurveTo(x, barY, x + r, barY);
      ctx.lineTo(x + barW - r, barY);
      ctx.quadraticCurveTo(x + barW, barY, x + barW, barY + r);
      ctx.lineTo(x + barW, padTop + plotH);
      ctx.closePath();
      ctx.fill();

      // X-axis labels (skip alternate on narrow widths)
      if (width >= 520 || i % 2 === 0 || i === labels.length - 1) {
        ctx.fillStyle = "#667085";
        ctx.font = "11px Inter, system-ui, sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillText(labels[i], padLeft + i * slotW + slotW / 2, padTop + plotH + 10);
      }
    }
  }
})();
