const chat = document.getElementById("chat");
const messageList = document.getElementById("message-list");
const historyBanner = document.getElementById("history-banner");
const form = document.getElementById("chat-form");
const input = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const attachBtn = document.getElementById("attach-btn");
const imageInput = document.getElementById("image-input");
const imagePreview = document.getElementById("image-preview");
const previewImg = document.getElementById("preview-img");
const previewRemove = document.getElementById("preview-remove");

let isLoading = false;
let pendingImage = null;
let lastRenderedDay = null;

function formatTime(date = new Date()) {
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function dayKey(ts) {
  const d = new Date(ts * 1000);
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

function formatDateLabel(ts) {
  const d = new Date(ts * 1000);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);

  if (dayKey(ts) === dayKey(today.getTime() / 1000)) return "Today";
  if (dayKey(ts) === dayKey(yesterday.getTime() / 1000)) return "Yesterday";
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function typingDelay(text) {
  const len = text ? text.length : 40;
  const base = 2000;
  const perChar = 55;
  return Math.min(Math.max(base + len * perChar, 2200), 5500);
}

function compressForStorage(dataUrl, maxSize = 280) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      let { width, height } = img;
      const ratio = Math.min(maxSize / width, maxSize / height, 1);
      width = Math.round(width * ratio);
      height = Math.round(height * ratio);
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      canvas.getContext("2d").drawImage(img, 0, 0, width, height);
      resolve(canvas.toDataURL("image/jpeg", 0.6));
    };
    img.onerror = () => resolve(null);
    img.src = dataUrl;
  });
}

function scrollToBottom() {
  requestAnimationFrame(() => {
    chat.scrollTop = chat.scrollHeight;
  });
}

function maybeAddDateDivider(ts) {
  const key = dayKey(ts);
  if (key === lastRenderedDay) return;
  lastRenderedDay = key;

  const divider = document.createElement("div");
  divider.className = "date-divider";
  divider.innerHTML = `<span>${formatDateLabel(ts)}</span>`;
  messageList.appendChild(divider);
}

function renderMessage(text, role, imageUrl = null, timeStr = null, ts = Date.now() / 1000, autoScroll = true) {
  chat.classList.add("has-messages");
  maybeAddDateDivider(ts);

  const msg = document.createElement("div");
  msg.className = `message ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "msg-avatar";
  avatar.textContent = role === "bot" ? "💗" : "R";

  const body = document.createElement("div");
  body.className = "msg-body";

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  if (imageUrl) {
    const img = document.createElement("img");
    img.src = imageUrl;
    img.alt = "Photo";
    img.className = "bubble-image";
    bubble.appendChild(img);
  }

  if (text) {
    const span = document.createElement("span");
    span.className = "bubble-text";
    span.textContent = text;
    bubble.appendChild(span);
  }

  const time = document.createElement("span");
  time.className = "message-time";
  time.textContent = timeStr || formatTime(new Date(ts * 1000));

  body.appendChild(bubble);
  body.appendChild(time);
  msg.appendChild(avatar);
  msg.appendChild(body);
  messageList.appendChild(msg);

  if (autoScroll) scrollToBottom();
}

async function addMessage(text, role, imageUrl = null) {
  const time = formatTime();
  renderMessage(text, role, imageUrl, time, Date.now() / 1000, true);
}

function showTyping() {
  const msg = document.createElement("div");
  msg.className = "message bot typing";
  msg.id = "typing-indicator";

  const avatar = document.createElement("div");
  avatar.className = "msg-avatar";
  avatar.textContent = "💗";

  const body = document.createElement("div");
  body.className = "msg-body";

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = "<span></span><span></span><span></span>";

  body.appendChild(bubble);
  msg.appendChild(avatar);
  msg.appendChild(body);
  messageList.appendChild(msg);
  scrollToBottom();
}

function hideTyping() {
  document.getElementById("typing-indicator")?.remove();
}

function clearPendingImage() {
  pendingImage = null;
  imagePreview.classList.add("hidden");
  previewImg.src = "";
  imageInput.value = "";
}

function resizeImage(file, maxSize = 1024) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      const img = new Image();
      img.onload = () => {
        let { width, height } = img;
        if (width > maxSize || height > maxSize) {
          const ratio = Math.min(maxSize / width, maxSize / height);
          width = Math.round(width * ratio);
          height = Math.round(height * ratio);
        }
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        canvas.getContext("2d").drawImage(img, 0, 0, width, height);
        const dataUrl = canvas.toDataURL("image/jpeg", 0.85);
        resolve({
          base64: dataUrl.split(",")[1],
          preview: dataUrl,
          type: "image/jpeg",
        });
      };
      img.onerror = reject;
      img.src = e.target.result;
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

async function loadChat() {
  try {
    const res = await fetch("/history");
    const data = await res.json();
    const messages = data.messages || [];

    if (!messages.length) return;

    messageList.innerHTML = "";
    lastRenderedDay = null;
    historyBanner.classList.remove("hidden");

    for (const m of messages) {
      const role = m.role === "user" ? "user" : "bot";
      renderMessage(m.text, role, m.image, m.time, m.ts, false);
    }

    scrollToBottom();
  } catch (e) {
    console.warn("Could not load chat history", e);
  }
}

attachBtn.addEventListener("click", () => imageInput.click());

imageInput.addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  if (!file.type.startsWith("image/")) return;

  try {
    pendingImage = await resizeImage(file);
    previewImg.src = pendingImage.preview;
    imagePreview.classList.remove("hidden");
  } catch {
    clearPendingImage();
  }
});

previewRemove.addEventListener("click", clearPendingImage);

async function sendMessage(text) {
  const message = text.trim();
  const image = pendingImage;
  if ((!message && !image) || isLoading) return;

  isLoading = true;
  sendBtn.disabled = true;
  attachBtn.disabled = true;
  input.value = "";

  const displayText = message || "📷 Photo bheji";
  const previewUrl = image?.preview || null;
  await addMessage(displayText, "user", previewUrl);

  let imageThumb = null;
  if (previewUrl) {
    imageThumb = await compressForStorage(previewUrl);
  }

  clearPendingImage();
  showTyping();
  const typingStart = Date.now();

  const payload = { message };
  if (image) {
    payload.image = image.base64;
    payload.image_type = image.type;
    payload.image_thumb = imageThumb;
  }

  try {
    const res = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const data = await res.json();

    if (data.error) {
      const wait = Math.max(typingDelay("thoda issue aa gaya") - (Date.now() - typingStart), 0);
      await sleep(wait);
      hideTyping();
      await addMessage(data.error, "bot");
      console.error(data.error);
    } else {
      const extra = image ? 1800 : 0;
      const wait = Math.max(typingDelay(data.reply) + extra - (Date.now() - typingStart), 0);
      await sleep(wait);
      hideTyping();
      await addMessage(data.reply, "bot");
    }
  } catch {
    const wait = Math.max(2200 - (Date.now() - typingStart), 0);
    await sleep(wait);
    hideTyping();
    await addMessage("Abhi connect nahi ho pa raha… thodi der baad try karo? 💕", "bot");
  } finally {
    isLoading = false;
    sendBtn.disabled = false;
    attachBtn.disabled = false;
    input.focus();
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(input.value);
});

document.querySelectorAll(".chip").forEach((btn) => {
  btn.addEventListener("click", () => sendMessage(btn.dataset.msg));
});

loadChat();
input.focus();
