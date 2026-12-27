/* Cart Pulse — Lightweight Vanilla JS Storefront Interactivity */
(function () {
  "use strict";

  // Render Lucide icons if loaded
  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    refreshIcons();

    // Account dropdown toggle
    var acctBtn = document.getElementById("accountMenuBtn");
    var acctMenu = document.getElementById("accountDropdownMenu");
    if (acctBtn && acctMenu) {
      acctBtn.addEventListener("click", function (e) {
        e.stopPropagation();
        var open = acctMenu.classList.toggle("open");
        acctBtn.setAttribute("aria-expanded", String(open));
      });
      document.addEventListener("click", function (e) {
        if (!acctMenu.contains(e.target) && e.target !== acctBtn) {
          acctMenu.classList.remove("open");
          acctBtn.setAttribute("aria-expanded", "false");
        }
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") {
          acctMenu.classList.remove("open");
          acctBtn.setAttribute("aria-expanded", "false");
        }
      });
    }

    // Mobile nav drawer
    var mobileToggle = document.getElementById("mobileMenuToggle");
    var mobileDrawer = document.getElementById("mobileDrawer");
    if (mobileToggle && mobileDrawer) {
      mobileToggle.addEventListener("click", function () {
        var open = mobileDrawer.classList.toggle("open");
        mobileToggle.setAttribute("aria-expanded", String(open));
      });
    }

    // Mobile filter drawer on catalog pages
    var filterToggle = document.getElementById("mobileFilterToggle");
    var filterPanel = document.getElementById("catalogFilterPanel");
    if (filterToggle && filterPanel) {
      filterToggle.addEventListener("click", function () {
        var open = filterPanel.classList.toggle("open");
        filterToggle.setAttribute("aria-expanded", String(open));
      });
    }

    // Dismissible flash alerts
    document.querySelectorAll("[data-dismiss-alert]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var alertEl = btn.closest(".alert");
        if (alertEl) alertEl.remove();
      });
    });

    // Product detail gallery thumbnail switcher
    var mainImg = document.getElementById("pdpMainImage");
    document.querySelectorAll(".pdp-thumb").forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        var src = thumb.getAttribute("data-src");
        var alt = thumb.getAttribute("data-alt");
        if (mainImg && src) {
          mainImg.src = src;
          if (alt) mainImg.alt = alt;
        }
        document.querySelectorAll(".pdp-thumb").forEach(function (t) {
          t.classList.remove("active");
        });
        thumb.classList.add("active");
      });
    });

    // Quantity stepper buttons on PDP / Cart
    document.querySelectorAll("[data-qty-step]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var delta = parseInt(btn.getAttribute("data-qty-step"), 10);
        var wrap = btn.closest(".qty-control");
        if (!wrap) return;
        var input = wrap.querySelector("input[type='number']");
        if (!input) return;
        var min = parseInt(input.min || "1", 10);
        var max = parseInt(input.max || "99", 10);
        var val = parseInt(input.value || "1", 10) + delta;
        if (val < min) val = min;
        if (val > max) val = max;
        input.value = val;
        // Also sync optional Buy Now hidden input
        var buyNowQty = document.getElementById("buyNowQty");
        if (buyNowQty) buyNowQty.value = val;
      });
    });

    // Keep Buy Now quantity synced if user types directly
    var pdpQtyInput = document.getElementById("pdpQtyInput");
    var buyNowQty = document.getElementById("buyNowQty");
    if (pdpQtyInput && buyNowQty) {
      pdpQtyInput.addEventListener("input", function () {
        buyNowQty.value = pdpQtyInput.value;
      });
    }

    // Progressive enhancement: AJAX wishlist toggle with graceful form fallback
    document.querySelectorAll("form.js-wishlist-form").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var btn = form.querySelector("button.wishlist-btn");
        var formData = new FormData(form);
        fetch(form.action, {
          method: "POST",
          body: formData,
          headers: { Accept: "application/json" },
        })
          .then(function (resp) {
            return resp.json().then(function (data) {
              return { status: resp.status, data: data };
            });
          })
          .then(function (res) {
            if (res.status === 401 && res.data.redirect) {
              window.location.href = res.data.redirect;
              return;
            }
            if (res.data && res.data.ok) {
              if (btn) {
                btn.classList.toggle("saved", Boolean(res.data.saved));
                btn.setAttribute(
                  "aria-label",
                  res.data.saved ? "Remove from wishlist" : "Add to wishlist"
                );
              }
              var badge = document.getElementById("headerWishlistBadge");
              if (badge) {
                badge.textContent = res.data.wishlist_count;
                badge.style.display = res.data.wishlist_count > 0 ? "inline-flex" : "none";
              }
            }
          })
          .catch(function () {
            // Fall back to regular form submission if fetch fails
            form.submit();
          });
      });
    });

    // Prevent double-submit on checkout order placement
    document.querySelectorAll("form[data-prevent-double-submit]").forEach(function (form) {
      form.addEventListener("submit", function () {
        var btn = form.querySelector("button[type='submit']");
        if (btn && !btn.disabled) {
          btn.disabled = true;
          btn.dataset.originalText = btn.textContent;
          btn.textContent = "Processing...";
        }
      });
    });

    // Checkout: toggle new address fields
    var newAddrBox = document.getElementById("newAddressFields");
    document.querySelectorAll("input[name='address_mode']").forEach(function (radio) {
      radio.addEventListener("change", function () {
        if (!newAddrBox) return;
        newAddrBox.style.display = radio.value === "new" && radio.checked ? "block" : "none";
      });
    });
  });
})();
