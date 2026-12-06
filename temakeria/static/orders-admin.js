const autoUpdate = document.getElementById("auto-update-orders");
const orderList = document.getElementById("order-list");
window.setInterval(async () => {
  if (!autoUpdate.checked || orderList.contains(document.activeElement)) return;
  try {
    const response = await fetch(window.location.href);
    if (!response.ok) return;
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const newList = page.getElementById("order-list");
    if (newList && !orderList.contains(document.activeElement)) {
      orderList.replaceChildren(...newList.childNodes);
    }
  } catch {
    // Keep the current list while the network is unavailable.
  }
}, 10000);
