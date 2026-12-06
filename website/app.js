"use strict";
const countryGrid = document.getElementById("country-grid");
const searchInput = document.getElementById("country-search");
const providerFilter = document.getElementById("operator-filter");
const countryCount = document.getElementById("country-count");
const emptyState = document.getElementById("empty-state");
let countries = [];

function validOfficialUrl(address) {
  try {
    const url = new URL(address);
    const host = url.hostname.toLowerCase();
    const approved = [
      "vfsglobal.com", "idata.com.tr", "kosmosvize.com.tr",
      "blsspainvisa.com", "blsslovakiavisa.com"
    ];
    return url.protocol === "https:" && approved.some(
      domain => host === domain || host.endsWith("." + domain)
    );
  } catch {
    return false;
  }
}

function cardFor(country) {
  const card = document.createElement("a");
  card.className = "country-card";
  card.href = country.url;
  card.target = "_blank";
  card.rel = "noopener noreferrer";
  card.setAttribute("aria-label", country.name + ": открыть портал " + country.provider + " (в новой вкладке)");

  const top = document.createElement("div");
  top.className = "country-top";
  const flag = document.createElement("span");
  flag.className = "flag";
  flag.textContent = country.flag;
  const arrow = document.createElement("span");
  arrow.setAttribute("aria-hidden", "true");
  arrow.style.color = "#89cfc3";
  arrow.textContent = "↗";
  top.append(flag, arrow);

  const title = document.createElement("strong");
  title.className = "country-name";
  title.textContent = country.name;
  const provider = document.createElement("span");
  provider.className = "provider-label";
  provider.textContent = country.provider;
  const action = document.createElement("div");
  action.className = "country-action";
  const actionLabel = document.createElement("span");
  actionLabel.textContent = "Официальный сайт";
  const actionArrow = document.createElement("span");
  actionArrow.setAttribute("aria-hidden", "true");
  actionArrow.textContent = "→";
  action.append(actionLabel, actionArrow);
  card.append(top, title, provider, action);
  return card;
}

function render() {
  const search = searchInput.value.trim().toLocaleLowerCase("ru-RU");
  const operator = providerFilter.value;
  const matched = countries.filter(country => {
    const matchesQuery = [country.name, country.english, country.provider]
      .some(value => value.toLocaleLowerCase("ru-RU").includes(search));
    return matchesQuery && (operator === "all" || country.provider === operator);
  });
  const fragment = document.createDocumentFragment();
  matched.forEach(country => fragment.append(cardFor(country)));
  countryGrid.replaceChildren(fragment);
  countryCount.textContent = matched.length + " из " + countries.length;
  emptyState.hidden = matched.length !== 0;
}

async function init() {
  if (!countryGrid) return;
  try {
    const response = await fetch("/countries.json", {cache: "no-store"});
    if (!response.ok) throw new Error("Country catalogue unavailable");
    const body = await response.json();
    if (!Array.isArray(body.countries)) throw new Error("Invalid catalogue");
    countries = body.countries.filter(country =>
      typeof country.name === "string" &&
      typeof country.english === "string" &&
      typeof country.provider === "string" &&
      typeof country.flag === "string" &&
      validOfficialUrl(country.url)
    );
    countries.sort((a,b) => a.name.localeCompare(b.name, "ru"));
    render();
  } catch {
    countryCount.textContent = "Недоступен";
    countryGrid.textContent = "Справочник временно недоступен. Откройте список стран через Telegram-команду /countries.";
  }
}

searchInput.addEventListener("input", render);
providerFilter.addEventListener("change", render);
init();
