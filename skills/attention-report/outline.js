(() => {
  const outline = document.querySelector("nav.outline");
  if (!outline) return;

  const root = document.documentElement;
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
})();
