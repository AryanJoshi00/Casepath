// Takes the README screenshots. Start the app first: casepath app
import { chromium } from "@playwright/test";

const browser = await chromium.launch(process.platform === "win32" ? { channel: "msedge" } : {});
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
for (const name of ["map", "time", "silence", "warning", "cases"]) {
  await page.goto(`http://127.0.0.1:8200/#${name}`);
  await page.waitForTimeout(700);
  await page.screenshot({ path: `../docs/images/${name}.png` });
}
await browser.close();
