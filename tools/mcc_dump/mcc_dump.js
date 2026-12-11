// MCC data dump. Paste into the DevTools console (Cmd+Option+J) of the logged-in MCC tab.
// Read-only GETs to the site's own API (/api/...), one at a time, 150 ms apart; backs off on 429.
// Saves mcc_dump_<time>.json to Downloads. Progress: type __mcc in the console.
// Options before pasting, e.g.: window.MCC_OPTS = {maxMatches: 200, handMatches: 50}
(async () => {
  const S = (window.__mcc = { status: "running", requests: 0, errors: [] });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const api = async (p, tries = 0) => {
    S.requests++;
    await sleep(150);
    const r = await fetch("/api" + p, { headers: { accept: "application/json" }, credentials: "same-origin" });
    if ((r.status === 429 || r.status >= 500) && tries < 4) {
      await sleep(1000 * (Number(r.headers.get("retry-after")) || 2 ** (tries + 1)));
      return api(p, tries + 1);
    }
    const t = await r.text();
    if (!r.ok) throw new Error(r.status + " " + p + " " + t.slice(0, 200));
    return t ? JSON.parse(t) : null;
  };
  const O = window.MCC_OPTS || {};
  const MAX_MATCHES = O.maxMatches ?? 300;    // newest first (~4-5 laps vs every opponent; all rounds would be 5000+)
  const HAND_MATCHES = O.handMatches ?? 300;  // full hand histories for the newest this many matches
  const out = { fetched_at: new Date().toISOString(), matches: [], logs: {}, hands: {} };
  try {
    for (const [k, p] of [["me", "/me"], ["rounds", "/rounds"], ["versions", "/versions"], ["stats", "/stats"], ["leaderboard", "/leaderboard"]]) {
      try { out[k] = await api(p); } catch (e) { S.errors.push(String(e)); }
    }
    for (let off = 0; off < MAX_MATCHES; off += 100) {
      const r = await api(`/matches?offset=${off}&limit=100`);
      const ms = r.matches || [];
      out.matches.push(...ms);
      S.matches_total = r.total;
      if (ms.length < 100 || off + 100 >= (r.total || 0)) break;
    }
    S.matches = out.matches.length;
    const ids = out.matches.map((m) => m.id ?? m.match_id).filter((x) => x !== undefined);
    for (let i = 0; i < ids.length; i++) {
      const id = ids[i];
      S.at = `log ${i + 1}/${ids.length}`;
      try { out.logs[id] = await api(`/matches/${encodeURIComponent(id)}/log`); }
      catch (e) { out.logs[id] = { error: String(e).slice(0, 120) }; }
      if (i % 25 === 0) console.log("MCC dump", S.at, "requests", S.requests);
      if (i < HAND_MATCHES) {
        S.at = `hands ${i + 1}/${Math.min(HAND_MATCHES, ids.length)}`;
        const hs = [];
        try {
          for (let off = 0; off < 5000; off += 200) {
            const r = await api(`/matches/${encodeURIComponent(id)}/hands?offset=${off}&limit=200`);
            const h = r.hands || [];
            hs.push(...h);
            if (h.length < 200 || (r.total !== undefined && off + 200 >= r.total)) break;
          }
        } catch (e) { S.errors.push(String(e).slice(0, 160)); }
        out.hands[id] = hs;
      }
    }
    out.progress = S;
    const blob = new Blob([JSON.stringify(out)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "mcc_dump_" + out.fetched_at.replace(/[:.]/g, "-") + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    S.status = "done";
    console.log("MCC dump done", S);
  } catch (e) {
    S.status = "failed: " + String(e).slice(0, 200);
    console.error(S.status);
  }
})();
