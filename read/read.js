(() => {
  "use strict";

  // ReadingLinks.kt accepts a query address or a path. Split before decoding once
  // so encoded separators, duplicate fields and empty parameters cannot change a link.
  const web = "https://skald.mannamila.com/read/";
  const keys = new Set(["work", "section", "translation", "view", "line"]);
  const views = new Map([["story", "Translation view"], ["greek", "Greek view"], ["parallel", "Parallel view"]]);
  const id = (value) => value?.length <= 128 && /^[a-z][a-z0-9]*(-[a-z0-9]+)*$/.test(value);
  const ordinal = (value) => /^[1-9][0-9]{0,9}$/.test(value) && Number(value) <= 2147483647;

  function field(raw) {
    const value = decodeURIComponent(raw);
    return value && !/[^a-z0-9-]/.test(value) ? value : null;
  }

  function parse(location) {
    let prefix = web;
    if (["localhost", "127.0.0.1", "[::1]"].includes(location.hostname)) {
      prefix = location.origin + (location.pathname.startsWith("/skald/") ? "/skald/read/" : "/read/");
    }
    if (!location.href.startsWith(prefix)) return null;
    const raw = location.href.slice(prefix.length);
    if (web.length + raw.length > 1024 || /[^!-~]/.test(raw)) return null;
    const [path, query, extra] = raw.split("?");
    if (extra !== undefined) return null;
    const values = Object.create(null);
    if (query !== undefined) {
      for (const pair of query.split("&")) {
        const split = pair.indexOf("=");
        if (split <= 0) return null;
        const key = field(pair.slice(0, split));
        const value = field(pair.slice(split + 1));
        if (!keys.has(key) || key in values || !value) return null;
        values[key] = value;
      }
    }
    if (path) {
      if (values.work || values.section) return null;
      const parts = path.split("/");
      if (parts.length > 2) return null;
      values.work = field(parts[0]);
      if (parts.length === 2) values.section = field(parts[1]);
    }
    const { work, section, translation, view, line } = values;
    if (!id(work) || (translation !== undefined && !id(translation))) return null;
    if (section !== undefined && !id(section) && !ordinal(section)) return null;
    if (view !== undefined && !views.has(view)) return null;
    if (line !== undefined && (!section || !ordinal(line))) return null;
    return values;
  }

  function appURL(values) {
    const { work, section } = values;
    const query = ["translation", "view", "line"]
      .filter((key) => values[key])
      .map((key) => key + "=" + values[key])
      .join("&");
    return "skald://read/" + work + (section ? "/" + section : "") + (query ? "?" + query : "");
  }

  // Labels come from the public library. Skald determines what is available on the device.
  const works = new Map([
    ["odyssey", ["Homer", "The Odyssey"]],
    ["iliad", ["Homer", "The Iliad"]],
    ["homeric-hymns", ["Homeric poetry", "Homeric Hymns"]],
    ["hesiod", ["Hesiod", "Poems"]],
    ["sappho", ["Sappho", "Poems"]],
    ["aeschylus", ["Aeschylus", "Tragedies"]],
    ["sophocles", ["Sophocles", "Tragedies"]],
    ["euripides", ["Euripides", "Plays"]],
    ["herodotus", ["Herodotus", "Histories"]],
    ["thucydides", ["Thucydides", "History of the Peloponnesian War"]],
    ["plato", ["Plato", "Dialogues, Laws and Letters"]],
    ["plato-republic", ["Plato", "Republic"]],
    ["aristotle-ethics", ["Aristotle", "Nicomachean Ethics"]],
    ["aristotle-politics", ["Aristotle", "Politics"]],
    ["aristotle-rhetoric", ["Aristotle", "Rhetoric"]],
    ["aristotle-poetics", ["Aristotle", "Poetics"]],
    ["epicurus", ["Epicurus", "Selected writings"]],
  ]);
  const editions = new Map([
    ["murray", "A. T. Murray"], ["butler", "Samuel Butler"], ["pope", "Alexander Pope"],
  ]);
  const books = "I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII XXIV".split(" ");

  function passage({ work, section, line }) {
    if (!section) return "";
    const epic = work === "odyssey" || work === "iliad";
    const family = /^(odyssey|iliad)-([0-9]{2})-[a-z0-9]/.exec(section);
    const number = family?.[1] === work ? family[2] : section;
    const book = epic && books[Number(number) - 1];
    const label = book ? "Book " + book : ordinal(section) ? "Section " + section : "Selected section";
    return line ? label + (epic ? " · Line " : " · Original unit ") + line : label;
  }

  const element = (name) => document.getElementById(name);
  function text(name, value) {
    element(name).textContent = value;
    element(name).hidden = !value;
  }

  let link;
  try {
    link = parse(window.location);
  } catch (error) {
    if (!(error instanceof URIError)) throw error;
  }
  if (!link) {
    text("title", "Check the link");
    element("problem").hidden = false;
    return;
  }

  const [author, title] = works.get(link.work) || ["Reading link", "Selected passage"];
  const edition = link.translation && (editions.get(link.translation) || "Selected translation");
  text("author", author);
  text("title", title);
  text("passage", passage(link));
  text("edition", [edition, views.get(link.view)].filter(Boolean).join(" · "));
  element("open").href = appURL(link);
  element("open").hidden = false;
  element("install").hidden = false;
})();
