import { expect, test } from '@playwright/test';
import { addToCartBySearch, loginInBrowser, newCustomer, newProduct } from './helpers';

test('previews the live quote and reads the placed order across services', async ({ page, request }) => {
  const product = await newProduct(request, { stock: 6, priceCents: 1715 });
  const customer = await newCustomer(request);
  await loginInBrowser(page, customer);
  await addToCartBySearch(page, product);
  await page.getByTestId('nav-cart').click();

  const quoteResponse = page.waitForResponse((r) => r.url().endsWith('/orders/quote') && r.request().method() === 'POST');
  await page.getByTestId('preview-checkout').click();
  expect((await quoteResponse).ok()).toBe(true);
  await expect(page.getByTestId('checkout-quote')).toContainText('E2E Customer: $17.15');
  await expect(page.getByTestId('cart-line')).toHaveCount(1);

  await page.getByRole('button', { name: 'Place order' }).click();
  await expect(page.getByTestId('order-status')).toHaveText('PROCESSED');
  const contextResponse = page.waitForResponse((r) => r.url().endsWith('/context') && r.request().method() === 'GET');
  await page.getByTestId('load-order-context').click();
  expect((await contextResponse).ok()).toBe(true);
  await expect(page.getByTestId('order-context')).toContainText('E2E Customer: 5 in stock');
});

test('shows stale stock on preview without placing an order', async ({ page, request }) => {
  const product = await newProduct(request, { stock: 1 });
  const customer = await newCustomer(request);
  await loginInBrowser(page, customer);
  await addToCartBySearch(page, product);
  const updated = await request.patch(`/api/catalog/products/${product.id}`, {
    headers: { authorization: `Bearer ${product.adminToken}` }, data: { stock: 0 },
  });
  expect(updated.ok()).toBe(true);
  await page.getByTestId('nav-cart').click();

  const quoteResponse = page.waitForResponse((r) => r.url().endsWith('/orders/quote') && r.request().method() === 'POST');
  await page.getByTestId('preview-checkout').click();
  expect((await quoteResponse).status()).toBe(409);
  await expect(page.getByRole('alert')).toContainText('Not enough stock');
  await expect(page.getByTestId('cart-line')).toHaveCount(1);
  const orders = await request.get('/api/orders/orders', { headers: { authorization: `Bearer ${customer.token}` } });
  expect(orders.ok()).toBe(true);
  expect((await orders.json()).total).toBe(0);
});

test('checks fulfillment for multiple items using current stock and delivery preferences', async ({ page, request }) => {
  const first = await newProduct(request, { stock: 5 });
  const second = await newProduct(request, { stock: 3 });
  const customer = await newCustomer(request);
  const headers = { authorization: `Bearer ${customer.token}` };
  const preferences = '/api/users/users/me/delivery-preferences';
  expect((await request.put(preferences, { headers, data: { channels: ['email'], instructions: '' } })).ok()).toBe(true);
  try {
    await loginInBrowser(page, customer);
    await addToCartBySearch(page, first);
    await addToCartBySearch(page, second);
    await page.getByTestId('nav-cart').click();
    await page.getByRole('button', { name: 'Check fulfillment' }).click();
    const preview = page.getByRole('region', { name: 'Fulfillment preview' });
    await expect(preview).toContainText('All items available');
    await expect(preview).toContainText('Notification channels: email');
    await expect(preview.getByRole('listitem')).toHaveCount(2);
  } finally {
    expect((await request.delete(preferences, { headers })).status()).toBe(204);
  }
});
