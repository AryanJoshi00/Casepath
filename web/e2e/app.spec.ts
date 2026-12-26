import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("the map explains the chosen status", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("combobox").selectOption("Documents missing");
  await expect(page.getByRole("rowheader", { name: "Documents being checked", exact: true })).toBeVisible();
});

test("a shorter limit never makes loans slower", async ({ page }) => {
  await page.goto("/#time");
  const answer = page.locator(".answer");
  await expect(answer).toContainText("Median");
  const first = await answer.innerText();
  await page.getByRole("slider").fill("0.5");
  await expect(answer).not.toHaveText(first, { useInnerText: true });
  const [before, after] = (await answer.locator("dd").first().innerText()).match(/[\d.]+/g)!.map(Number);
  expect(after!).toBeLessThan(before!);
});

test("the silence chart can be read by keyboard", async ({ page }) => {
  await page.goto("/#silence");
  await page.getByRole("slider").focus();
  await page.keyboard.press("End");
  await expect(page.getByText(/^Day 40:/)).toBeVisible();
});

test("an application opens, and an unknown one says so", async ({ page }) => {
  await page.goto("/#cases");
  await page.getByRole("button", { name: "Cancelled" }).click();
  await expect(page.getByRole("heading", { name: /^Cancelled after/ })).toBeVisible();
  await page.getByLabel("Application number").fill("nope");
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.getByRole("alert")).toHaveText("No application has that number.");
});

test("the invented log is labelled", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("This is an invented log")).toBeVisible();
});

for (const width of [1280, 375]) {
  for (const name of ["map", "time", "silence", "warning", "cases"]) {
    test(`${name} has no accessibility problems or sideways scrolling at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto(`/#${name}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    });
  }
}
