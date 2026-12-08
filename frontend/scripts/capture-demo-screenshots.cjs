const fs = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require("playwright");

const frontendUrl = (
  process.env.ASTROGUARD_FRONTEND_URL || "http://127.0.0.1:3000"
).replace(/\/+$/, "");
const apiBaseUrl = (
  process.env.ASTROGUARD_SPACE_API_BASE_URL ||
  "http://127.0.0.1:8000/api/v1/space"
).replace(/\/+$/, "");
const outputDirectory = path.resolve(
  __dirname,
  "../../docs/demo-screenshots",
);

async function getApiJson(route) {
  const response = await fetch(`${apiBaseUrl}${route}`, {
    signal: AbortSignal.timeout(60000),
  });
  if (!response.ok) {
    throw new Error(`${route} returned HTTP ${response.status}`);
  }
  return response.json();
}

async function capturePage(browser, route, filename, capturedAt, prepare) {
  const page = await browser.newPage({
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
  });
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error" || message.type() === "warning") {
      errors.push(`${message.type()}: ${message.text()}`);
    }
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));

  try {
    const response = await page.goto(`${frontendUrl}${route}`, {
      waitUntil: "domcontentloaded",
      timeout: 60000,
    });
    if (!response || response.status() !== 200) {
      throw new Error(
        `${route} returned ${response ? response.status() : "no response"}`,
      );
    }

    await prepare(page);
    await page.evaluate((label) => {
      const badge = document.createElement("div");
      badge.textContent = label;
      badge.setAttribute("aria-hidden", "true");
      badge.style.cssText =
        "position:fixed;top:8px;right:8px;z-index:2147483647;" +
        "padding:6px 9px;border:1px solid #2bbce1;border-radius:4px;" +
        "background:rgba(8,18,30,.96);color:#e5f7ff;" +
        "font:600 10px/1.3 sans-serif;letter-spacing:.08em;" +
        "pointer-events:none";
      document.body.appendChild(badge);
    }, `ARCHIVED FALLBACK · ${capturedAt}`);
    if (errors.length) {
      throw new Error(`${route} browser diagnostics: ${errors.join(" | ")}`);
    }

    await page.screenshot({
      path: path.join(outputDirectory, filename),
      fullPage: true,
    });
  } finally {
    await page.close();
  }
}

async function main() {
  const [catalog, state, groundTrack, weather] = await Promise.all([
    getApiJson("/tracking/catalog?limit=100"),
    getApiJson("/tracking/25544/state"),
    getApiJson(
      "/tracking/25544/ground-track?duration_minutes=90&step_seconds=60",
    ),
    getApiJson("/weather/summary"),
  ]);

  if (!Array.isArray(catalog.items) || catalog.items.length === 0) {
    throw new Error("The live tracking catalogue returned no records.");
  }
  if (!catalog.items.some((item) => item.norad_id === 25544)) {
    throw new Error("The live tracking catalogue did not include the ISS.");
  }
  if (state.norad_id !== 25544 || state.sgp4_error !== 0) {
    throw new Error("The ISS state response did not pass SGP4 propagation.");
  }
  if (!Array.isArray(groundTrack.points) || groundTrack.points.length < 2) {
    throw new Error("The ISS ground-track response contained too few points.");
  }
  if (!weather.observations?.kp || !Number.isFinite(weather.observations.kp.value)) {
    throw new Error("NOAA did not return a numeric Kp observation.");
  }
  if (!String(weather.source || "").toLowerCase().includes("noaa")) {
    throw new Error("The weather response did not identify NOAA as its source.");
  }
  const newestAlert = (weather.products?.alerts?.records || [])
    .filter(
      (record) =>
        typeof record.issue_datetime === "string" &&
        Number.isFinite(Date.parse(record.issue_datetime)),
    )
    .sort(
      (left, right) =>
        Date.parse(right.issue_datetime) - Date.parse(left.issue_datetime),
    )[0];

  await fs.mkdir(outputDirectory, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const captureTime = new Date();
  const capturedAt = `${captureTime.toISOString().slice(0, 16).replace("T", " ")} UTC`;
  try {
    await capturePage(
      browser,
      "/",
      "mission-control.png",
      capturedAt,
      async (page) => {
        await page.getByText("DEMO DATA", { exact: true }).first().waitFor({
          state: "visible",
          timeout: 60000,
        });
      },
    );

    await capturePage(
      browser,
      "/space/orbit",
      "orbit-iss.png",
      capturedAt,
      async (page) => {
        await page.getByText("Catalogue connected", { exact: true }).waitFor({
          state: "visible",
          timeout: 60000,
        });
        await page.getByLabel("NORAD ID").fill("25544");
        await page.getByRole("button", { name: "Load ground track" }).click();
        await page.getByText("Track loaded", { exact: true }).waitFor({
          state: "visible",
          timeout: 60000,
        });
      },
    );

    await capturePage(
      browser,
      "/space/weather",
      "space-weather-noaa.png",
      capturedAt,
      async (page) => {
        await page.getByRole("heading", { name: "Planetary activity" }).waitFor({
          state: "visible",
          timeout: 60000,
        });
        if (weather.status === "partial") {
          await page
            .getByText("Some NOAA feeds are unavailable", { exact: false })
            .waitFor({ state: "visible", timeout: 15000 });
        }
        if (newestAlert) {
          const firstAlertText = await page
            .locator("article")
            .filter({ hasText: "NOAA message" })
            .first()
            .innerText();
          const expectedTimestamp = await page.evaluate((value) => {
            return new Date(value).toLocaleString(undefined, {
              dateStyle: "medium",
              timeStyle: "medium",
            });
          }, newestAlert.issue_datetime);
          if (!firstAlertText.includes(expectedTimestamp)) {
            throw new Error(
              "The weather page did not place the newest returned NOAA alert first.",
            );
          }
        }
      },
    );
  } finally {
    await browser.close();
  }

  const manifest = {
    captured_at: captureTime.toISOString(),
    frontend_url: frontendUrl,
    celestrak_tracking: {
      catalogue_records_in_response: catalog.items.length,
      catalogue_source: catalog.items[0].source,
      norad_id: 25544,
      ground_track_points: groundTrack.points.length,
    },
    noaa_space_weather: {
      status: weather.status,
      source: weather.source,
      kp_value: weather.observations.kp.value,
      kp_observation_time: weather.observations.kp.time_tag,
      unavailable_feeds: Object.keys(weather.errors || {}),
    },
    screenshots: [
      "mission-control.png",
      "orbit-iss.png",
      "space-weather-noaa.png",
    ],
    note: "Archived fallback captures. They do not represent current live data.",
  };
  await fs.writeFile(
    path.join(outputDirectory, "capture-manifest.json"),
    `${JSON.stringify(manifest, null, 2)}\n`,
    "utf8",
  );
  console.log(
    `Demo screenshots saved to ${outputDirectory}\n${JSON.stringify(manifest, null, 2)}`,
  );
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
