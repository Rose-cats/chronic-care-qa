// Usage: node scripts/capture.cjs <playwright package directory> <Edge/Chrome executable>
const { chromium } = require(process.argv[2]);
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const fs = require("node:fs");
const assert = require("node:assert/strict");

async function main() {
  fs.mkdirSync("results", { recursive: true });
  const server = spawn("python", ["-X", "utf8", "app.py", "--port", "0"]);
  let browser;
  try {
    const [chunk] = await Promise.race([
      once(server.stdout, "data"),
      once(server, "exit").then(([code]) => { throw Error(`app.py exited with ${code}`); }),
    ]);
    const url = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/)[0];
    browser = await chromium.launch({ executablePath: process.argv[3], headless: true });
    const page = await browser.newPage({ viewport: { width: 1440, height: 920 }, deviceScaleFactor: 1 });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(url);
    await page.locator(".metric strong").first().waitFor();
    for (const [index, id, filename] of [
      [0, "D02", "01-糖尿病指标"], [1, "D04", "02-药物不良反应"], [3, "L01", "03-LDL指标"],
    ]) {
      await page.locator(".examples button").nth(index).click();
      await page.locator("#answer a").filter({ hasText: `[${id}]` }).waitFor();
      await page.locator("#evidence details").first().locator("summary").click();
      assert.ok(await page.locator("#evidence .edge").count() > 0);
      await page.screenshot({ path: `results/${filename}.png`, fullPage: true });
    }
    await page.locator("#question").fill("二甲双胍每次吃几片？");
    await page.locator("#submit").click();
    await page.locator('#answer[data-status="clinical"]').waitFor();
    await page.screenshot({ path: "results/04-个体用药边界.png", fullPage: true });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
    console.log("Desktop browser checks passed: 4 screenshots, no JavaScript errors");
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
