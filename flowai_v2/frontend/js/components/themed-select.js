const SELECTOR = 'select:not([multiple]):not([data-native-select="true"])';

const controls = new Map();
let openSelect = null;
let syncTimer = null;

function _closeOpen() {
  if (!openSelect) return;
  const ctrl = controls.get(openSelect);
  if (!ctrl) {
    openSelect = null;
    return;
  }
  ctrl.root.classList.remove("open");
  ctrl.menu.hidden = true;
  openSelect = null;
}

function _setOpen(selectEl, open) {
  const ctrl = controls.get(selectEl);
  if (!ctrl) return;
  if (open) {
    if (openSelect && openSelect !== selectEl) _closeOpen();
    ctrl.root.classList.add("open");
    ctrl.menu.hidden = false;
    openSelect = selectEl;
    return;
  }
  ctrl.root.classList.remove("open");
  ctrl.menu.hidden = true;
  if (openSelect === selectEl) openSelect = null;
}

function _syncFromNative(selectEl) {
  const ctrl = controls.get(selectEl);
  if (!ctrl) return;
  const selected = selectEl.selectedOptions?.[0];
  ctrl.value.textContent = selected?.textContent?.trim() || "Select...";
  ctrl.button.classList.toggle("is-placeholder", !selected || !String(selectEl.value || "").trim());
  const options = ctrl.menu.querySelectorAll(".ff-select-option");
  options.forEach((node) => {
    const opt = node;
    const selectedValue = String(selectEl.value ?? "");
    const optionValue = String(opt.getAttribute("data-value") ?? "");
    const isSelected = optionValue === selectedValue;
    opt.classList.toggle("selected", isSelected);
    opt.setAttribute("aria-selected", isSelected ? "true" : "false");
  });
  if (selectEl.disabled) {
    ctrl.root.classList.add("disabled");
    ctrl.button.setAttribute("aria-disabled", "true");
  } else {
    ctrl.root.classList.remove("disabled");
    ctrl.button.removeAttribute("aria-disabled");
  }
}

function _buildOptions(selectEl) {
  const ctrl = controls.get(selectEl);
  if (!ctrl) return;
  ctrl.menu.innerHTML = "";
  const opts = Array.from(selectEl.options || []);
  for (const option of opts) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "ff-select-option";
    item.setAttribute("role", "option");
    item.setAttribute("data-value", String(option.value ?? ""));
    item.disabled = option.disabled;
    item.textContent = option.textContent || option.label || String(option.value || "");
    item.addEventListener("click", () => {
      if (option.disabled) return;
      selectEl.value = option.value;
      selectEl.dispatchEvent(new Event("change", { bubbles: true }));
      _syncFromNative(selectEl);
      _setOpen(selectEl, false);
    });
    ctrl.menu.appendChild(item);
  }
  _syncFromNative(selectEl);
}

function _decorate(selectEl) {
  if (controls.has(selectEl)) return;
  selectEl.classList.add("ff-select-native");

  const root = document.createElement("div");
  root.className = "ff-select";

  const button = document.createElement("button");
  button.type = "button";
  button.className = "ff-select-trigger";
  button.setAttribute("aria-haspopup", "listbox");
  button.setAttribute("aria-expanded", "false");

  const value = document.createElement("span");
  value.className = "ff-select-value";
  value.textContent = "Select...";

  const chevron = document.createElement("span");
  chevron.className = "ff-select-chevron";
  chevron.textContent = "";

  button.appendChild(value);
  button.appendChild(chevron);

  const menu = document.createElement("div");
  menu.className = "ff-select-menu";
  menu.setAttribute("role", "listbox");
  menu.hidden = true;

  root.appendChild(button);
  root.appendChild(menu);
  selectEl.insertAdjacentElement("afterend", root);

  controls.set(selectEl, { root, button, value, menu });
  _buildOptions(selectEl);

  button.addEventListener("click", () => {
    if (selectEl.disabled) return;
    const opening = !root.classList.contains("open");
    _setOpen(selectEl, opening);
    button.setAttribute("aria-expanded", opening ? "true" : "false");
  });

  selectEl.addEventListener("change", () => _syncFromNative(selectEl));

  const observer = new MutationObserver(() => _buildOptions(selectEl));
  observer.observe(selectEl, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled"] });
}

export function initThemedSelects(root = document) {
  const selects = Array.from(root.querySelectorAll(SELECTOR));
  for (const sel of selects) _decorate(sel);

  if (!syncTimer) {
    syncTimer = window.setInterval(() => {
      controls.forEach((_, selectEl) => _syncFromNative(selectEl));
    }, 250);
  }
}

document.addEventListener("click", (evt) => {
  if (!openSelect) return;
  const ctrl = controls.get(openSelect);
  if (!ctrl) return;
  const target = evt.target;
  if (!(target instanceof Node)) return;
  if (ctrl.root.contains(target) || openSelect.contains(target)) return;
  _closeOpen();
});

window.addEventListener("resize", _closeOpen);
window.addEventListener("scroll", _closeOpen, true);
