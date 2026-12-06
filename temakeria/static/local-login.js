const form = document.getElementById("local-access");
const ticket = window.location.hash.slice(1);
window.history.replaceState(null, "", window.location.pathname);
if (/^[A-Za-z0-9_-]{43}$/.test(ticket)) {
  form.elements.ticket.value = ticket;
  form.submit();
}
