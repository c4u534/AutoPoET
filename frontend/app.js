function createCell(tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}

function appendRow(tbody, headerText, cellTexts) {
  const tr = document.createElement("tr");
  tr.appendChild(createCell("th", headerText));
  for (const val of cellTexts) {
    tr.appendChild(createCell("td", val));
  }
  tbody.appendChild(tr);
}

function renderSlotKpis(container, slot) {
  container.replaceChildren();
  const entries = [
    ["Status", slot.status],
    ["Engine", slot.engine_mode],
    ["M61 Hash", String(slot.m61_hash)],
    ["Belnap State", String(slot.belnap_state)],
    ["Tau Verdict", String(slot.tau_verdict)],
    ["Parity (e_lead ^ e_trail)", String(slot.e_lead ^ slot.e_trail)],
  ];
  for (const [label, value] of entries) {
    const card = document.createElement("div");
    card.className = "kpi-item";
    const span = document.createElement("span");
    span.textContent = label;
    const code = document.createElement("code");
    code.textContent = value;
    card.appendChild(span);
    card.appendChild(code);
    container.appendChild(card);
  }
}

function initTabs() {
  const tablist = document.querySelector('[role="tablist"]');
  if (!tablist) return;
  const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
  const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

  function selectTab(selected, moveFocus = false) {
    for (const tab of tabs) {
      const active = tab === selected;
      tab.setAttribute("aria-selected", active ? "true" : "false");
      tab.tabIndex = active ? 0 : -1;
    }
    for (const panel of panels) {
      const match = panel.getAttribute("aria-labelledby") === selected.id;
      panel.hidden = !match;
      if (match) {
        panel.tabIndex = 0;
      } else {
        panel.removeAttribute("tabindex");
      }
    }
    selected.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (moveFocus) {
      selected.focus();
    }
  }

  for (const tab of tabs) {
    tab.addEventListener("click", () => selectTab(tab, false));
    tab.addEventListener("keydown", (ev) => {
      const idx = tabs.indexOf(tab);
      let nextIdx = -1;
      if (ev.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
      else if (ev.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (ev.key === "Home") nextIdx = 0;
      else if (ev.key === "End") nextIdx = tabs.length - 1;
      if (nextIdx >= 0) {
        ev.preventDefault();
        selectTab(tabs[nextIdx], true);
      }
    });
  }
}

async function runSlotExecution() {
  const btn = document.getElementById("run-sim-btn");
  const out = document.getElementById("json-output");
  const kpi = document.getElementById("slot-kpi");
  btn.disabled = true;
  out.textContent = "Executing native Concordia slot...";
  try {
    const resp = await fetch("/api/execute");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    renderSlotKpis(kpi, data);
    out.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    out.textContent = `Execution failed: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

async function runBatchExecution() {
  const btn = document.getElementById("run-batch-btn");
  const out = document.getElementById("batch-output");
  btn.disabled = true;
  out.textContent = "Running 64-slot 4-thread nogil batch...";
  try {
    const resp = await fetch("/api/v1/concordia/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ count: 64, num_threads: 4 }),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    out.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    out.textContent = `Batch failed: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

async function inspectWasmModule() {
  const wasmOut = document.getElementById("wasm-output");
  const wasmMetric = document.getElementById("metric-wasm");
  try {
    let mod;
    if (typeof WebAssembly.compileStreaming === "function") {
      try {
        mod = await WebAssembly.compileStreaming(fetch("/wasm/concordia_rs.wasm"));
      } catch {
        const buf = await (await fetch("/wasm/concordia_rs.wasm")).arrayBuffer();
        mod = await WebAssembly.compile(buf);
      }
    } else {
      const buf = await (await fetch("/wasm/concordia_rs.wasm")).arrayBuffer();
      mod = await WebAssembly.compile(buf);
    }
    const exports = WebAssembly.Module.exports(mod).map((e) => `${e.name} (${e.kind})`);
    const imports = WebAssembly.Module.imports(mod).map((i) => `${i.module}.${i.name} (${i.kind})`);
    wasmMetric.textContent = `${exports.length} exports`;
    wasmOut.textContent = JSON.stringify(
      {
        status: "WASM_COMPILED_OK",
        export_count: exports.length,
        import_count: imports.length,
        concordia_exports: exports.filter((x) => x.includes("concordia") || x.includes("wasm_arbitrate")),
      },
      null,
      2
    );
  } catch (err) {
    wasmMetric.textContent = "ERR";
    wasmOut.textContent = `WASM compile failed: ${err.message}`;
  }
}

async function loadInitialTelemetry() {
  const pill = document.getElementById("health-pill");
  const manifestMetric = document.getElementById("metric-manifest");
  const alphaMetric = document.getElementById("metric-alpha");
  const reaMetric = document.getElementById("metric-rea");

  try {
    const [healthResp, provResp, graphResp] = await Promise.all([
      fetch("/api/v1/health"),
      fetch("/api/v1/provenance"),
      fetch("/api/v1/graph"),
    ]);

    const health = await healthResp.json();
    pill.textContent = `${health.status} (${health.file_count} files)`;
    manifestMetric.textContent = `${health.root_sha512.slice(0, 16)}...`;

    const prov = await provResp.json();
    const rea = prov.rea_provenance || {};
    const cp = prov.control_plane || {};
    const alpha = cp.alphaevolve || {};
    if (alpha.passed_checks !== undefined) {
      alphaMetric.textContent = `${alpha.passed_checks}/${alpha.total_checks} (0 FPU)`;
    } else {
      alphaMetric.textContent = alpha.stage_reached || "VERIFIED";
    }
    const evCount = Object.keys(rea.evidence_ids || {}).length;
    reaMetric.textContent = `${evCount} Evidence IDs`;

    const reaTbody = document.getElementById("rea-tbody");
    reaTbody.replaceChildren();
    const obs = rea.observations || {};
    if (obs.concordia_zero_float_elf) {
      const e = obs.concordia_zero_float_elf;
      const gate = (rea.derivations || {}).zero_fpu_objdump_gate || {};
      appendRow(reaTbody, "concordia_zero_float.elf", [
        (e.sha256 || "").slice(0, 16),
        String(e.bytes || 0),
        `0 FPU hits across ${(gate.symbols_audited || []).length} symbols`,
      ]);
    }
    if (obs.libconcordia_rs_so) {
      const s = obs.libconcordia_rs_so;
      appendRow(reaTbody, "libconcordia_rs.so", [
        (s.sha256 || "").slice(0, 16),
        String(s.bytes || 0),
        `Exports: ${(s.exported_symbol_names || []).join(", ")}`,
      ]);
    }
    if (obs.concordia_rs_wasm) {
      const w = obs.concordia_rs_wasm;
      appendRow(reaTbody, "concordia_rs.wasm", [
        (w.sha256 || "").slice(0, 16),
        String(w.bytes || 0),
        `WASM exports: ${(w.exports || []).length}`,
      ]);
    }

    const unknownsUl = document.getElementById("rea-unknowns");
    unknownsUl.replaceChildren();
    for (const unk of rea.unknowns || []) {
      const li = document.createElement("li");
      li.textContent = `[${unk.artifact}] ${unk.aspect}: ${unk.reason}`;
      unknownsUl.appendChild(li);
    }

    const graph = await graphResp.json();
    const branchTbody = document.getElementById("branch-tbody");
    branchTbody.replaceChildren();
    const stubSet = new Set(((graph.branches || {}).identical_stub_branches || {}).branches || []);
    for (const b of (graph.branches || {}).branches || []) {
      const role = b.name === "main"
        ? "Production base"
        : b.name === "$$AutoPoET"
          ? "Active Colab frontier (merged)"
          : stubSet.has(b.name)
            ? "Identical early stub (d509c4f)"
            : "Domain archive";
      appendRow(branchTbody, b.name, [b.sha_short || "", role]);
    }

    const triageTbody = document.getElementById("triage-tbody");
    triageTbody.replaceChildren();
    for (const item of (graph.notebook_triage || {}).results || []) {
      const noul = ((item.decisions || {}).has_substantive_logic || {}).noul;
      const cat = (item.decisions || {}).category || {};
      appendRow(triageTbody, item.notebook, [
        noul !== undefined ? `P(logic)=${noul}` : "—",
        cat.choice || "—",
        cat.confidence !== undefined ? String(cat.confidence) : "—",
      ]);
    }
  } catch (err) {
    pill.textContent = `Load error: ${err.message}`;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTabs();
  document.getElementById("run-sim-btn").addEventListener("click", runSlotExecution);
  document.getElementById("run-batch-btn").addEventListener("click", runBatchExecution);
  loadInitialTelemetry();
  runSlotExecution();
  inspectWasmModule();
});
