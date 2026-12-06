"use strict";
(() => {
  const message = document.getElementById("message");
  const form = document.getElementById("uploadForm");
  const deleteButton = document.getElementById("deleteButton");
  const submit = document.getElementById("submit");
  const policy = document.getElementById("policy");
  const token = new URLSearchParams(location.hash.substring(1)).get("t");
  // Remove secret handoff token from address bar and browser history immediately.
  history.replaceState(null, "", location.pathname);
  if (!token || token.length > 4096) {
    message.textContent = "Открой эту страницу через личную команду /secureupload в Telegram.";
    return;
  }
  const headers = {Authorization: "Bearer " + token};
  async function call(path, options = {}) {
    const res = await fetch(path, {cache: "no-store", credentials: "omit", ...options, headers: {...headers, ...(options.headers || {})}});
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw Error(typeof data.detail === "string" ? data.detail : "Запрос не выполнен");
    return data;
  }
  async function refresh() {
    try {
      const data = await call("/api/state");
      if (!data.upload_enabled) {
        message.textContent = "Публичная загрузка паспортов ещё не разрешена. Документы не отправляй. Внутреннюю заявку можно создать через /register Италия.";
        form.hidden = true;
      } else {
        message.textContent = data.stored ? "Документ хранится зашифрованно до " + new Date(data.expires_at).toLocaleString("ru-RU") : "Доступ открыт для одного личного документа.";
        message.className = "ok";
        form.hidden = false;
        if (data.notice) { policy.href = data.notice; }
      }
      deleteButton.hidden = !data.stored;
    } catch (err) {
      message.textContent = "Недействительная или просроченная ссылка. Запроси новую через /secureupload.";
      form.hidden = true;
      deleteButton.hidden = true;
    }
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const file = document.getElementById("file").files?.[0];
    if (!file || !document.getElementById("consent").checked) return;
    if (file.size > 6 * 1024 * 1024) {
      message.textContent = "Документ не должен превышать 6 МБ.";
      return;
    }
    const body = new FormData();
    body.append("file", file, file.name);
    body.append("accepted", "my-own-passport-adult");
    submit.disabled = true;
    try {
      await call("/api/upload", {method: "POST", body});
      form.reset();
      message.textContent = "Документ получен и зашифрован на сервере. Он не отправлен в визовый центр и не является бронью.";
      await refresh();
    } catch (err) {
      message.textContent = "Загрузка не выполнена: " + err.message;
    } finally { submit.disabled = false; }
  });
  deleteButton.addEventListener("click", async () => {
    if (!confirm("Удалить сохранённый зашифрованный файл?")) return;
    deleteButton.disabled = true;
    try {
      await call("/api/delete", {method: "POST"});
      message.textContent = "Файл удалён из хранилища сервиса.";
      await refresh();
    } catch (err) {
      message.textContent = "Удаление не удалось: " + err.message;
    } finally { deleteButton.disabled = false; }
  });
  refresh();
})();