/* Mintbook progressive enhancements. */
(function () {
  "use strict";

  /* Theme ---------------------------------------------------------------- */
  var root = document.documentElement;
  var themeToggle = document.querySelector("[data-theme-toggle]");

  function syncThemeLabel() {
    if (!themeToggle) return;
    var isDark = root.getAttribute("data-theme") === "dark";
    themeToggle.setAttribute(
      "aria-label",
      isDark ? "Switch to light theme" : "Switch to dark theme"
    );
    themeToggle.setAttribute("aria-pressed", String(isDark));
  }

  if (themeToggle) {
    syncThemeLabel();
    themeToggle.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try {
        localStorage.setItem("mintbook-theme", next);
      } catch (error) {
        /* Storage can be unavailable in private modes. */
      }
      syncThemeLabel();
    });
  }

  /* Mobile navigation ---------------------------------------------------- */
  var sidebar = document.getElementById("sidebar");
  var openButton = document.querySelector("[data-sidebar-open]");
  var closeButtons = document.querySelectorAll("[data-sidebar-close]");

  function setSidebar(open) {
    document.body.classList.toggle("sidebar-open", open);
    if (openButton) openButton.setAttribute("aria-expanded", String(open));
    if (open && sidebar) {
      var close = sidebar.querySelector(".sidebar__close");
      if (close) close.focus();
    } else if (!open && openButton) {
      openButton.focus();
    }
  }

  if (openButton) {
    openButton.setAttribute("aria-expanded", "false");
    openButton.setAttribute("aria-controls", "sidebar");
    openButton.addEventListener("click", function () {
      setSidebar(true);
    });
  }

  closeButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      setSidebar(false);
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.body.classList.contains("sidebar-open")) {
      setSidebar(false);
    }
  });

  window.addEventListener("resize", function () {
    if (window.innerWidth > 900 && document.body.classList.contains("sidebar-open")) {
      document.body.classList.remove("sidebar-open");
      if (openButton) openButton.setAttribute("aria-expanded", "false");
    }
  });

  /* Password visibility -------------------------------------------------- */
  document.querySelectorAll("[data-password-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var group = button.closest(".input-group");
      var input = group ? group.querySelector("[data-password-input]") : null;
      if (!input) return;
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      button.classList.toggle("is-visible", show);
      button.setAttribute("aria-pressed", String(show));
      button.setAttribute("aria-label", show ? "Hide password" : "Show password");
      input.focus({ preventScroll: true });
    });
  });

  /* Flash messages ------------------------------------------------------- */
  function dismissToast(toast) {
    if (!toast || toast.classList.contains("is-leaving")) return;
    toast.classList.add("is-leaving");
    window.setTimeout(function () {
      toast.remove();
    }, 210);
  }

  document.querySelectorAll(".toast").forEach(function (toast) {
    var close = toast.querySelector("[data-dismiss-toast]");
    if (close) {
      close.addEventListener("click", function () {
        dismissToast(toast);
      });
    }
    var delay = toast.classList.contains("toast--error") ? 9000 : 6000;
    var timer = window.setTimeout(function () {
      dismissToast(toast);
    }, delay);
    toast.addEventListener("mouseenter", function () {
      window.clearTimeout(timer);
    });
  });

  /* Destructive actions -------------------------------------------------- */
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var message = form.getAttribute("data-confirm") || "Are you sure?";
      if (!window.confirm(message)) {
        event.preventDefault();
      }
    });
  });

  /* Account number reveal & copy ---------------------------------------- */
  document.querySelectorAll("[data-reveal-account]").forEach(function (button) {
    button.addEventListener("click", function () {
      var digits = document.querySelector("[data-account-number]");
      if (!digits) return;
      var revealed = button.getAttribute("aria-pressed") === "true";
      var next = !revealed;
      digits.textContent = next
        ? digits.getAttribute("data-revealed")
        : digits.getAttribute("data-masked");
      button.setAttribute("aria-pressed", String(next));
      button.classList.toggle("is-visible", next);
      button.setAttribute(
        "aria-label",
        next ? "Hide account number" : "Reveal account number"
      );
    });
  });

  function copyText(value, button) {
    function feedback(ok) {
      var actions = button.closest(".bank-card__number-actions");
      var label = actions ? actions.querySelector(".copy-feedback") : null;
      if (label) {
        label.textContent = ok ? "Copied" : "Copy failed";
        window.setTimeout(function () {
          label.textContent = "";
        }, 2000);
      }
    }

    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(value).then(
        function () { feedback(true); },
        function () { feedback(false); }
      );
      return;
    }

    var helper = document.createElement("textarea");
    helper.value = value;
    helper.setAttribute("readonly", "");
    helper.style.position = "fixed";
    helper.style.opacity = "0";
    document.body.appendChild(helper);
    helper.select();
    try {
      document.execCommand("copy");
      feedback(true);
    } catch (error) {
      feedback(false);
    }
    helper.remove();
  }

  document.querySelectorAll("[data-copy-value]").forEach(function (button) {
    button.addEventListener("click", function () {
      copyText(button.getAttribute("data-copy-value"), button);
    });
  });

  /* Quick amount chips --------------------------------------------------- */
  document.querySelectorAll("[data-quick-amount]").forEach(function (button) {
    button.addEventListener("click", function () {
      var form = button.closest("form");
      var input = form ? form.querySelector("[data-money-input]") : null;
      if (!input) return;
      input.value = button.getAttribute("data-quick-amount");
      input.focus({ preventScroll: true });
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
  });

  /* Demo login shortcut -------------------------------------------------- */
  document.querySelectorAll("[data-demo-fill]").forEach(function (button) {
    button.addEventListener("click", function () {
      var email = document.getElementById("email");
      var password = document.getElementById("password");
      if (!email || !password) return;
      email.value = "demo@mintbook.app";
      password.value = "Mintbook@123";
      password.focus();
    });
  });

  /* Print ---------------------------------------------------------------- */
  document.querySelectorAll("[data-print-page]").forEach(function (button) {
    button.addEventListener("click", function () {
      window.print();
    });
  });
})();
