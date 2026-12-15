// Ledger Obscura - Cloudflare Worker cron that starts the scan on GitHub Actions on time.
// GitHub's own `schedule:` never fired for this repo (15 Dec 2569), so this Worker calls
// workflow_dispatch on .github/workflows/update_set.yml with the right `mode` instead.
//
// Cloudflare setup (see README section "ตัวตั้งเวลา"):
//   - Cron Triggers (UTC, same as update_set.yml): 37 1 * * MON-FRI · 13 2 * * MON-FRI · 47 5 * * MON-FRI · 33 11 * * MON-FRI
//   - Secret GH_TOKEN: fine-grained GitHub token, only repo ledger-obscura, permission Actions = Read and write
//     (the owner creates it and pastes it in Cloudflare; never put it in this file - the repo is public)
// A run started twice for the same slot does not resend LINE: alerted_date + concurrency + checkout of latest main.

const REPO = "nopakun01-afk/ledger-obscura";
const WORKFLOW = "update_set.yml";

// scheduled time (UTC "H:MM") -> mode input of update_set.yml
// (matched on the time, not on the cron text, so it does not depend on how Cloudflare writes the cron)
const MODES = {
  "1:37": "scan",         // 08:37 TH  main scan, LINE to customers (once per data date)
  "2:13": "scan",         // 09:13 TH  backup, LINE not resent
  "5:47": "price_only",   // 12:47 TH  latest prices only, no LINE
  "11:33": "evening",     // 18:33 TH  full scan, no LINE
};

function slot(scheduledTime) {
  const d = new Date(scheduledTime);
  return `${d.getUTCHours()}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}

async function dispatch(env, mode) {
  return fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: "POST",
    headers: {
      "Authorization": `Bearer ${env.GH_TOKEN}`,
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "ledger-obscura-cron",
    },
    body: JSON.stringify({ ref: "main", inputs: { mode } }),
  });
}

export default {
  async scheduled(event, env, ctx) {
    const mode = MODES[slot(event.scheduledTime)];
    if (!mode) {
      console.log(`no mode for ${slot(event.scheduledTime)} UTC (cron "${event.cron}"), nothing started`);
      return;
    }
    for (let attempt = 1; attempt <= 3; attempt++) {
      const res = await dispatch(env, mode);
      if (res.status === 204) {
        console.log(`started ${WORKFLOW} mode=${mode} (cron ${event.cron})`);
        return;
      }
      console.log(`attempt ${attempt}: GitHub answered ${res.status} ${(await res.text()).slice(0, 200)}`);
      await new Promise((r) => setTimeout(r, 5000 * attempt));
    }
    throw new Error(`could not start ${WORKFLOW} mode=${mode}`);  // shows as a failed cron in Cloudflare
  },
};
