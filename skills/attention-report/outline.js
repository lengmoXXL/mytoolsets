(() => {
  const root = document.documentElement;
  const isChinese = (root.lang || "").toLowerCase().startsWith("zh");
  const themeKey = "attention-report-theme";

  function setupTheme() {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "theme-toggle";
    button.innerHTML = `
      <svg class="theme-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>
      </svg>
      <svg class="theme-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="4"/>
        <path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2"/>
        <path d="M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>
      </svg>`;
    document.body.prepend(button);
    const sun = button.querySelector(".theme-sun");
    const moon = button.querySelector(".theme-moon");
    let dark = true;
    try {
      dark = localStorage.getItem(themeKey) !== "light";
    } catch {}
    function apply() {
      if (dark) delete root.dataset.theme;
      else root.dataset.theme = "light";
      sun.style.display = dark ? "" : "none";
      moon.style.display = dark ? "none" : "";
      const label = isChinese
        ? (dark ? "\u5207\u6362\u5230\u6d45\u8272\u4e3b\u9898" : "\u5207\u6362\u5230\u6697\u8272\u4e3b\u9898")
        : (dark ? "Switch to light theme" : "Switch to dark theme");
      button.setAttribute("aria-label", label);
      button.title = label;
    }
    apply();
    button.addEventListener("click", () => {
      dark = !dark;
      apply();
      try {
        localStorage.setItem(themeKey, dark ? "dark" : "light");
      } catch {}
    });
  }

  function setupOutline() {
    const outline = document.querySelector("nav.outline");
    if (!outline) return;

    const min = 144;
    const divider = document.createElement("div");
    divider.tabIndex = 0;
    divider.role = "separator";
    divider.ariaOrientation = "vertical";
    divider.ariaLabel = outline.ariaLabel;
    divider.ariaValueMin = min;
    outline.after(divider);

    let preferredWidth;
    function resize(width) {
      if (!divider.offsetWidth) return;
      const max = Math.floor(root.clientWidth * 0.45);
      const requested = width ?? preferredWidth ?? outline.offsetWidth;
      const size = Math.max(min, Math.min(max, Math.round(requested)));
      if (width !== undefined) preferredWidth = size;
      root.style.setProperty("--outline", size + "px");
      divider.ariaValueMax = max;
      divider.ariaValueNow = size;
    }
    window.addEventListener("resize", () => resize());
    resize();

    let offset;
    divider.onpointerdown = event => {
      if (!event.isPrimary || event.button !== 0) return;
      event.preventDefault();
      divider.focus();
      offset = event.clientX - outline.getBoundingClientRect().left;
      divider.setPointerCapture(event.pointerId);
    };
    divider.onpointermove = event => {
      if (!event.isPrimary || !divider.hasPointerCapture(event.pointerId)) return;
      const right = outline.getBoundingClientRect().right;
      resize(right - (event.clientX - offset));
    };
    divider.onkeydown = event => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      resize(outline.offsetWidth + (event.key === "ArrowLeft" ? 16 : -16));
    };
  }

  setupTheme();
  setupOutline();
})();
