const { chromium }=require('playwright-core');
const assert=require('node:assert/strict');
const base=process.argv[2];
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN || '/usr/bin/google-chrome'});
 try {
  const page=await browser.newPage();
  page.setDefaultTimeout(4500);
  await page.goto(base,{waitUntil:'networkidle'});
  await page.waitForSelector('#reference-summary');
  const select=id=>page.locator('[data-offer-id="'+id+'"]').click();
  let unblock, signal;
  const gate=new Promise(resolve=>unblock=resolve);
  const started=new Promise(resolve=>signal=resolve);
  await page.route('**/compare/b1',async route=>{
   const original=await route.fetch(); signal(); await gate;
   await route.fulfill({response:original});
  });
  await select('b1');await started;
  await select('c1');
  await page.waitForFunction(()=>document.querySelector('#reference-summary').innerText.includes('Cedar'));
  unblock();await page.waitForLoadState('networkidle');await page.waitForTimeout(300);
  const ref=await page.locator('#reference-summary').innerText();
  console.log('Selected c1, displayed',ref.split('\n').slice(0,2));
  assert(ref.includes('Cedar'));
  await page.unroute('**/compare/b1');
  await select('a1');
  await page.waitForFunction(()=>document.querySelector('#reference-summary').innerText.includes('Atlas'));
  let release, notify;
  const askGate=new Promise(resolve=>release=resolve);
  const asking=new Promise(resolve=>notify=resolve);
  await page.route('**/ask',async r=>{const original=await r.fetch();notify();await askGate;await r.fulfill({response:original})});
  await page.locator('#question').fill("Comparer a1 et b1");
  await page.locator('#question-form button[type=submit]').click();
  await asking;
  await select('c1'); release();
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(300);
  assert(await page.locator('#answer-panel').isHidden());
  console.log('Late answer discarded');
 } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
