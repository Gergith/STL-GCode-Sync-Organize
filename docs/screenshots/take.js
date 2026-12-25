// Takes the README pictures from demo data. See docs/development.md.
// node docs/screenshots/take.js APP_URL VERSION "OctoPrint versions"
const { chromium } = require("playwright");
const path = require("path");
const [url, version, octo] = process.argv.slice(2);
const out = path.join(__dirname, "..", "images");
const fs = require("fs");

(async () => {
  const browser = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({ viewport: { width: 1180, height: 680 }, deviceScaleFactor: 1.5 });
  const shot = async name => {
    await page.evaluate(text => {
      document.getElementById("shot-bar")?.remove();
      const bar = Object.assign(document.createElement("div"), { id: "shot-bar", textContent: text });
      bar.style.cssText = "background:#263238;color:#fff;padding:8px 20px;font:600 14px system-ui";
      document.body.prepend(bar);
    }, `STL & G-code ${version} · ${octo}`);
    await page.screenshot({ path: path.join(out, name + ".png") });
  };
  await page.goto(url);
  await page.waitForFunction(() => document.querySelectorAll("#models .pic img").length >= 4
    && !document.querySelector("#models .wait") && document.querySelectorAll("#models .on").length === 2, null, { timeout: 45000 });
  await shot("models");
  await page.click("#tab-inbox");
  await shot("inbox");
  fs.writeFileSync(path.join(out, "version.txt"), version + "\n");
  await browser.close();
})();
