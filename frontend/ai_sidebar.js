(function () {
  const KEY_STORAGE = "snappdf_gemini_key_v1";
  let aiOpen = false;
  let aiTab = "rewrite";
  let hwUploadedFile = null;

  const style = document.createElement("style");
  style.textContent = `
    .btn-ai-top { background: linear-gradient(135deg, #2563eb, #7c3aed) !important; color: #fff !important; border-color: #4f46e5 !important; }
    .btn-ai-top:hover { filter: brightness(1.08); }
    .ai-drawer {
      position: fixed; top: 50px; right: 0; bottom: 30px; width: 370px; max-width: 96vw;
      background: #ffffff; border-left: 1px solid #cbd5e1; z-index: 240;
      box-shadow: -8px 0 28px rgba(15,23,42,0.14); display: flex; flex-direction: column;
      transform: translateX(105%); transition: transform 0.2s ease;
    }
    .ai-drawer.open { transform: translateX(0); }
    .ai-head {
      padding: 12px 14px; border-bottom: 1px solid #e2e8f0; background: linear-gradient(135deg, #eff6ff, #f5f3ff);
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
    }
    .ai-head h3 { font-size: 14.5px; font-weight: 800; color: #1e1b4b; display: flex; align-items: center; gap: 6px; }
    .ai-key-panel { padding: 10px 14px; background: #fefce8; border-bottom: 1px solid #fde047; display: none; font-size: 12px; }
    .ai-key-panel.open { display: block; }
    .ai-key-row { display: flex; gap: 6px; margin-top: 6px; }
    .ai-key-row input { flex: 1; padding: 6px 8px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12px; }
    .ai-tabs { display: flex; border-bottom: 1px solid #e2e8f0; background: #f8fafc; }
    .ai-tab {
      flex: 1; padding: 9px 6px; border: none; background: transparent; font-size: 12.5px;
      font-weight: 700; color: #64748b; cursor: pointer; border-bottom: 2px solid transparent;
    }
    .ai-tab.active { color: #2563eb; border-bottom-color: #2563eb; background: #fff; }
    .ai-body { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 11px; }
    .ai-label { font-size: 11.5px; font-weight: 700; color: #475569; text-transform: uppercase; letter-spacing: 0.4px; }
    .ai-ta {
      width: 100%; min-height: 82px; padding: 8px 10px; border: 1.5px solid #cbd5e1;
      border-radius: 8px; font-size: 12.5px; resize: vertical; line-height: 1.45;
    }
    .ai-ta:focus { outline: none; border-color: #2563eb; }
    .ai-chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .ai-chip {
      padding: 5px 9px; border: 1px solid #cbd5e1; border-radius: 7px; background: #f8fafc;
      font-size: 12px; font-weight: 600; color: #1e293b; cursor: pointer;
    }
    .ai-chip:hover { border-color: #2563eb; background: #eff6ff; color: #1d4ed8; }
    .ai-row { display: flex; gap: 7px; align-items: center; flex-wrap: wrap; }
    .ai-select, .ai-input {
      padding: 6px 8px; border: 1.5px solid #cbd5e1; border-radius: 7px; font-size: 12.5px; background: #fff;
    }
    .ai-primary {
      background: #2563eb; color: #fff; border: none; padding: 8px 12px; border-radius: 7px;
      font-size: 12.5px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    }
    .ai-primary:hover { background: #1d4ed8; }
    .ai-primary:disabled { opacity: 0.55; cursor: not-allowed; }
    .ai-green { background: #16a34a; color: #fff; border: none; padding: 8px 12px; border-radius: 7px; font-size: 12.5px; font-weight: 700; cursor: pointer; }
    .ai-green:hover { background: #15803d; }
    .ai-box {
      background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px;
      font-size: 12.5px; line-height: 1.5; white-space: pre-wrap; max-height: 260px; overflow-y: auto;
    }
    .ai-status { font-size: 11.5px; color: #64748b; min-height: 16px; }
    .ai-sel-pill {
      font-size: 11.5px; padding: 5px 9px; border-radius: 6px; background: #eff6ff;
      color: #1d4ed8; border: 1px solid #bfdbfe; font-weight: 600;
    }
    .hw-drop {
      border: 1.5px dashed #93c5fd; border-radius: 9px; padding: 14px; text-align: center;
      background: #f8fafc; cursor: pointer; font-size: 12.5px; color: #334155; font-weight: 600;
    }
    .hw-drop:hover { border-color: #2563eb; background: #eff6ff; }
  `;
  document.head.appendChild(style);

  // Build Drawer DOM
  const drawer = document.createElement("aside");
  drawer.className = "ai-drawer";
  drawer.id = "geminiAiDrawer";
  drawer.innerHTML = `
    <div class="ai-head">
      <h3>✨ Gemini AI Studio</h3>
      <div style="display:flex; gap:5px;">
        <button class="btn" id="aiKeyToggleBtn" style="padding:4px 8px; font-size:11.5px;">🔑 Key</button>
        <button class="btn" id="aiCloseBtn" style="padding:4px 8px;">✕</button>
      </div>
    </div>
    <div class="ai-key-panel" id="aiKeyPanel">
      <div style="font-weight:700; color:#854d0e;">Gemini API Key (saved only in your browser)</div>
      <div class="ai-key-row">
        <input type="password" id="aiKeyInput" placeholder="Paste AIza... key from Google AI Studio" />
        <button class="btn" id="aiSaveKeyBtn" style="padding:5px 10px;">Save</button>
      </div>
      <div id="aiKeyState" style="margin-top:5px; color:#64748b;"></div>
    </div>
    <div class="ai-tabs">
      <button class="ai-tab active" data-tab="rewrite">✏️ Rewrite</button>
      <button class="ai-tab" data-tab="handwriting">✍️ Handwriting</button>
      <button class="ai-tab" data-tab="ask">💬 Ask PDF</button>
    </div>

    <!-- TAB 1: REWRITE -->
    <div class="ai-body" id="aiPanel_rewrite">
      <div class="ai-sel-pill" id="aiSelBanner">Click any edited or added text box on the PDF to load it here.</div>
      <div class="ai-label">Text to Rewrite</div>
      <textarea class="ai-ta" id="aiRwInput" placeholder="Select a PDF text box or type/paste text here..."></textarea>
      <div class="ai-label">1-Click Actions</div>
      <div class="ai-chips">
        <button class="ai-chip" data-rw="fix_grammar">✅ Fix Grammar</button>
        <button class="ai-chip" data-rw="make_formal">💼 Make Formal</button>
        <button class="ai-chip" data-rw="make_friendly">😊 Friendly</button>
        <button class="ai-chip" data-rw="shorten_to_fit">📐 Shorten to Fit</button>
        <button class="ai-chip" data-rw="expand">➕ Expand</button>
      </div>
      <div class="ai-row">
        <select class="ai-select" id="aiRwLang" style="flex:1;">
          <option value="English">Translate → English</option>
          <option value="Hindi">Translate → Hindi</option>
          <option value="Bengali">Translate → Bengali</option>
          <option value="Spanish">Translate → Spanish</option>
          <option value="French">Translate → French</option>
          <option value="German">Translate → German</option>
        </select>
        <button class="ai-chip" data-rw="translate">🌐 Translate</button>
      </div>
      <div class="ai-row">
        <input type="text" class="ai-input" id="aiRwCustom" placeholder="Or custom instruction..." style="flex:1;" />
        <button class="ai-primary" id="aiRwCustomBtn">Run</button>
      </div>
      <div class="ai-status" id="aiRwStatus"></div>
      <div id="aiRwResultWrap" style="display:none; flex-direction:column; gap:8px;">
        <div class="ai-label">AI Suggestion</div>
        <textarea class="ai-ta" id="aiRwOutput"></textarea>
        <div class="ai-row">
          <button class="ai-green" id="aiApplySelectedBtn" style="flex:1;">✅ Apply to Selected Box</button>
          <button class="btn" id="aiCopyRwBtn">📋 Copy</button>
        </div>
      </div>
    </div>

    <!-- TAB 2: HANDWRITING READER -->
    <div class="ai-body" id="aiPanel_handwriting" style="display:none;">
      <div class="ai-label">1. Choose Handwriting Source</div>
      <div class="ai-row">
        <select class="ai-select" id="aiHwSource" style="flex:1;">
          <option value="current_page">Current Open PDF / Photo Page</option>
          <option value="upload_photo">Upload Handwritten Photo Here</option>
        </select>
        <select class="ai-select" id="aiHwPage" style="width:88px;"></select>
      </div>
      <input type="file" id="aiHwFileInput" accept="image/png,image/jpeg,image/webp,image/bmp" hidden />
      <div class="hw-drop" id="aiHwDrop" style="display:none;">📷 Click to choose handwritten photo (JPG / PNG)</div>

      <div class="ai-label">2. Reading Mode & Script</div>
      <div class="ai-row">
        <select class="ai-select" id="aiHwMode" style="flex:1;">
          <option value="clean">Clean Line-by-Line Transcription</option>
          <option value="notes">Structured Study / Meeting Notes</option>
          <option value="translate">Read & Translate to English</option>
        </select>
        <select class="ai-select" id="aiHwLang" style="width:105px;">
          <option value="Auto">Auto Script</option>
          <option value="English">English</option>
          <option value="Hindi">Hindi</option>
          <option value="Bengali">Bengali</option>
          <option value="Mixed English + Hindi/Bengali">Mixed</option>
        </select>
      </div>

      <button class="ai-primary" id="aiHwRunBtn" style="width:100%;">✍️ Read Handwriting with Gemini Vision</button>
      <div class="ai-status" id="aiHwStatus"></div>

      <div id="aiHwResultWrap" style="display:none; flex-direction:column; gap:8px;">
        <div class="ai-label">Transcribed Editable Text</div>
        <textarea class="ai-ta" id="aiHwOutput" style="min-height:175px;"></textarea>
        <div class="ai-row">
          <button class="ai-green" id="aiHwPlaceBtn" style="flex:1;" title="Adds clean typed lines onto the active PDF page">➕ Place on PDF</button>
          <button class="btn" id="aiHwCopyBtn">📋 Copy</button>
          <button class="btn" id="aiHwTxtBtn">💾 .txt</button>
        </div>
      </div>
    </div>

    <!-- TAB 3: ASK PDF -->
    <div class="ai-body" id="aiPanel_ask" style="display:none;">
      <div class="ai-row">
        <span class="ai-label">Target Page:</span>
        <select class="ai-select" id="aiAskPage" style="flex:1;"></select>
      </div>
      <div class="ai-chips">
        <button class="ai-chip" data-ask="Summarize this page in 5 clear bullet points.">📝 Summarize</button>
        <button class="ai-chip" data-ask="List all key numbers, dates, amounts, and names on this page.">🔢 Key Data</button>
        <button class="ai-chip" data-ask="Explain this page in very simple, easy-to-understand words.">💡 Explain Simply</button>
        <button class="ai-chip" data-ask="Find any typos, missing fields, or errors on this page.">🔎 Spot Errors</button>
      </div>
      <div class="ai-row">
        <input type="text" class="ai-input" id="aiAskInput" placeholder="Ask anything about this page..." style="flex:1;" />
        <button class="ai-primary" id="aiAskSendBtn">Ask</button>
      </div>
      <div class="ai-status" id="aiAskStatus"></div>
      <div class="ai-box" id="aiAskOutput" style="display:none;"></div>
      <button class="btn" id="aiAskCopyBtn" style="display:none; align-self:flex-end;">📋 Copy Answer</button>
    </div>
  `;
  document.body.appendChild(drawer);

  // Inject "✨ Gemini AI" button into existing topbar right before Apply & Download
  const topbar = document.querySelector(".topbar");
  const applyBtn = document.getElementById("applyBtn");
  if (topbar && applyBtn) {
    const aiBtn = document.createElement("button");
    aiBtn.className = "btn btn-ai-top";
    aiBtn.id = "toggleGeminiBtn";
    aiBtn.textContent = "✨ Gemini AI";
    aiBtn.title = "Open Gemini AI Rewriter, Handwriting Reader & PDF Chat";
    aiBtn.onclick = () => toggleDrawer();
    topbar.insertBefore(aiBtn, applyBtn);
  }

  function getSavedKey() { return (localStorage.getItem(KEY_STORAGE) || "").trim(); }
  function aiHeaders() {
    const h = {};
    const k = getSavedKey();
    if (k) h["X-Gemini-Key"] = k;
    return h;
  }

  async function refreshStatus() {
    const st = document.getElementById("aiKeyState");
    document.getElementById("aiKeyInput").value = getSavedKey();
    try {
      const data = await fetch("/api/ai/status").then(r => r.json());
      if (!data.sdk_ready) {
        st.style.color = "#dc2626";
        st.textContent = "SDK missing — run: pip install --upgrade google-genai";
      } else if (getSavedKey()) {
        st.style.color = "#15803d";
        st.textContent = `✅ Using your saved browser key (${data.default_model})`;
      } else if (data.has_server_key) {
        st.style.color = "#15803d";
        st.textContent = `✅ Server GEMINI_API_KEY active (${data.default_model})`;
      } else {
        st.style.color = "#b45309";
        st.textContent = "Paste a free key from aistudio.google.com/apikey to activate.";
      }
    } catch {}
  }

  function refreshPageSelectors() {
    const count = (typeof pagesData !== "undefined" && Array.isArray(pagesData)) ? pagesData.length : 0;
    ["aiHwPage", "aiAskPage"].forEach(id => {
      const sel = document.getElementById(id);
      const prev = sel.value;
      sel.innerHTML = "";
      if (!count) {
        const o = document.createElement("option"); o.value = "0"; o.textContent = "No PDF"; sel.appendChild(o);
      } else {
        for (let i = 0; i < count; i++) {
          const o = document.createElement("option"); o.value = String(i); o.textContent = `Page ${i + 1}`; sel.appendChild(o);
        }
        if (prev && Number(prev) < count) sel.value = prev;
      }
    });
  }

  function syncSelectedTextToSidebar() {
    const banner = document.getElementById("aiSelBanner");
    const inp = document.getElementById("aiRwInput");
    const sel = (typeof selected !== "undefined") ? selected : null;
    if (sel && sel.type === "edit" && typeof editsMap !== "undefined" && editsMap[sel.id]) {
      const ed = editsMap[sel.id];
      banner.textContent = `Selected PDF Edit (Page ${sel.pageNum + 1}) — ready to rewrite & apply!`;
      if (document.activeElement !== inp) inp.value = ed.new_text || "";
    } else if (sel && sel.type === "new" && typeof newTexts !== "undefined") {
      const nt = newTexts.find(t => t.id === sel.id);
      if (nt) {
        banner.textContent = `Selected Added Text (Page ${sel.pageNum + 1}) — ready to rewrite & apply!`;
        if (document.activeElement !== inp) inp.value = nt.text || "";
      }
    } else {
      banner.textContent = "Tip: Click or drag any PDF text box to select it, or paste text below.";
    }
  }

  function toggleDrawer(forceOpen) {
    aiOpen = typeof forceOpen === "boolean" ? forceOpen : !aiOpen;
    drawer.classList.toggle("open", aiOpen);
    if (aiOpen) { refreshPageSelectors(); syncSelectedTextToSidebar(); refreshStatus(); }
  }

  function switchAiTab(tab) {
    aiTab = tab;
    drawer.querySelectorAll(".ai-tab").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
    ["rewrite", "handwriting", "ask"].forEach(k => {
      document.getElementById("aiPanel_" + k).style.display = k === tab ? "flex" : "none";
    });
    refreshPageSelectors();
    if (tab === "rewrite") syncSelectedTextToSidebar();
  }

  // Event wiring
  document.getElementById("aiCloseBtn").onclick = () => toggleDrawer(false);
  document.getElementById("aiKeyToggleBtn").onclick = () => { document.getElementById("aiKeyPanel").classList.toggle("open"); refreshStatus(); };
  document.getElementById("aiSaveKeyBtn").onclick = () => {
    const val = document.getElementById("aiKeyInput").value.trim();
    if (val) localStorage.setItem(KEY_STORAGE, val); else localStorage.removeItem(KEY_STORAGE);
    refreshStatus();
  };
  drawer.querySelectorAll(".ai-tab").forEach(b => b.onclick = () => switchAiTab(b.dataset.tab));

  document.addEventListener("mouseup", () => { if (aiOpen) setTimeout(() => { refreshPageSelectors(); syncSelectedTextToSidebar(); }, 40); });

  // ---- REWRITE ----
  async function runRewrite(action) {
    const text = document.getElementById("aiRwInput").value.trim();
    const st = document.getElementById("aiRwStatus");
    if (!text) { st.style.color = "#dc2626"; st.textContent = "Select a PDF text box or enter text first."; return; }
    st.style.color = "#2563eb"; st.textContent = "✨ Gemini is rewriting...";
    try {
      const fd = new FormData();
      fd.append("text", text);
      fd.append("action", action);
      fd.append("target_lang", document.getElementById("aiRwLang").value);
      fd.append("custom_prompt", document.getElementById("aiRwCustom").value);
      const res = await fetch("/api/ai/rewrite", { method: "POST", body: fd, headers: aiHeaders() });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Rewrite failed.");
      document.getElementById("aiRwOutput").value = data.result;
      document.getElementById("aiRwResultWrap").style.display = "flex";
      st.style.color = "#15803d"; st.textContent = `✅ Ready (${data.model})`;
    } catch (err) {
      st.style.color = "#dc2626"; st.textContent = `❌ ${err.message}`;
      if (err.message.toLowerCase().includes("api key")) document.getElementById("aiKeyPanel").classList.add("open");
    }
  }
  drawer.querySelectorAll("[data-rw]").forEach(b => b.onclick = () => runRewrite(b.dataset.rw));
  document.getElementById("aiRwCustomBtn").onclick = () => runRewrite("custom");

  document.getElementById("aiApplySelectedBtn").onclick = () => {
    const val = document.getElementById("aiRwOutput").value.trim();
    const st = document.getElementById("aiRwStatus");
    if (!val) return;
    const sel = (typeof selected !== "undefined") ? selected : null;
    if (sel && sel.type === "edit" && typeof editsMap !== "undefined" && editsMap[sel.id]) {
      pushHistory();
      const ed = editsMap[sel.id];
      ed.new_text = val;
      syncEditTargetOrigin(ed);
      renderPageOverlays(sel.pageNum);
      updateEditCount();
      setStatus("Applied Gemini rewrite to selected PDF text box (Ctrl+Z to undo).");
      st.style.color = "#15803d"; st.textContent = "✅ Applied to PDF box!";
    } else if (sel && sel.type === "new" && typeof newTexts !== "undefined") {
      const nt = newTexts.find(t => t.id === sel.id);
      if (nt) {
        pushHistory();
        nt.text = val;
        syncNewTextMetrics(nt);
        renderPageOverlays(sel.pageNum);
        updateEditCount();
        setStatus("Applied Gemini rewrite to added text box.");
        st.style.color = "#15803d"; st.textContent = "✅ Applied to added text box!";
      }
    } else {
      st.style.color = "#b45309";
      st.textContent = "Click an edited or added text box on the PDF first, then click Apply (or Copy).";
    }
  };
  document.getElementById("aiCopyRwBtn").onclick = () => navigator.clipboard.writeText(document.getElementById("aiRwOutput").value);

  // ---- HANDWRITING READER ----
  const hwSrcSel = document.getElementById("aiHwSource");
  const hwDrop = document.getElementById("aiHwDrop");
  const hwFileInp = document.getElementById("aiHwFileInput");
  hwSrcSel.onchange = () => {
    const isUp = hwSrcSel.value === "upload_photo";
    hwDrop.style.display = isUp ? "block" : "none";
    document.getElementById("aiHwPage").style.display = isUp ? "none" : "block";
  };
  hwDrop.onclick = () => hwFileInp.click();
  hwFileInp.onchange = () => {
    hwUploadedFile = hwFileInp.files[0] || null;
    hwDrop.textContent = hwUploadedFile ? `📷 Selected: ${hwUploadedFile.name}` : "📷 Click to choose handwritten photo (JPG / PNG)";
  };

  document.getElementById("aiHwRunBtn").onclick = async () => {
    const btn = document.getElementById("aiHwRunBtn");
    const st = document.getElementById("aiHwStatus");
    const isUp = hwSrcSel.value === "upload_photo";
    const fid = (typeof currentFileId !== "undefined") ? currentFileId : null;

    if (isUp && !hwUploadedFile) { st.style.color = "#dc2626"; st.textContent = "Choose a handwritten photo first."; return; }
    if (!isUp && !fid) { st.style.color = "#dc2626"; st.textContent = "Upload a PDF/photo on the left, or switch source to 'Upload Handwritten Photo Here'."; return; }

    btn.disabled = true; btn.textContent = "⏳ Reading handwriting...";
    st.style.color = "#2563eb"; st.textContent = "Sending high-res page image to Gemini Vision...";
    try {
      const fd = new FormData();
      if (isUp) fd.append("file", hwUploadedFile);
      else { fd.append("file_id", fid); fd.append("page_num", document.getElementById("aiHwPage").value || "0"); }
      fd.append("mode", document.getElementById("aiHwMode").value);
      fd.append("language_hint", document.getElementById("aiHwLang").value);

      const res = await fetch("/api/ai/handwriting", { method: "POST", body: fd, headers: aiHeaders() });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Handwriting read failed.");
      document.getElementById("aiHwOutput").value = data.text;
      document.getElementById("aiHwResultWrap").style.display = "flex";
      st.style.color = "#15803d"; st.textContent = `✅ Transcription complete (${data.model})`;
    } catch (err) {
      st.style.color = "#dc2626"; st.textContent = `❌ ${err.message}`;
      if (err.message.toLowerCase().includes("api key")) document.getElementById("aiKeyPanel").classList.add("open");
    } finally {
      btn.disabled = false; btn.textContent = "✍️ Read Handwriting with Gemini Vision";
    }
  };

  document.getElementById("aiHwCopyBtn").onclick = () => {
    navigator.clipboard.writeText(document.getElementById("aiHwOutput").value);
    document.getElementById("aiHwStatus").textContent = "✅ Copied transcription to clipboard!";
  };
  document.getElementById("aiHwTxtBtn").onclick = () => {
    const blob = new Blob([document.getElementById("aiHwOutput").value], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "Handwriting_Transcript.txt"; a.click(); URL.revokeObjectURL(a.href);
  };
  document.getElementById("aiHwPlaceBtn").onclick = () => {
    const txt = document.getElementById("aiHwOutput").value.trim();
    const st = document.getElementById("aiHwStatus");
    if (!txt || typeof pagesData === "undefined" || !pagesData.length) {
      st.style.color = "#b45309"; st.textContent = "Open a PDF or picture in the editor first to place text onto it."; return;
    }
    const pageNum = parseInt(document.getElementById("aiHwPage").value || "0", 10);
    const lines = txt.split(/\r?\n/).map(l => l.trim()).filter(Boolean).slice(0, 35);
    pushHistory();
    let yCursor = 42;
    let lastId = null;
    lines.forEach((line, idx) => {
      const id = `new_hw_${Date.now()}_${idx}`;
      const item = {
        id, page_num: pageNum, x: 40, box_top: yCursor, y: 0, rotation: 0,
        text: line, size: 11, color: "#111827", font_choice: "gfont:Arimo", bold: false, italic: false,
      };
      syncNewTextMetrics(item);
      newTexts.push(item);
      lastId = id;
      yCursor += 16;
    });
    if (lastId) selected = { type: "new", id: lastId, pageNum };
    renderPageOverlays(pageNum);
    updateEditCount();
    setStatus(`Placed ${lines.length} transcribed line(s) onto Page ${pageNum + 1} — drag, resize, or rotate freely!`);
    st.style.color = "#15803d"; st.textContent = `✅ Placed ${lines.length} editable line(s) on Page ${pageNum + 1}!`;
  };

  // ---- ASK PDF ----
  async function runAsk(question) {
    const st = document.getElementById("aiAskStatus");
    const out = document.getElementById("aiAskOutput");
    const fid = (typeof currentFileId !== "undefined") ? currentFileId : null;
    if (!fid) { st.style.color = "#dc2626"; st.textContent = "Upload a PDF or picture first."; return; }
    const q = (question || "").trim();
    if (!q) return;

    const pageNum = parseInt(document.getElementById("aiAskPage").value || "0", 10);
    let ocrText = "";
    if (typeof pagesData !== "undefined" && pagesData[pageNum] && pagesData[pageNum].spans?.length) {
      ocrText = pagesData[pageNum].spans.map(sp => (typeof editsMap !== "undefined" && editsMap[sp.id]) ? editsMap[sp.id].new_text : sp.text).join("\n");
    }

    st.style.color = "#2563eb"; st.textContent = "✨ Gemini is analyzing Page " + (pageNum + 1) + "...";
    try {
      const fd = new FormData();
      fd.append("file_id", fid);
      fd.append("page_num", String(pageNum));
      fd.append("question", q);
      fd.append("ocr_text", ocrText);
      const res = await fetch("/api/ai/chat", { method: "POST", body: fd, headers: aiHeaders() });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Chat failed.");
      out.textContent = data.answer;
      out.style.display = "block";
      document.getElementById("aiAskCopyBtn").style.display = "inline-flex";
      st.style.color = "#15803d";
      st.textContent = `✅ Answered via ${data.model}${data.used_vision ? " (Vision)" : ""}`;
    } catch (err) {
      st.style.color = "#dc2626"; st.textContent = `❌ ${err.message}`;
      if (err.message.toLowerCase().includes("api key")) document.getElementById("aiKeyPanel").classList.add("open");
    }
  }
  drawer.querySelectorAll("[data-ask]").forEach(b => b.onclick = () => {
    document.getElementById("aiAskInput").value = b.dataset.ask;
    runAsk(b.dataset.ask);
  });
  document.getElementById("aiAskSendBtn").onclick = () => runAsk(document.getElementById("aiAskInput").value);
  document.getElementById("aiAskInput").addEventListener("keydown", e => { if (e.key === "Enter") runAsk(e.target.value); });
  document.getElementById("aiAskCopyBtn").onclick = () => navigator.clipboard.writeText(document.getElementById("aiAskOutput").textContent);

  // Auto-open Handwriting tab if visited via /handwriting-reader
  if (window.location.pathname === "/handwriting-reader") {
    toggleDrawer(true);
    switchAiTab("handwriting");
  }
})();