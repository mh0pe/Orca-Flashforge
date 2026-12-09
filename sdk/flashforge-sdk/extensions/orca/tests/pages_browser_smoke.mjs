// Actual Chromium executes the packaged page, with an explicit Orca bridge double.
// This fixture never contacts a printer, cloud backend, or external web resource.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const options = {};
for (let i = 2; i < process.argv.length; i += 2) options[process.argv[i]] = process.argv[i + 1];
const progress = { checks: [], page_errors: [], external_requests: [], browser_version: null };
let activeBrowser = null;
try {
const runtimeModules = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
const { chromium } = runtimeModules
  ? require(resolve(runtimeModules, "playwright")) : require("playwright");
const modulePath = options["--ui-module"] || resolve(dirname(fileURLToPath(import.meta.url)), "../flashforge_orca/pages_ui.py");
const extracted = spawnSync(process.env.PYTHON || "python3", [
  "-c", "import runpy,json,sys; source=runpy.run_path(sys.argv[1])['PAGE_HTML']; print(source.replace('@@BOOTSTRAP@@',json.dumps({'session':'browser-fixture','next_id':1})))",
  modulePath,
], { encoding: "utf8", maxBuffer: 2 * 1024 * 1024 });
assert.equal(extracted.status, 0, "Python could not load the Pages asset");
const html = extracted.stdout;
const executable = options["--chromium"] || process.env.CHROMIUM_EXECUTABLE;
const browser = await chromium.launch({ executablePath: executable, headless: true, args: ["--no-sandbox"] });
activeBrowser = browser;
progress.browser_version = browser.version();
const context = await browser.newContext({ viewport: { width: 1280, height: 960 } });
const page = await context.newPage();
const pageErrors = progress.page_errors, externalRequests = progress.external_requests, checks = progress.checks;
page.on("pageerror", error => pageErrors.push(error.message));
page.on("request", request => {
  if (/^https?:/.test(request.url())) externalRequests.push(request.url());
});
await context.addInitScript(() => {
  let callback = null;
  window.bridgeMessages = [];
  window.orca = {
    onMessage(handler) { callback = handler; },
    postMessage(message) { window.bridgeMessages.push(structuredClone(message)); },
  };
  window.fixtureReply = (operation, result, error) => {
    const message = window.bridgeMessages.filter(item => item.op === operation).at(-1);
    if (!message || !callback) throw new Error("No pending fixture operation");
    callback({ v: 1, session: message.session, id: message.id, op: operation,
               ok: !error, ...(error ? { error } : { result }) });
  };
});
async function message(operation, count = 1) {
  await page.waitForFunction(({ operation, count }) =>
    window.bridgeMessages.filter(item => item.op === operation).length >= count, { operation, count });
  return page.evaluate(op => window.bridgeMessages.filter(item => item.op === op).at(-1), operation);
}
async function reply(operation, result, error) {
  await page.evaluate(({ operation, result, error }) => window.fixtureReply(operation, result, error),
                      { operation, result, error });
}
const fileName = "<img src=x onerror=alert(1)> 灯.gcode";
const status = {
  connected: true, serial_number: "fixture-serial",
  product: { bed_temperature_control: 1, nozzle_temperature_control: 1, light_control: 1,
             internal_fan_control: 1, external_fan_control: 1 },
  telemetry: {
    snapshot: { status: "ready", print_progress: 0.5, estimated_time: 121,
                right_temperature: 210, bed_temperature: 55, remaining_disk_space: 2,
                right_target_temperature: 210, bed_target_temperature: 60 },
    material_station: { slots: [{ slot_id: 8, has_filament: true,
                                 material_name: "PLA", material_color: "#abcdef" }] },
  },
};
try {
  await page.goto("data:text/html," + encodeURIComponent(html));
  await message("state");
  await reply("state", { lan: { connected: false }, cloud: { authenticated: false } });
  assert.equal(await page.locator("#bed-set").isDisabled(), true);
  assert.equal(await page.locator("#cloud-panel").isVisible(), false);
  checks.push("initial state disables unavailable controls and uses the LAN tab");

  await page.locator("#saved-file").setInputFiles({
    name: "historical.conf", mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify({ local_machines: [], user_token: "synthetic-import-secret" })),
  });
  await page.locator("#saved-preview").click();
  const preview = await message("saved.preview");
  assert.equal(typeof preview.args.payload, "string");
  await reply("saved.preview", { preview_id: "fixture-preview", added: 1, unchanged: 0, conflicts: [],
    checksum_trailer_present: false,
    devices: [{ device_id: "saved-id", name: "Workshop", placement: "Desk", product_id: 42 }] });
  assert.equal(await page.locator("#saved-apply").isDisabled(), false);
  assert.doesNotMatch(await page.locator("#saved-output").innerText(), /fixture-preview|synthetic-import-secret/);
  await page.locator("#saved-apply").click();
  assert.deepEqual((await message("saved.apply")).args, { preview_id: "fixture-preview" });
  await reply("saved.apply", { saved: true, added: 1, unchanged: 0, conflicts: [],
    devices: [{ device_id: "saved-id", name: "Workshop", placement: "Desk", product_id: 42 }] });
  assert.equal(await page.locator("#saved-apply").isDisabled(), true);
  await page.locator("#saved-preview").click();
  await message("saved.preview", 2);
  await page.locator("#saved-file").setInputFiles({
    name: "another.conf", mimeType: "application/json", buffer: Buffer.from('{"local_machines":[]}'),
  });
  await reply("saved.preview", { preview_id: "stale-preview", devices: [{ name: "Stale file" }] });
  assert.equal(await page.locator("#saved-apply").isDisabled(), true);
  assert.equal(await page.locator("#saved-output").innerText(), "");
  checks.push("saved metadata requires preview/save and a changed file invalidates a late preview");

  await page.locator("#lan-host").fill("127.0.0.1");
  await page.locator("#lan-port").fill("8899");
  await page.locator("#lan-serial").fill("fixture-serial");
  await page.locator("#lan-code").fill("synthetic-pairing-secret");
  await page.locator("#lan-tls").uncheck();
  await page.locator("#lan-plain").check();
  await page.locator("#lan-connect button[type=submit]").click();
  const connected = await message("lan.connect");
  assert.deepEqual(connected.args, { host: "127.0.0.1", port: 8899, use_ssl: false,
    allow_plaintext: true, serial_number: "fixture-serial", check_code: "synthetic-pairing-secret" });
  assert.equal(await page.locator("#lan-code").inputValue(), "");
  await reply("lan.connect", status);
  assert.match(await page.locator("#metrics").innerText(), /50%/);
  assert.match(await page.locator("#metrics").innerText(), /3 min/);
  assert.equal(await page.locator("#bed-set").isDisabled(), false);
  assert.match(await page.locator("#slots").innerText(), /Slot 8/);
  checks.push("LAN connection request is typed, secret input is cleared, and telemetry renders");

  await page.locator("#files-refresh").click();
  await message("lan.files");
  await reply("lan.files", { files: [{
    file_name: fileName, printing_time: 70, total_filament_weight_grams: 2.5,
    tool_count: 1, uses_material_station: true,
    tools: [{ tool_id: 7, slot_id: 8, material_name: "PLA", material_color: "#112233" }],
  }] });
  assert.match(await page.locator("#files").innerText(), /<img src=x onerror=alert\(1\)>/);
  assert.equal(await page.locator("#files img").count(), 0);
  await page.locator("#files button").click();
  await page.locator("#tool-mappings select").selectOption("8");
  await page.locator("#timelapse").check();
  await page.locator("#start-file button[type=submit]").click();
  const printing = await message("lan.start_file");
  assert.deepEqual(printing.args, {
    file_name: fileName, tool_count: 1, use_material_station: true,
    slot_mappings: [{ tool_id: 7, slot_id: 8 }], leveling: false,
    flow_calibration: false, first_layer_inspection: false, time_lapse_video: true,
  });
  await reply("lan.start_file", { acknowledged: true, execution_observed: false });
  assert.match(await page.locator("#notice").innerText(), /Execution has not yet been observed/);
  checks.push("file labels stay text and printing uses reported tool/slot IDs with separate acknowledgement");

  await page.locator("#thumbnail-load").click();
  await message("lan.thumbnail");
  await page.locator("#files-refresh").click();
  await reply("lan.files", { files: [{ file_name: "another.gcode", tool_count: 1 }] });
  await page.locator("#files button").click();
  await reply("lan.thumbnail", { image_data_base64: "iVBORw0KGgo=" });
  assert.equal(await page.locator("#thumbnail").isVisible(), false);
  checks.push("a prior file thumbnail cannot replace the new selection");

  await page.locator("[data-light=open]").click();
  await message("lan.light");
  await reply("lan.light", null, { message: "Request cancelled", remote_outcome: "unknown" });
  assert.match(await page.locator("#notice").innerText(), /remote outcome is unknown/);
  assert.equal(await page.evaluate(() => window.bridgeMessages.filter(item => item.op === "lan.light").length), 1);
  await page.locator("#cancel").click();
  await message("cancel");
  await reply("cancel", { cancellation_requested: true });
  checks.push("unknown mutation outcome is visible and never triggers a page retry");

  await page.locator("#refresh").click();
  await message("lan.refresh");
  await page.locator("#lan-disconnect").click();
  await message("lan.disconnect");
  await reply("lan.disconnect", { connected: false });
  await reply("lan.refresh", status);
  assert.equal(await page.locator("#files tr").count(), 0);
  assert.equal(await page.locator("#tool-mappings select").count(), 0);
  assert.equal(await page.locator("#bed-set").isDisabled(), true);
  assert.equal(await page.locator("#selected-printer").innerText(), "No printer connected");
  checks.push("disconnect clears prior selections and rejects a late old-printer response");

  await page.locator("#cloud-tab").click();
  assert.equal(await page.locator("#cloud-panel").isVisible(), true);
  for (const [id, value] of Object.entries({
    "auth-origin": "https://auth.invalid", "device-origin": "https://device.invalid",
    "profile-origin": "https://profile.invalid", "binding-origin": "https://binding.invalid",
    "oauth-client": "fixture-oauth", "cloud-client": "fixture-device-client",
    "app-id": "42", "platform-id": "17", "cloud-user": "fixture-user",
    "cloud-password": "synthetic-password-secret",
  })) await page.locator("#" + id).fill(value);
  await page.locator("#cloud-login button[type=submit]").click();
  const login = await message("cloud.login");
  assert.equal(login.args.password, "synthetic-password-secret");
  assert.equal(login.args.app_id, 42);
  assert.equal(login.args.platform_id, 17);
  assert.equal(await page.locator("#cloud-password").inputValue(), "");
  await reply("cloud.login", { authenticated: true, expires_in_seconds: 60 });
  assert.match(await page.locator("#cloud-status").innerText(), /Signed in/);
  await page.locator("#cloud-devices").click();
  await message("cloud.devices");
  await reply("cloud.devices", { page: 1, has_next: false, devices: [{
    device_id: "cloud-id", name: "Fixture", serial_number: "fixture-serial", status: "online",
  }, {
    device_id: "other-id", name: "Other fixture", serial_number: "other-serial", status: "online",
  }] });
  await page.locator("#devices button").first().click();
  await page.locator("#cloud-files").click();
  await message("cloud.files");
  await page.locator("#devices button").nth(1).click();
  await reply("cloud.files", { files: [{ file_name: "prior-device.gcode" }] });
  assert.equal(await page.locator("#cloud-details").innerText(), "");
  await page.locator("#devices button").first().click();
  checks.push("a prior cloud-device response cannot replace the current selection");

  await page.getByLabel("Include Fixture in device workflows").check();
  await page.locator("#fleet-load").click();
  await message("cloud.files", 2);
  await message("cloud.detail");
  await reply("cloud.files", { files: [{ file_name: "fleet.gcode", tool_count: 1,
                                        uses_material_station: false }] });
  await reply("cloud.detail", { telemetry: { snapshot: { status: "ready" } }, product: {} });
  await page.locator("#fleet-targets select").first().selectOption("fleet.gcode");
  await page.locator("#fleet-start").click();
  const fleet = await message("cloud.fleet.start");
  assert.deepEqual(fleet.args.targets, [{
    device_id: "cloud-id", file_name: "fleet.gcode", tool_count: 1, use_material_station: false,
    slot_mappings: [], leveling: false, flow_calibration: false,
    first_layer_inspection: false, time_lapse_video: false,
  }]);
  await message("cloud.fleet.status");
  await reply("cloud.fleet.status", { fleet_id: fleet.id, targets: [{
    device_id: "cloud-id", state: "dispatching", remote_outcome: "not_sent", execution_observed: false,
  }] });
  await page.getByRole("button", { name: "Cancel this submission" }).click();
  assert.deepEqual((await message("cloud.fleet.cancel")).args, { fleet_id: fleet.id, device_id: "cloud-id" });
  await reply("cloud.fleet.cancel", { cancellation_requested: true, remote_job_cancellation_claimed: false });
  await reply("cloud.fleet.start", { fleet_id: fleet.id, targets: [{
    device_id: "cloud-id", state: "cancelled", remote_outcome: "unknown", execution_observed: false,
  }] });
  assert.match(await page.locator("#fleet-results").innerText(), /unknown/);
  checks.push("fleet UI sends explicit target options and exposes independent cancellation outcomes");

  await page.locator("#broker-host").fill("broker.invalid");
  await page.locator("#events-connect button[type=submit]").click();
  const events = await message("cloud.events.connect");
  assert.deepEqual(events.args, { host: "broker.invalid", port: 8883, tls: true,
    allow_plaintext: false, device_ids: ["cloud-id"], include_common_topics: false });
  await reply("cloud.events.connect", { broker_connected: true, connection_epoch: 1,
                                       session_authenticated_by_broker_ack: false });
  await message("cloud.events.poll");
  await page.locator("#events-close").click();
  await message("cloud.events.close");
  await reply("cloud.events.close", { connected: false });
  await reply("cloud.events.poll", { connected: true, connection_epoch: 1, events: [], telemetry: [] });
  assert.match(await page.locator("#events-output").innerText(), /"connected": false/);
  checks.push("event session is explicitly configured and late events cannot revive a closed session");

  await page.locator("#cloud-videos").click();
  assert.deepEqual((await message("cloud.videos")).args, { device_id: "cloud-id" });
  await reply("cloud.videos", { videos: [{
    job_id: "video-id", file_name: "fixture.mp4", reported_resolution: "1920x1080",
  }], limit: 100 });
  await page.locator("#download-destination").fill("/tmp/fixture.mp4");
  await page.locator("#videos button", { hasText: "Download" }).click();
  assert.deepEqual((await message("cloud.video_download")).args,
                   { job_id: "video-id", destination: "/tmp/fixture.mp4" });
  await reply("cloud.video_download", { bytes: 27 });
  assert.equal(await page.locator("#videos button.danger").innerText(), "Delete");
  checks.push("cloud selection and download use IDs and an explicit path without a signed URL");

  if (options["--screenshot"]) {
    mkdirSync(dirname(resolve(options["--screenshot"])), { recursive: true });
    await page.screenshot({ path: options["--screenshot"], fullPage: true });
  }
  await page.locator("#cloud-profile").click();
  await message("cloud.profile");
  await page.locator("#cloud-logout").click();
  await message("cloud.logout");
  await reply("cloud.logout", { authenticated: false, remote_token_revocation_claimed: false });
  await reply("cloud.profile", { nickname: "Prior account" });
  assert.equal(await page.locator("#devices tr").count(), 0);
  assert.equal(await page.locator("#videos tr").count(), 0);
  assert.match(await page.locator("#cloud-status").innerText(), /Signed out/);
  assert.equal(await page.locator("#cloud-profile-data").innerText(), "");
  checks.push("local sign-out clears account records and rejects a late prior-account response");

  const ids = await page.evaluate(() => window.bridgeMessages.map(item => item.id));
  assert.deepEqual(ids, Array.from({ length: ids.length }, (_, i) => i + 1));
  assert.equal(await page.locator("body").innerText().then(text => /synthetic-(password|pairing)-secret/.test(text)), false);
  assert.deepEqual(pageErrors, []);
  assert.deepEqual(externalRequests, []);
  checks.push("request IDs increase without reuse and the page makes no external web requests");
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  checks.push("page fits a narrow viewport without document-level horizontal scrolling");

  const receipt = {
    schema_version: 1, suite: "chromium_pages_ui_contract", passed: true,
    checks, check_count: checks.length, browser_version: browser.version(),
    ui_module: modulePath, ui_module_sha256: createHash("sha256").update(readFileSync(modulePath)).digest("hex"),
    actual_chromium: true, actual_orca_webview: false, bridge: "contract_double",
    native_sdk_executed: false, external_web_requests: externalRequests.length,
    physical_printer: false, vendor_backend: false,
  };
  if (options["--receipt"]) {
    mkdirSync(dirname(resolve(options["--receipt"])), { recursive: true });
    writeFileSync(options["--receipt"], JSON.stringify(receipt, null, 2) + "\n");
  }
  console.log(JSON.stringify(receipt));
} finally {
  await browser.close();
}

} catch (error) {
  const modulePath = options["--ui-module"] || resolve(dirname(fileURLToPath(import.meta.url)), "../flashforge_orca/pages_ui.py");
  let sourceHash = null;
  try { sourceHash = createHash("sha256").update(readFileSync(modulePath)).digest("hex"); } catch {}
  const receipt = {
    schema_version: 1, suite: "chromium_pages_ui_contract", passed: false,
    checks: progress.checks, check_count: progress.checks.length,
    browser_version: progress.browser_version, ui_module: modulePath, ui_module_sha256: sourceHash,
    error_type: error.name || "Error", error_message: String(error.message || error).slice(0, 1500),
    actual_chromium: progress.browser_version !== null, actual_orca_webview: false,
    bridge: "contract_double", native_sdk_executed: false,
    external_web_requests: progress.external_requests.length, physical_printer: false, vendor_backend: false,
  };
  if (options["--receipt"]) {
    mkdirSync(dirname(resolve(options["--receipt"])), { recursive: true });
    writeFileSync(options["--receipt"], JSON.stringify(receipt, null, 2) + "\n");
  }
  console.error(JSON.stringify(receipt));
  process.exitCode = 1;
} finally {
  if (activeBrowser) await activeBrowser.close().catch(() => {});
}
