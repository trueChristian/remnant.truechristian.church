import { expect, test } from '@playwright/test';
import fs from 'node:fs';

const routes = JSON.parse(fs.readFileSync('dist/routes.json', 'utf8')).articles.en;
const signatures = [
  'bab0c77b-3cb7-4792-9694-d823e3e93f0e-2.jpg',
  '00a4c32f-53ee-4b86-bb62-889009a9b020-2.jpg',
  'b90378a3-1fae-4535-b33f-ccc4edf514ea-3.jpg',
  '0d9615c5-58f3-4d75-b5d2-9cc2b51aa099-2.png',
];
const pathFor = filename => {
  const route = routes[filename.slice(0, 36)];
  return `/en/${route.category_slug}/${route.alias}/`;
};

test('original editor signatures stay centered above their printed names', async ({ page }) => {
  for (const filename of signatures) {
    await page.goto(pathFor(filename));
    const article = page.locator('.prose article');
    const signature = article.locator(`img[src$="${filename}"]`);
    await signature.evaluate(img => img.decode());
    await expect(signature.locator('..')).toHaveClass(/article-figure--standalone/);
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 960 });
      const layout = await signature.evaluate(img => {
        const box = img.getBoundingClientRect();
        const column = img.closest('article').getBoundingClientRect();
        const name = img.closest('figure').nextElementSibling;
        return { center: box.x + box.width / 2, expected: column.x + column.width / 2,
          width: box.width, natural: img.naturalWidth, bottom: box.bottom,
          name: name.textContent, top: name.getBoundingClientRect().top };
      });
      expect(layout.center).toBeCloseTo(layout.expected, 0);
      expect(layout.width).toBeLessThanOrEqual(layout.natural);
      expect(layout.name).toMatch(/Edward Martin|David Miller/);
      expect(layout.top).toBeGreaterThan(layout.bottom);
    }
  }
});

test('Winter 2025 ink shows the page behind it in light and dark modes without changing the photo', async ({ page }) => {
  await page.goto(pathFor(signatures[2]));
  const images = page.locator('.prose article img');
  await expect(images).toHaveCount(3);
  await expect(images.nth(1)).toHaveCSS('filter', 'none');
  // A contrasting sheet behind the figures distinguishes true transparency
  // from a scan that was only lightened or painted white.
  await page.addStyleTag({ content: '.prose figure { background: rgb(64, 140, 190) }' });
  for (const theme of ['light', 'dark']) {
    await page.evaluate(value => document.documentElement.dataset.theme = value, theme);
    for (const image of [images.first(), images.last()]) {
      const png = await image.screenshot();
      const result = await page.evaluate(async base64 => {
        const picture = new Image();
        picture.src = 'data:image/png;base64,' + base64;
        await picture.decode();
        const canvas = document.createElement('canvas');
        canvas.width = picture.width;
        canvas.height = picture.height;
        const context = canvas.getContext('2d');
        context.drawImage(picture, 0, 0);
        const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
        const dark = document.documentElement.dataset.theme === 'dark';
        let paper = 0, ink = 0;
        for (let i = 0; i < pixels.length; i += 4) {
          if (pixels[i] === 64 && pixels[i+1] === 140 && pixels[i+2] === 190) paper++;
          if (dark ? pixels[i] > 215 : pixels[i+2] < 40) ink++;
        }
        return { paper: paper * 4 / pixels.length, ink: ink * 4 / pixels.length };
      }, png.toString('base64'));
      expect(result.paper).toBeGreaterThan(.4);
      expect(result.ink).toBeGreaterThan(.005);
    }
  }
  await page.emulateMedia({ media: 'print' });
  await expect(images.last()).not.toHaveCSS('filter', /invert/);
});
