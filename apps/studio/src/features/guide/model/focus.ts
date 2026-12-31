/** A menu that closes takes the focus back to its button. It stays with the step that the menu has opened. */
export function focusStay(event: Event) {
  if (document.activeElement?.closest('[data-slot="guide-hint"]')) event.preventDefault();
}
