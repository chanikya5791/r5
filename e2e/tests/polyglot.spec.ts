import { expect, test } from '@playwright/test';

test('REQ-101 previews two SKUs and the saved notification channels', async ({ page, request }) => {
  const customer = `browser-${Date.now()}`;
  const profile = `http://127.0.0.1:18106/profiles/${customer}`;
  expect((await request.put(profile, { data: { channels: ['email', 'sms'] } })).status()).toBe(200);
  try {
    await page.goto(process.env.POLYGLOT_UI_URL ?? 'http://127.0.0.1:18101');
    await page.getByLabel('Customer').fill(customer);
    await page.getByRole('button', { name: 'Preview fulfillment' }).click();
    await expect(page.getByRole('status')).toHaveText('Notifications: email, sms');
    await expect(page.getByRole('list', { name: 'Availability' }).getByRole('listitem')).toHaveCount(2);
  } finally {
    expect((await request.delete(profile)).status()).toBe(204);
  }
});
