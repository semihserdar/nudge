// Keyboard use of the whole interface. An element takes a key with data-shortcut; the rows of a
// data-rows list are walked with the arrow keys. While a dialog is open only its own keys work.
(() => {
  if (window.nudgeKeyboard) return;
  window.nudgeKeyboard = true;

  const visible = (element) => element.getClientRects().length > 0;
  const scope = () => [...document.querySelectorAll(".q-dialog__inner")].filter(visible).pop() || document;
  const rowsOf = (list) => [...list.querySelectorAll("[data-row]")].filter(visible);

  function focusRow(list, index) {
    const rows = rowsOf(list);
    const row = rows[Math.max(0, Math.min(index, rows.length - 1))];
    if (row) {
      row.focus();
      row.scrollIntoView({ block: "nearest" });
    }
  }

  // An action replaces the list on the server's answer; the row that took the place gets focus.
  function focusAfterReplace(list, index, tries = 40) {
    // The wait does not run out while the action is still asking something in a dialog.
    const asking = scope() !== document;
    if (list.isConnected && (tries || asking)) {
      setTimeout(() => focusAfterReplace(list, index, asking ? 40 : tries - 1), 50);
      return;
    }
    const next = scope().querySelector("[data-rows]");
    if (next && (document.activeElement === document.body || !document.activeElement)) focusRow(next, index);
  }

  document.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.repeat && event.key.length === 1) return;
    const target = event.target;
    if (target.closest?.("input, textarea, select, [contenteditable], .q-menu")) return;
    const root = scope();
    const list = target.closest?.("[data-rows]") || root.querySelector("[data-rows]");
    const row = target.closest?.("[data-row]");

    if ((event.key === "ArrowDown" || event.key === "ArrowUp") && list && !target.closest?.(".q-tree, .q-btn-group")) {
      const at = row ? rowsOf(list).indexOf(row) : -1;
      focusRow(list, event.key === "ArrowDown" ? at + 1 : at - 1);
      event.preventDefault();
      return;
    }
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    const matches = (element) => element.dataset.shortcut === key && visible(element);
    // A key bound inside rows acts on the focused row only, never on the first one by accident.
    const inRow = row && [...row.querySelectorAll("[data-shortcut]")].find(matches);
    const button = inRow || [...root.querySelectorAll("[data-shortcut]")].find((e) => matches(e) && !e.closest("[data-row]"));
    if (!button) return;
    event.preventDefault();
    if (inRow) focusAfterReplace(list, rowsOf(list).indexOf(row));
    button.click();
  });
})();
