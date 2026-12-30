function enhanceItinerary(root) {
  const picker = root.querySelector("[data-zone-for]");
  if (picker) {
    const field = picker.querySelector("input");
    const summary = picker.querySelector("summary span");
    const trigger = field.form.elements[picker.dataset.zoneFor];
    const saved = field.value;
    const refreshZone = () => {
      picker.hidden = !trigger.value && !saved && !field.hasAttribute("aria-invalid");
      field.disabled = picker.hidden;
      if (!picker.hidden && !field.value && !field.hasAttribute("aria-invalid")) {
        const zone = globalThis.Intl?.DateTimeFormat?.().resolvedOptions().timeZone;
        if (zone && (!field.list.options.length || [...field.list.options].some(o => o.value === zone))) {
          field.value = zone;
        }
      }
      summary.textContent = field.value.split("/").pop().replaceAll("_", " ") || "Choose a time zone";
    };
    trigger.addEventListener("input", refreshZone);
    field.addEventListener("change", refreshZone);
    refreshZone();
  }

  // The server omits datetime for repeated hours. Never infer a missing UTC offset.
  for (const time of root.querySelectorAll(".time-group time[datetime]")) {
    const local = new Date(time.dateTime);
    if (Number.isNaN(local.getTime())) continue;
    const clock = local.toTimeString().slice(0, 5);
    const sameDay = local.getFullYear() === Number(time.dateTime.slice(0, 4)) &&
      local.getMonth() + 1 === Number(time.dateTime.slice(5, 7)) &&
      local.getDate() === Number(time.dateTime.slice(8, 10));
    if (sameDay && clock === time.textContent) continue;
    const day = sameDay ? "" : local.toLocaleDateString("en-US", {month: "short", day: "numeric"}) + ", ";
    const label = document.createElement("span");
    label.className = "viewer-time muted";
    label.textContent = day + clock + " your time";
    time.after(label);
  }
}
