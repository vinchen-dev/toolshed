/** A pop-up open anywhere, or a field that takes typing with the cursor (inside `within` when given): a refresh or reload would wipe what the owner is doing. */
export function busy(within: Node = document): boolean {
  // Radix puts its dialogs at the end of the page, outside any page's own root.
  if (document.querySelector('dialog[open], [role="dialog"], [role="alertdialog"]')) return true;
  const at = document.activeElement;
  return !!at && within.contains(at) && /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName);
}
