(function () {
  "use strict";

  const storageKey = "ai-tools-theme";
  const root = document.documentElement;
  const validThemes = ["dark", "light"];

  function readStoredTheme() {
    try {
      const savedTheme = window.localStorage.getItem(storageKey);
      return validThemes.includes(savedTheme) ? savedTheme : null;
    } catch (error) {
      console.warn("Preferensi tema browser tidak dapat dibaca.", error);
      return null;
    }
  }

  function systemTheme() {
    return window.matchMedia("(prefers-color-scheme: light)").matches
      ? "light"
      : "dark";
  }

  function applyTheme(theme, persist) {
    if (!validThemes.includes(theme)) {
      return;
    }

    root.dataset.theme = theme;

    if (persist) {
      try {
        window.localStorage.setItem(storageKey, theme);
      } catch (error) {
        console.warn("Preferensi tema browser tidak dapat disimpan.", error);
      }
    }

    const label = document.querySelector("[data-theme-label]");
    const toggle = document.querySelector("[data-theme-toggle]");
    if (label) {
      label.textContent = theme === "dark" ? "Mode terang" : "Mode gelap";
    }
    if (toggle) {
      toggle.setAttribute(
        "aria-label",
        theme === "dark" ? "Ganti ke tema terang" : "Ganti ke tema gelap",
      );
    }

    document.querySelectorAll("[data-theme-choice]").forEach((button) => {
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.themeChoice === theme),
      );
    });
  }

  applyTheme(readStoredTheme() || systemTheme(), false);

  document.addEventListener("DOMContentLoaded", () => {
    const toggle = document.querySelector("[data-theme-toggle]");
    if (toggle) {
      toggle.addEventListener("click", () => {
        applyTheme(root.dataset.theme === "dark" ? "light" : "dark", true);
      });
    }

    document.querySelectorAll("[data-theme-choice]").forEach((button) => {
      button.addEventListener("click", () => {
        applyTheme(button.dataset.themeChoice, true);
      });
    });

    const menuToggle = document.querySelector("[data-sidebar-toggle]");
    const menuClose = document.querySelectorAll("[data-sidebar-close]");

    function setMenuOpen(isOpen) {
      document.body.classList.toggle("sidebar-open", isOpen);
      if (menuToggle) {
        menuToggle.setAttribute("aria-expanded", String(isOpen));
        menuToggle.setAttribute(
          "aria-label",
          isOpen ? "Tutup navigasi" : "Buka navigasi",
        );
      }
    }

    if (menuToggle) {
      menuToggle.addEventListener("click", () => {
        setMenuOpen(menuToggle.getAttribute("aria-expanded") !== "true");
      });
    }

    menuClose.forEach((element) => {
      element.addEventListener("click", () => setMenuOpen(false));
    });

    document.querySelectorAll(".primary-nav a").forEach((link) => {
      link.addEventListener("click", () => setMenuOpen(false));
    });

    const auditForm = document.querySelector("#new-audit-form");
    if (auditForm) {
      auditForm.addEventListener("submit", (event) => {
        if (!auditForm.reportValidity()) {
          event.preventDefault();
          return;
        }
        const status = auditForm.querySelector(".form-status");
        const submit = auditForm.querySelector("button[type='submit']");
        if (status) {
          status.hidden = false;
        }
        if (submit) {
          submit.disabled = true;
        }
      });
    }
  });
})();
