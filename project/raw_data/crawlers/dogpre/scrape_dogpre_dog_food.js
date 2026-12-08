const fs = require('fs');
const path = require('path');

// Public pages only. No login, cart, checkout, search API, or account endpoints.
// Change these environment variables to resume another sitemap segment.
const START_INDEX = Number(process.env.START_INDEX || 1150);
const MAX_PRODUCTS = Number(process.env.MAX_PRODUCTS || 120);
const DELAY_MS = Number(process.env.DELAY_MS || 1100);
const RUN_DATE = process.env.RUN_DATE || '2026-10-28';
const OUT_DIR = path.join(__dirname, 'data');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function text(html) {
  return html.replace(/<br\s*\/?>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ')
    .trim();
}

function firstMatch(source, re) {
  const match = source.match(re);
  return match ? text(match[1]) : '';
}

function valueOf(label, composition) {
  const escaped = label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = composition.match(new RegExp(`${escaped}\\s*([0-9]+(?:\\.[0-9]+)?)\\s*%\\s*(이상|이하)?`));
  return match ? `${match[1]}${match[2] || ''}` : '';
}

function csvCell(value) {
  return `"${String(value ?? '').replace(/"/g, '""')}"`;
}

async function get(url) {
  const response = await fetch(url, {
    headers: {
      'User-Agent': 'Mozilla/5.0 (compatible; GoldenMeongTime-AcademicDataCollection/1.0; +public-product-pages-only)',
      'Accept-Language': 'ko-KR,ko;q=0.9'
    }
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.text();
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const sitemap = await get('https://dogpre.com/sitemap.xml');
  const urls = [...sitemap.matchAll(/<loc>(https:\/\/dogpre\.com\/product\/[^<]+)<\/loc>/g)]
    .map(match => match[1].replace(/&amp;/g, '&'));
  const selection = urls.slice(START_INDEX, START_INDEX + MAX_PRODUCTS);
  const rows = [];
  const errors = [];

  for (let i = 0; i < selection.length; i += 1) {
    const sourceUrl = selection[i];
    try {
      const html = await get(sourceUrl);
      const h2s = [...html.matchAll(/<h2[^>]*>([\s\S]*?)<\/h2>/gi)].map(match => text(match[1]));
      const productName = h2s.find(name => name && name !== '강아지대통령') || '';
      const composition = firstMatch(html, /<h5>\s*성분구성\s*<\/h5>\s*<p[^>]*>([\s\S]*?)<\/p>/i);
      const ingredients = firstMatch(html, /<h5>\s*원료구성\s*<\/h5>\s*<p[^>]*>([\s\S]*?)<\/p>/i);
      const isNutritionDisclosed = /조단백(?:질)?\s*\d/.test(composition);
      // The product-page template includes generic feeding/AAFCO text even for treats.
      // Restrict this initial dataset to kg-packaged dry staple food, then widen only
      // after a category field is available from the seller.
      const isKgPackaged = /\d+(?:\.\d+)?\s*kg/i.test(productName);
      const isExcludedProduct = /간식|영양제|껌|츄|양갱|크리미|스프|동결건조 간식|패드/i.test(productName);
      if (productName && isNutritionDisclosed && isKgPackaged && !isExcludedProduct) {
        rows.push({
          source_site: '강아지대통령',
          source_type: '판매 사이트',
          collection_scope: '공개 상품 페이지 중 제품명에 kg 중량이 표시된 건식 주식사료; 간식·영양제·껌 제외',
          product_name: productName,
          crude_protein_pct: valueOf('조단백질', composition) || valueOf('조단백', composition),
          crude_fat_pct: valueOf('조지방', composition),
          crude_fiber_pct: valueOf('조섬유', composition),
          crude_ash_pct: valueOf('조회분', composition),
          calcium_pct: valueOf('칼슘', composition),
          phosphorus_pct: valueOf('인', composition),
          moisture_pct: valueOf('수분', composition),
          nutrition_label_raw: composition,
          ingredients: ingredients,
          source_url: sourceUrl,
          collected_at: RUN_DATE
        });
      }
    } catch (error) {
      errors.push({ source_url: sourceUrl, error: error.message });
    }
    process.stdout.write(`checked ${START_INDEX + i + 1}/${urls.length}; kept ${rows.length}\n`);
    if (i < selection.length - 1) await sleep(DELAY_MS);
  }

  const headers = ['source_site','source_type','collection_scope','product_name','crude_protein_pct','crude_fat_pct','crude_fiber_pct','crude_ash_pct','calcium_pct','phosphorus_pct','moisture_pct','nutrition_label_raw','ingredients','source_url','collected_at'];
  const output = [headers.join(','), ...rows.map(row => headers.map(header => csvCell(row[header])).join(','))].join('\n');
  const file = path.join(OUT_DIR, `dogpre_dog_food_nutrition_${RUN_DATE}_idx${START_INDEX}-${START_INDEX + selection.length - 1}.csv`);
  fs.writeFileSync(file, '\uFEFF' + output, 'utf8');
  fs.writeFileSync(file.replace(/\.csv$/, '_errors.json'), JSON.stringify(errors, null, 2), 'utf8');
  console.log(JSON.stringify({ file, sitemap_products: urls.length, checked: selection.length, kept: rows.length, errors: errors.length }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
