import { $ } from "../dom.js";

export function confirmAction(message, title = "Confirm Action") {
  const modal = $("confirmModal");
  const backdrop = $("confirmModalBackdrop");
  const titleEl = $("confirmModalTitle");
  const messageEl = $("confirmModalMessage");
  const yesBtn = $("confirmModalYes");
  const noBtn = $("confirmModalNo");

  if (!modal || !backdrop || !titleEl || !messageEl || !yesBtn || !noBtn) {
    return Promise.resolve(window.confirm(message));
  }

  titleEl.textContent = String(title || "Confirm Action");
  messageEl.textContent = String(message || "Are you sure?");
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");

  return new Promise((resolve) => {
    let done = false;
    const finish = (ok) => {
      if (done) return;
      done = true;
      modal.classList.remove("open");
      modal.setAttribute("aria-hidden", "true");
      yesBtn.removeEventListener("click", onYes);
      noBtn.removeEventListener("click", onNo);
      backdrop.removeEventListener("click", onNo);
      window.removeEventListener("keydown", onKeyDown);
      resolve(Boolean(ok));
    };
    const onYes = () => finish(true);
    const onNo = () => finish(false);
    const onKeyDown = (evt) => {
      if (evt.key === "Escape") finish(false);
      if (evt.key === "Enter") finish(true);
    };

    yesBtn.addEventListener("click", onYes);
    noBtn.addEventListener("click", onNo);
    backdrop.addEventListener("click", onNo);
    window.addEventListener("keydown", onKeyDown);
    noBtn.focus();
  });
}
