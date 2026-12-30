const main = document.querySelector("main");
function installSharing() {
  const shareURL = main.querySelector("#share-url");
  if (!shareURL) return;
  const feedback = document.querySelector("#share-status");
  document.querySelector("[data-copy]").onclick = async () => {
    try {
      await navigator.clipboard.writeText(shareURL.value);
      feedback.textContent = "Link copied.";
    } catch {
      shareURL.focus();
      shareURL.select();
      feedback.textContent = "Copy the selected link.";
    }
  };
  const share = document.querySelector("[data-share]");
  if (navigator.share) {
    share.hidden = false;
    share.onclick = async () => {
      try {
        await navigator.share({url: shareURL.value});
      } catch (error) {
        if (error.name !== "AbortError") feedback.textContent = "Copy the link to share it.";
      }
    };
  }
}

installSharing();

const parse = async response => new DOMParser().parseFromString(await response.text(), "text/html");
let lastChecked = new Date();
let refreshing = false;
let saving = false;

function showResponse(doc) {
  document.title = doc.title;
  // Keep the surrounding page and its event listeners during form validation.
  main.replaceChildren(...doc.querySelector("main").childNodes);
  installRefresh();
  focusFeedback(true);
}

function focusFeedback(includeHeading = false) {
  const target = main.querySelector('[aria-invalid="true"]') ||
    main.querySelector("[role=alert]") ||
    (includeHeading && main.querySelector("h1"));
  if (!target) return;
  if (!target.matches("input, textarea")) target.tabIndex = -1;
  target.focus();
}

function clearPrivateView(response) {
  document.body.replaceChildren();
  document.title = "Roamigo";
  location.replace(response.redirected || response.status === 401 ? "/" : location.href);
}

async function refresh() {
  if (refreshing || saving) return;
  const editor = main.querySelector("[data-editor]");
  const view = main.querySelector("[data-refresh]");
  if (!editor && !view) return;
  refreshing = true;
  const status = main.querySelector("#status");
  try {
    const response = await fetch(editor?.dataset.source || location.href);
    if (saving || !status.isConnected) return;
    if ([401, 403, 404].includes(response.status) || response.redirected) {
      clearPrivateView(response);
      return;
    }
    if (!response.ok) throw Error();
    const doc = await parse(response);
    if (saving || !status.isConnected) return;
    const logoutToken = 'form[action="/logout"] input[name="csrf"]';
    const sessionChanged = doc.querySelector(logoutToken)?.value !==
      document.querySelector(logoutToken)?.value;
    if (sessionChanged) {
      location.reload();
      return;
    }
    if (editor) {
      const revision = doc.querySelector("[data-revision]")?.dataset.revision;
      status.textContent = revision && revision !== editor.elements.revision?.value
        ? "The plan changed. Save to compare with your draft before applying changes." : "";
    } else {
      const fresh = doc.querySelector("[data-refresh]");
      if (!fresh) throw Error();
      enhanceItinerary(fresh);
      const changed = view.hasAttribute("data-sharing")
        ? view.dataset.sharing !== fresh.dataset.sharing
        : !view.isEqualNode(fresh);
      document.title = doc.title;
      if (changed) {
        const scroll = view.querySelector(".day-nav")?.scrollLeft;
        view.replaceWith(fresh);
        installSharing();
        if (scroll) fresh.querySelector(".day-nav")?.scrollTo(scroll, 0);
        status.textContent = "Plan updated.";
      } else {
        status.textContent = "";
      }
    }
    lastChecked = new Date();
    if (view?.hasAttribute("data-auto-refresh")) main.querySelector(".freshness").hidden = true;
  } catch {
    if (!status.isConnected) return;
    main.querySelector(".freshness").hidden = false;
    const time = lastChecked.toLocaleTimeString([], {hour: "numeric", minute: "2-digit"});
    status.textContent = `Couldn’t refresh. This page may be out of date. Last checked at ${time}.`;
  } finally {
    refreshing = false;
  }
}

function installRefresh() {
  enhanceItinerary(main);
  if (!main.querySelector("[data-refresh], [data-editor]")) return;
  const footer = document.createElement("div");
  footer.className = "freshness";
  footer.hidden = Boolean(main.querySelector("[data-auto-refresh]"));
  const button = document.createElement("button");
  button.className = "text-button";
  button.textContent = "Refresh";
  button.onclick = refresh;
  footer.append(button);
  main.append(footer);
}
installRefresh();
focusFeedback();
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
window.addEventListener("pageshow", event => {
  if (event.persisted) {
    saving = false;
    refresh();
  }
});
window.addEventListener("online", refresh);

main.addEventListener("submit", async event => {
  const form = event.target;
  if (!form.matches("[data-save]")) return;
  event.preventDefault();
  if (saving) return;
  saving = true;
  const status = main.querySelector("#status");
  status.textContent = "Saving…";
  const body = new FormData(form, event.submitter);
  form.setAttribute("aria-busy", "true");
  try {
    const response = await fetch(form.getAttribute("action") || location.href, {method: "POST", body});
    if (response.status >= 500) throw Error();
    if (response.status === 429) {
      status.textContent = "Too many attempts. Wait a minute and try again.";
      status.scrollIntoView({block: "nearest"});
      return;
    }
    if (response.redirected) {
      location.assign(response.url);
      return;
    }
    if (response.status === 401) {
      clearPrivateView(response);
      return;
    }
    showResponse(await parse(response));
  } catch {
    status.textContent = "Save unconfirmed. Your draft is here. Try again when connected.";
    status.scrollIntoView({block: "nearest"});
  } finally {
    form.removeAttribute("aria-busy");
    saving = false;
  }
});
