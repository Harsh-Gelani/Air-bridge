import asyncio
import re
import random
import pandas as pd
from playwright.async_api import async_playwright
from playwright_stealth.stealth import Stealth

async def orchestrator():
    print("=" * 60)
    print("  STEP 1: Holiday Wholesale Supplier Scraper")
    print("=" * 60)
    
    # Ask user how many products to scrape
    try:
        max_products = int(input("How many supplier products do you want to scrape? "))
    except ValueError:
        print("Invalid input. Defaulting to 10 products.")
        max_products = 10
    
    print(f"Will process up to {max_products} products.")
    print("Initializing Stealth Playwright Browser...")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=['--disable-blink-features=AutomationControlled']
        )
        
        user_agent = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/123.0.0.0 Safari/537.36"
        )
        
        context = await browser.new_context(
            user_agent=user_agent,
            viewport={"width": 1920, "height": 1080},
            extra_http_headers={
                "Accept-Language": "en-US,en;q=0.9",
                "Sec-Ch-Ua": '"Google Chrome";v="123", "Not:A-Brand";v="8", "Chromium";v="123"',
                "Sec-Ch-Ua-Mobile": "?0",
                "Sec-Ch-Ua-Platform": '"Windows"',
                "Upgrade-Insecure-Requests": "1"
            }
        )
        
        page = await context.new_page()
        
        # Apply stealth evasion
        stealth = Stealth()
        await stealth.apply_stealth_async(page)
        
        # Warm up the Vue.js SPA by visiting homepage first
        print("Warming up the supplier site (navigating to homepage first)...")
        await page.goto("https://holidaywholesale.in/", timeout=120000, wait_until='domcontentloaded')
        await asyncio.sleep(8)
        
        supplier_url = "https://holidaywholesale.in/view-more/products/trending/Trending"
        print(f"Now navigating to {supplier_url}...")
        await page.goto(supplier_url, timeout=120000, wait_until='domcontentloaded')
        
        print("Waiting for product grid to render...")
        await asyncio.sleep(10)
        
        # If "No Data", try clicking "Trending" sidebar link
        try:
            no_data = page.locator('text=No Data')
            if await no_data.is_visible(timeout=3000):
                print("Page shows 'No Data'. Clicking 'Trending' sidebar link to force reload...")
                trending_link = page.locator('text=Trending').first
                await trending_link.click()
                await asyncio.sleep(8)
        except Exception:
            pass
        
        # Handle "Load More" — only if not enough products visible
        visible_count = await page.locator('a.title').count()
        if visible_count == 0:
            visible_count = await page.locator("xpath=//html/body/div/div[3]/section[2]/div/div/div[2]/div[2]/div").count()
        
        print(f"Currently {visible_count} products visible on page.")
        
        load_more_clicks = 0
        if visible_count < max_products:
            while True:
                try:
                    load_more_btn = page.locator('button:has-text("Load More"), button.custom-btn').first
                    
                    if await load_more_btn.is_visible(timeout=5000):
                        print(f"Clicking 'Load More' (click #{load_more_clicks + 1})...")
                        await load_more_btn.click()
                        load_more_clicks += 1
                        
                        wait_time = random.uniform(6.0, 10.0)
                        await asyncio.sleep(wait_time)
                        
                        visible_count = await page.locator('a.title').count()
                        if visible_count == 0:
                            visible_count = await page.locator("xpath=//html/body/div/div[3]/section[2]/div/div/div[2]/div[2]/div").count()
                        print(f"  Now {visible_count} products visible.")
                        
                        if visible_count >= max_products:
                            print(f"Have enough products ({visible_count} >= {max_products}). Stopping 'Load More'.")
                            break
                    else:
                        print(f"No more 'Load More' button after {load_more_clicks} clicks. Fully loaded!")
                        break
                except Exception:
                    print(f"Finished loading pages after {load_more_clicks} clicks.")
                    break
        else:
            print(f"First page already has {visible_count} products (need {max_products}). Skipping 'Load More'.")
                
        # Extract product data
        print("Extracting supplier products...")
        
        card_xpath = '//html/body/div/div[3]/section[2]/div/div/div[2]/div[2]/div'
        supplier_cards = page.locator(f"xpath={card_xpath}")
        count = await supplier_cards.count()
        
        if count == 0:
            print("XPath didn't match. Trying observed CSS card structure...")
            supplier_cards = page.locator('section .row .col-xl-3, section .row .col-lg-3, section .row .col-md-4, section .row .col-6')
            count = await supplier_cards.count()
            
        if count == 0:
            print("Still 0 cards. Trying broader text-based approach...")
            name_elements = page.locator('a.title')
            count = await name_elements.count()
            
            if count > 0:
                print(f"Found {count} product names via 'a.title' selector.")
                supplier_products = []
                for i in range(count):
                    try:
                        name_el = name_elements.nth(i)
                        supplier_name = (await name_el.inner_text()).strip()
                        
                        parent_card = name_el.locator('xpath=ancestor::div[contains(@class,"col")]').first
                        if await parent_card.count() == 0:
                            parent_card = name_el.locator('xpath=../..')
                        
                        card_text = await parent_card.inner_text()
                        price_match = re.search(r'₹\s*([0-9,.]+)', card_text)
                        if price_match:
                            price_str = price_match.group(1).replace(',', '').split('.')[0]
                            original_price = int(price_str) if price_str else 0
                        else:
                            original_price = 0
                        
                        if original_price > 0 and supplier_name:
                            supplier_products.append({
                                'supplier_name': supplier_name,
                                'original_price': original_price
                            })
                    except Exception:
                        continue
            else:
                print("Falling back to full-page text extraction...")
                supplier_products = []
                page_text = await page.inner_text('body')
                product_blocks = re.findall(r'([A-Z][A-Z\s&\d]+?)\s*₹\s*([0-9,.]+)', page_text)
                for name, price_str in product_blocks:
                    name = name.strip()
                    price_clean = price_str.replace(',', '').split('.')[0]
                    original_price = int(price_clean) if price_clean else 0
                    if original_price > 0 and len(name) > 3:
                        supplier_products.append({
                            'supplier_name': name,
                            'original_price': original_price
                        })
        else:
            print(f"Found {count} product cards.")
            supplier_products = []
            for i in range(count):
                card = supplier_cards.nth(i)
                try:
                    name_elem = card.locator('xpath=./div/div[2]/a').first
                    if await name_elem.count() == 0:
                        name_elem = card.locator('a.title, a').first
                    
                    supplier_name = await name_elem.inner_text()
                    
                    price_elem = card.locator('xpath=./div/div[2]/p[2]/span').first
                    if await price_elem.count() == 0:
                        card_text = await card.inner_text()
                        price_match = re.search(r'₹\s*([0-9,.]+)', card_text)
                        price_text = price_match.group(1) if price_match else "0"
                    else:
                        price_text = await price_elem.inner_text()
                    
                    price_clean = re.sub(r'[^0-9]', '', price_text.split('.')[0])
                    original_price = int(price_clean) if price_clean else 0
                    
                    if original_price > 0 and supplier_name:
                        supplier_products.append({
                            'supplier_name': supplier_name.strip(),
                            'original_price': original_price
                        })
                except Exception:
                    continue
                
        print(f"\nSuccessfully extracted {len(supplier_products)} supplier products.")
        
        if not supplier_products:
            print("No supplier products extracted! Shutting down.")
            await context.close()
            await browser.close()
            return
        
        # Trim to user-requested product count
        if len(supplier_products) > max_products:
            supplier_products = supplier_products[:max_products]
            print(f"Trimmed to {max_products} products as requested.")
        
        # Save to CSV for the next scripts in the pipeline
        df = pd.DataFrame(supplier_products)
        df.to_csv("supplier_products.csv", index=False)
        print(f"\nSaved {len(supplier_products)} products to supplier_products.csv")
        
        # Print preview
        print("\n--- Supplier Products Preview ---")
        for i, item in enumerate(supplier_products[:5]):
            print(f"  {i+1}. {item['supplier_name']} | ₹{item['original_price']}")
        if len(supplier_products) > 5:
            print(f"  ... and {len(supplier_products) - 5} more.")
        
        print("\nClosing browser...")
        await context.close()
        await browser.close()
        
    print("\n" + "=" * 60)
    print("  STEP 1 COMPLETE!")
    print("  Next: Run scraper.py to search these on Flipkart")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(orchestrator())
