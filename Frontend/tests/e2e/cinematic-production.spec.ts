import { expect, test } from "@playwright/test";

const story =
  "At dawn, a signal keeper discovers the final beacon is failing. " +
  "She crosses the abandoned station with its worn ignition key while a storm " +
  "closes over the valley. At the tower she must choose between escaping safely " +
  "and relighting the beacon for strangers. She turns the key, the light returns, " +
  "and the storm reveals a path home.";

test("creates, approves, renders, and completes a cinematic short", async ({
  page,
}) => {
  await page.goto("/production");

  const newProductionHeading = page.getByRole("heading", {
    name: "Begin with the story. Direct the decisions.",
  });
  const newProductionButton = page.getByRole("button", {
    name: "New production",
  });
  await expect(newProductionHeading.or(newProductionButton)).toBeVisible();
  if (await newProductionButton.isVisible()) {
    await newProductionButton.click();
  }
  await expect(newProductionHeading).toBeVisible();

  await page.getByLabel("Working title").fill("The Last Signal");
  await page.getByLabel("Story idea").fill(story);
  await page.getByLabel("Genre").fill("grounded science-fiction drama");
  await page.getByLabel("Runtime").selectOption("30");
  await page.getByRole("button", { name: "Start production" }).click();

  await expect(page.getByText("Creative contract")).toBeVisible();
  await expect(page.getByRole("heading", { name: "The Last Signal" }).first()).toBeVisible();

  await page.getByRole("button", { name: "Approve brief" }).click();
  await expect(page.getByText("Timed screenplay")).toBeVisible();

  await page.getByRole("button", { name: "Approve script" }).click();
  await expect(
    page.getByRole("heading", { name: "Characters", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Locations", exact: true }),
  ).toBeVisible();
  const characterReference = page.getByRole("img", {
    name: "The Protagonist production reference",
  });
  await expect(characterReference).toBeVisible();
  await expect
    .poll(() =>
      characterReference.evaluate(
        (image: HTMLImageElement) => image.complete && image.naturalWidth > 0,
      ),
    )
    .toBe(true);

  await page.getByRole("button", { name: "Approve cast & world" }).click();
  await expect(
    page.getByRole("heading", { name: "Voices", exact: true }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Approve voices" }).click();
  await expect(
    page.getByRole("heading", { name: "Storyboard & continuity" }),
  ).toBeVisible();
  await expect(page.getByText("Shot 01")).toBeVisible();

  await page
    .getByRole("button", { name: "Approve storyboard & generate" })
    .click();
  await expect(page.getByText("Final-cut review")).toBeVisible({
    timeout: 30_000,
  });
  await expect(page.getByLabel("The Last Signal cinematic master")).toBeVisible();
  await expect(page.getByRole("link", { name: "Download review master" })).toBeVisible();

  await page.getByRole("button", { name: "Approve final cut" }).click();
  await expect(page.getByText("Production locked")).toBeVisible();
  await expect(page.getByText("Delivered")).toBeVisible();
});

test("autopilot makes the full film from one story submission", async ({
  page,
}) => {
  await page.goto("/production");
  const newProductionHeading = page.getByRole("heading", {
    name: "Begin with the story. Direct the decisions.",
  });
  const newProductionButton = page.getByRole("button", {
    name: "New production",
  });
  await expect(newProductionHeading.or(newProductionButton)).toBeVisible();
  if (await newProductionButton.isVisible()) {
    await newProductionButton.click();
  }
  await expect(newProductionHeading).toBeVisible();

  await page.getByLabel("Working title").fill("The Last Signal — Autopilot");
  await page.getByLabel("Story idea").fill(story);
  await page.getByLabel("Runtime").selectOption("30");
  await page.getByLabel("Direction").selectOption("autopilot");
  await page.getByRole("button", { name: "Start production" }).click();

  await expect(page.getByText("Production locked")).toBeVisible({
    timeout: 30_000,
  });
  await expect(
    page.getByLabel("The Last Signal — Autopilot cinematic master"),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Download review master" }),
  ).toBeVisible();
  await expect(page.getByText("Delivered")).toBeVisible();
});
