const stage = document.querySelector("#stage");
const cropEl = document.querySelector("#crop");
const drawButton = document.querySelector("#draw");
const readout = document.querySelector("#crop-readout");
const notice = document.querySelector("#notice");
const cameraSelect = document.querySelector("#camera");
const detectorSelect = document.querySelector("#detector");
const statusEl = document.querySelector("#status");
const statusText = document.querySelector("#status-text");
const query = document.querySelector("#query");
const passList = document.querySelector("#passes");
const empty = document.querySelector("#empty");
const shotList = document.querySelector("#shots");
const shotsEmpty = document.querySelector("#shots-empty");
const shotView = document.querySelector("#shot-view");
const player = document.querySelector("#player");
const playerCaption = document.querySelector("#player-caption");

let crop = [0.3, 0.4, 0.63, 0.7];
let drag = null;
let drawing = false;
let cameraNames = "";
let activeName = "";
let shownCamera = "";
let suppressCamera = false;
let detectorNames = "";
let activeDetector = "";
let suppressDetector = false;
let selectedId = "";
let passKey = "";
let shotKey = "";
let selectedShot = "";

function formatSeen(value) {
  const match = /^(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})/.exec(value || "");
  if (!match) return value || "";
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const hour = Number(match[4]);
  const minute = match[5];
  const suffix = hour >= 12 ? "PM" : "AM";
  const hour12 = hour % 12 || 12;
  return `${months[Number(match[2]) - 1]} ${Number(match[3])}, ${hour12}:${minute} ${suffix}`;
}

function showCrop() {
  cropEl.style.left = `${crop[0] * 100}%`;
  cropEl.style.top = `${crop[1] * 100}%`;
  cropEl.style.width = `${(crop[2] - crop[0]) * 100}%`;
  cropEl.style.height = `${(crop[3] - crop[1]) * 100}%`;
  readout.textContent = crop.map((value) => value.toFixed(2)).join(", ");
}

function point(event) {
  const rect = stage.getBoundingClientRect();
  const x = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
  const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
  return [x, y];
}

function clampBox(box) {
  let [left, top, right, bottom] = box;
  left = Math.min(1, Math.max(0, left));
  right = Math.min(1, Math.max(0, right));
  top = Math.min(1, Math.max(0, top));
  bottom = Math.min(1, Math.max(0, bottom));
  if (right < left) [left, right] = [right, left];
  if (bottom < top) [top, bottom] = [bottom, top];
  if (right - left < 0.02) right = Math.min(1, left + 0.02);
  if (bottom - top < 0.02) bottom = Math.min(1, top + 0.02);
  return [left, top, right, bottom];
}

async function saveCrop() {
  notice.textContent = "";
  const response = await fetch("/api/crop", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ crop }),
  });
  if (!response.ok) {
    notice.textContent = "The crop could not be saved. Draw it again.";
    return;
  }
  const payload = await response.json();
  crop = payload.crop;
  showCrop();
}

drawButton.addEventListener("click", () => {
  drawing = !drawing;
  drawButton.setAttribute("aria-pressed", drawing ? "true" : "false");
  drawButton.textContent = drawing ? "Drawing" : "Draw crop";
  stage.classList.toggle("is-drawing", drawing);
});

stage.addEventListener("pointerdown", (event) => {
  if (!drawing || stage.dataset.ready !== "1") return;
  const anchor = point(event);
  drag = { kind: "draw", anchor };
  crop = [anchor[0], anchor[1], anchor[0], anchor[1]];
  showCrop();
  stage.setPointerCapture(event.pointerId);
});

cropEl.addEventListener("pointerdown", (event) => {
  if (drawing) return;
  const handle = event.target.closest(".handle");
  drag = handle
    ? { kind: "resize", edges: handle.dataset.edge.split(" "), box: crop.slice() }
    : { kind: "move", pointer: point(event), box: crop.slice() };
  cropEl.setPointerCapture(event.pointerId);
  event.stopPropagation();
});

function onPointerMove(event) {
  if (!drag) return;
  const [x, y] = point(event);
  if (drag.kind === "draw") {
    crop = clampBox([drag.anchor[0], drag.anchor[1], x, y]);
  } else if (drag.kind === "move") {
    const width = drag.box[2] - drag.box[0];
    const height = drag.box[3] - drag.box[1];
    let left = drag.box[0] + (x - drag.pointer[0]);
    let top = drag.box[1] + (y - drag.pointer[1]);
    left = Math.min(1 - width, Math.max(0, left));
    top = Math.min(1 - height, Math.max(0, top));
    crop = [left, top, left + width, top + height];
  } else {
    const next = drag.box.slice();
    if (drag.edges.includes("left")) next[0] = x;
    if (drag.edges.includes("right")) next[2] = x;
    if (drag.edges.includes("top")) next[1] = y;
    if (drag.edges.includes("bottom")) next[3] = y;
    crop = clampBox(next);
  }
  showCrop();
}

async function onPointerUp(event) {
  if (!drag) return;
  event.stopPropagation();
  const changed = drag.kind !== "move" || drag.box.some((value, index) => Math.abs(value - crop[index]) > 0.001);
  drag = null;
  if (drawing) {
    drawing = false;
    drawButton.setAttribute("aria-pressed", "false");
    drawButton.textContent = "Draw crop";
    stage.classList.remove("is-drawing");
  }
  if (changed) await saveCrop();
}

stage.addEventListener("pointermove", onPointerMove);
cropEl.addEventListener("pointermove", onPointerMove);
stage.addEventListener("pointerup", onPointerUp);
cropEl.addEventListener("pointerup", onPointerUp);

detectorSelect.addEventListener("change", async () => {
  if (suppressDetector || detectorSelect.value === activeDetector) return;
  notice.textContent = "";
  const response = await fetch("/api/detector", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: detectorSelect.value }),
  });
  if (!response.ok) notice.textContent = "That detector could not be loaded.";
});

cameraSelect.addEventListener("change", async () => {
  if (suppressCamera || cameraSelect.value === activeName) return;
  notice.textContent = "";
  const response = await fetch("/api/cameras/active", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: cameraSelect.value }),
  });
  if (!response.ok) notice.textContent = "That camera could not be opened.";
});

function applyStatus(payload) {
  statusEl.dataset.state = payload.status || "starting";
  statusText.textContent = payload.detail || "Starting";
  if (payload.camera && payload.camera !== shownCamera) {
    shownCamera = payload.camera;
    delete stage.dataset.ready;
  }
  if (payload.status === "live") stage.dataset.ready = "1";
  const names = (payload.cameras || []).map((camera) => camera.name).join("|");
  if (names !== cameraNames) {
    cameraNames = names;
    suppressCamera = true;
    cameraSelect.replaceChildren();
    for (const camera of payload.cameras || []) {
      const option = document.createElement("option");
      option.value = camera.name;
      option.textContent = camera.host ? `${camera.name} · ${camera.host}` : camera.name;
      cameraSelect.append(option);
    }
    suppressCamera = false;
  }
  activeName = payload.camera || "";
  if (payload.camera && document.activeElement !== cameraSelect) {
    suppressCamera = true;
    cameraSelect.value = payload.camera;
    suppressCamera = false;
  }
  const detectorKey = (payload.detectors || []).map((detector) => detector.name).join("|");
  if (detectorKey !== detectorNames) {
    detectorNames = detectorKey;
    suppressDetector = true;
    detectorSelect.replaceChildren();
    for (const detector of payload.detectors || []) {
      const option = document.createElement("option");
      option.value = detector.name;
      option.textContent = detector.label;
      detectorSelect.append(option);
    }
    suppressDetector = false;
  }
  activeDetector = payload.detector || "";
  if (payload.detector && document.activeElement !== detectorSelect) {
    suppressDetector = true;
    detectorSelect.value = payload.detector;
    suppressDetector = false;
  }
  const active = (payload.cameras || []).find((camera) => camera.active);
  if (active && !drag && !drawing) {
    crop = active.crop;
    showCrop();
  }
}

function renderShots(rows) {
  const key = JSON.stringify(rows);
  if (key === shotKey) return;
  shotKey = key;
  shotsEmpty.hidden = rows.length > 0;
  shotList.hidden = rows.length === 0;
  shotList.replaceChildren();
  for (const row of rows) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pass";
    button.dataset.name = row.name;
    if (row.name === selectedShot) button.setAttribute("aria-current", "true");
    const image = document.createElement("img");
    image.alt = "";
    image.src = `/api/shots/${encodeURIComponent(row.name)}`;
    const text = document.createElement("span");
    const plate = document.createElement("span");
    plate.className = "plate";
    plate.textContent = row.plate || "unread";
    const when = document.createElement("span");
    when.className = "when";
    when.textContent = [formatSeen(row.seen_at), row.camera].filter(Boolean).join(" · ");
    text.append(plate, when);
    button.append(image, text);
    item.append(button);
    shotList.append(item);
  }
}

function renderPasses(rows) {
  const key = JSON.stringify(rows);
  if (key === passKey) return;
  passKey = key;
  empty.hidden = rows.length > 0;
  passList.hidden = rows.length === 0;
  passList.replaceChildren();
  for (const row of rows) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pass";
    button.dataset.id = String(row.id);
    if (String(row.id) === selectedId) button.setAttribute("aria-current", "true");
    const image = document.createElement("img");
    image.alt = "";
    image.src = `/api/passes/${row.id}/snapshot`;
    image.addEventListener("error", () => {
      image.removeAttribute("src");
    });
    const text = document.createElement("span");
    const plate = document.createElement("span");
    plate.className = "plate";
    plate.textContent = row.plate;
    const when = document.createElement("span");
    when.className = "when";
    when.textContent = [formatSeen(row.seen_at), row.camera].filter(Boolean).join(" · ");
    text.append(plate, when);
    button.append(image, text);
    item.append(button);
    passList.append(item);
  }
}

shotList.addEventListener("click", (event) => {
  const button = event.target.closest(".pass");
  if (!button) return;
  selectedShot = button.dataset.name;
  selectedId = "";
  for (const other of shotList.querySelectorAll(".pass")) {
    other.toggleAttribute("aria-current", other === button);
  }
  for (const other of passList.querySelectorAll(".pass")) other.removeAttribute("aria-current");
  player.classList.remove("is-open");
  player.removeAttribute("src");
  playerCaption.textContent = "Choose a pass to play its clip.";
  shotView.classList.add("is-open");
  shotView.src = `/api/shots/${encodeURIComponent(selectedShot)}`;
});

passList.addEventListener("click", (event) => {
  const button = event.target.closest(".pass");
  if (!button) return;
  selectedId = button.dataset.id;
  selectedShot = "";
  shotView.classList.remove("is-open");
  shotView.removeAttribute("src");
  for (const other of shotList.querySelectorAll(".pass")) other.removeAttribute("aria-current");
  for (const other of passList.querySelectorAll(".pass")) {
    other.toggleAttribute("aria-current", other === button);
  }
  playerCaption.textContent = button.querySelector(".plate").textContent;
  player.classList.add("is-open");
  player.src = `/api/passes/${selectedId}/clip`;
  player.play().catch(() => {});
});

async function refresh() {
  try {
    const statusResponse = await fetch("/api/status");
    if (statusResponse.ok) applyStatus(await statusResponse.json());
    const plate = query.value.trim();
    const shotResponse = await fetch("/api/shots");
    if (shotResponse.ok) renderShots(await shotResponse.json());
    const passResponse = await fetch(`/api/passes?plate=${encodeURIComponent(plate)}`);
    if (passResponse.ok) renderPasses(await passResponse.json());
  } catch {
    statusEl.dataset.state = "offline";
    statusText.textContent = "The page lost the server.";
  }
}

query.addEventListener("input", () => {
  refresh();
});

showCrop();
refresh();
setInterval(refresh, 1500);
