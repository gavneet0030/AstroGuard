const { chromium } = require("playwright");

const frontendUrl = process.env.ASTROGUARD_FRONTEND_URL || "http://127.0.0.1:3000";

async function verifyRoute(browser, route, viewport) {
  const page = await browser.newPage({ viewport });
  const seriousErrors = [];

  page.on("console", (message) => {
    if (message.type() === "error" || message.type() === "warning") {
      seriousErrors.push(`${message.type()}: ${message.text()}`);
    }
  });
  page.on("pageerror", (error) => seriousErrors.push(`pageerror: ${error.message}`));

  const response = await page.goto(`${frontendUrl}${route}`, {
    waitUntil: "domcontentloaded",
    timeout: 30000,
  });
  if (!response || response.status() !== 200) {
    throw new Error(`${route} returned ${response ? response.status() : "no response"}`);
  }

  await page.waitForTimeout(500);
  if (seriousErrors.length) {
    throw new Error(`${route} browser diagnostics: ${seriousErrors.join(" | ")}`);
  }

  await page.close();
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const routes = [
      "/",
      "/telemetry",
      "/anomalies",
      "/investigations",
      "/models",
      "/login",
      "/settings",
      "/space",
      "/space/orbit",
      "/space/weather",
    ];
    for (const route of routes) {
      await verifyRoute(browser, route, { width: 1440, height: 900 });
      await verifyRoute(browser, route, { width: 390, height: 844 });
    }
  } finally {
    await browser.close();
  }
  console.log("Browser acceptance passed: 20 desktop/mobile route checks.");
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
