/* RaterIQ client helpers: autosave with live recalculation, table filters/sorting, confirm and print. */
(() => {
  "use strict";

  // Replace every element marked data-live="…" with its freshly rendered counterpart. Input
  // fields are never live regions, so focus and typing position are preserved.
  const swapLiveRegions = (html) => {
    const fresh = new DOMParser().parseFromString(html, "text/html");
    document.querySelectorAll("[data-live]").forEach((current) => {
      const replacement = fresh.querySelector(`[data-live="${CSS.escape(current.dataset.live)}"]`);
      if (replacement) current.replaceWith(replacement);
    });
  };

  // Excel-like recalculation: every committed edit saves the sheet and refreshes calculated cells.
  const initAutosave = (form) => {
    const status = form.querySelector("[data-save-status]");
    let timer;
    let controller;
    let sequence = 0;

    const setStatus = (text, state) => {
      if (!status) return;
      status.textContent = text;
      status.dataset.state = state;
    };

    const save = async () => {
      const current = ++sequence;
      controller?.abort();
      controller = new AbortController();
      setStatus("Recalculating…", "busy");
      try {
        const response = await fetch(form.action, {
          method: "POST",
          body: new URLSearchParams(new FormData(form)),
          headers: { "X-Requested-With": "fetch" },
          credentials: "same-origin",
          signal: controller.signal,
        });
        const html = await response.text();
        if (current !== sequence) return;
        if (response.status >= 500) {
          setStatus(`The server could not recalculate (error ${response.status}) - changes may not be saved.`, "error");
          return;
        }
        swapLiveRegions(html);
        if (response.ok) {
          setStatus(`Saved and recalculated at ${new Date().toLocaleTimeString("en-GB")}`, "ok");
        } else {
          setStatus("Some entries could not be read - see the message above.", "error");
        }
      } catch (error) {
        if (error.name !== "AbortError") setStatus("Could not reach the server - changes were not saved.", "error");
      }
    };

    form.addEventListener("change", () => {
      clearTimeout(timer);
      timer = setTimeout(save, 120);
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      clearTimeout(timer);
      save();
    });
  };

  const sortKey = (cell) => {
    const raw = (cell?.dataset.sort ?? cell?.textContent ?? "").trim();
    const numeric = Number(raw.replace(/[£,%+\s]/g, ""));
    return raw !== "" && Number.isFinite(numeric) ? numeric : raw.toLowerCase();
  };

  const initSortable = (table) => {
    const headerRow = table.tHead?.rows[table.tHead.rows.length - 1];
    const body = table.tBodies[0];
    if (!headerRow || !body) return;
    Array.from(headerRow.cells).forEach((header, index) => {
      if (header.classList.contains("rownum")) return;
      header.classList.add("sortable");
      header.tabIndex = 0;
      header.setAttribute("aria-sort", "none");
      const sort = () => {
        const ascending = header.getAttribute("aria-sort") !== "ascending";
        Array.from(headerRow.cells).forEach((cell) => cell.classList.contains("sortable") && cell.setAttribute("aria-sort", "none"));
        header.setAttribute("aria-sort", ascending ? "ascending" : "descending");
        const rows = Array.from(body.rows);
        rows.sort((a, b) => {
          const x = sortKey(a.cells[index]);
          const y = sortKey(b.cells[index]);
          return (x > y ? 1 : x < y ? -1 : 0) * (ascending ? 1 : -1);
        });
        body.append(...rows);
      };
      header.addEventListener("click", sort);
      header.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          sort();
        }
      });
    });
  };

  const initFilter = (table) => {
    const input = Object.assign(document.createElement("input"), {
      type: "search",
      placeholder: "Filter rows…",
      className: "table-filter",
    });
    input.setAttribute("aria-label", "Filter table rows");
    (table.closest(".table-wrap") || table).before(input);
    input.addEventListener("input", () => {
      const query = input.value.trim().toLowerCase();
      Array.from(table.tBodies[0]?.rows ?? []).forEach((row) => {
        row.hidden = query !== "" && !row.textContent.toLowerCase().includes(query);
      });
    });
  };

  document.querySelectorAll("form[data-autosave]").forEach(initAutosave);
  document.querySelectorAll("table[data-sortable]").forEach(initSortable);
  document.querySelectorAll("table[data-filter]").forEach(initFilter);
  document.querySelectorAll("form[data-confirm]").forEach((form) =>
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    }),
  );
  document.querySelectorAll("[data-print]").forEach((button) => button.addEventListener("click", () => window.print()));
})();
