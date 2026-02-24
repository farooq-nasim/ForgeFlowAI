const out = document.getElementById("harnessOut");
const checks = [];

function add(name, pass, details = "") {
  checks.push({ name, pass, details });
}

function render() {
  if (!out) return;
  const lines = checks.map((c) => `${c.pass ? "PASS" : "FAIL"} - ${c.name}${c.details ? ` (${c.details})` : ""}`);
  out.textContent = lines.join("\n");
}

async function run() {
  checks.length = 0;
  let indexHtml = "";
  try {
    const resp = await fetch("./index.html", { cache: "no-store" });
    indexHtml = await resp.text();
  } catch {
    indexHtml = "";
  }

  add("index.html readable", !!indexHtml);
  add("tab controls declared", /data-tab=\"setup\"/.test(indexHtml) && /data-tab=\"bronze\"/.test(indexHtml));
  add("run strip declared", /class=\"run-strip\"/.test(indexHtml));
  add("source dropdown declared", /id=\"ingSourceSelect\"/.test(indexHtml));
  add("module entry declared", indexHtml.includes('type=\"module\" src=\"./js/main.js'));

  render();
}

document.getElementById("runHarness")?.addEventListener("click", run);
run();
