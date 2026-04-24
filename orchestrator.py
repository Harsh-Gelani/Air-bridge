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
        # Check if stdin is a TTY to avoid hanging in non-interactive environments
        import sys
        if sys.stdin.isatty():
            max_products_input = input("How many supplier products do you want to scrape? (Default 10): ")
            max_products = int(max_products_input) if max_products_input.strip() else 10
        else:
            max_products = 10
    except (ValueError, EOFError):
        print("Invalid or missing input. Defaulting to 10 products.")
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
            viewport={"width": 1920, "height": 1080}
        )
        
        page = await context.new_page()
        
        # Apply stealth evasion
        stealth = Stealth()
        await stealth.apply_stealth_async(page)
        
        # Warm up the Vue.js SPA by visiting homepage first
        print("Warming up the supplier site...")
        try:
            await page.goto("https://holidaywholesale.in/category/all-products", timeout=60000, wait_until='domcontentloaded')
            await asyncio.sleep(5)
            
            supplier_url = "https://holidaywholesale.in/view-more/products/trending/Trending"
            print(f"Navigating to Trending products: {supplier_url}")
            await page.goto(supplier_url, timeout=60000, wait_until='domcontentloaded')
            
            # Wait for content to load
            await asyncio.sleep(10)
        except Exception as e:
            print(f"Initial navigation failed: {e}. Retrying Trending URL directly...")
            await page.goto("https://holidaywholesale.in/view-more/products/trending/Trending", timeout=60000)
            await asyncio.sleep(10)

        # Handle "No Data" or empty state
        if await page.locator('text=No Data').is_visible():
            print("Page shows 'No Data'. Clicking 'Trending' link to force reload...")
            await page.locator('text=Trending').first.click()
            await asyncio.sleep(8)
        
        # Load enough products
        load_more_clicks = 0
        while True:
            # Flexible selectors for product items
            items = page.locator('a.title, .product-card, .card-body')
            visible_count = await items.count()
            
            if visible_count >= max_products:
                print(f"Reached target product count: {visible_count}")
                break
                
            load_more_btn = page.locator('button:has-text("Load More"), button.custom-btn, .load-more-btn').first
            if await load_more_btn.is_visible(timeout=5000):
                print(f"Clicking 'Load More' (Currently {visible_count} items)...")
                await load_more_btn.click()
                load_more_clicks += 1
                await asyncio.sleep(random.uniform(5, 8))
            else:
                print("No more 'Load More' button found.")
                break

        # Extraction logic
        print("Extracting supplier product details...")
        supplier_products = []
        
        # Try to find all cards first
        cards = page.locator('.col-xl-3, .col-lg-3, .col-md-4, .col-6, .product-item')
        card_count = await cards.count()
        
        if card_count > 0:
            print(f"Found {card_count} potential product cards.")
            for i in range(card_count):
                card = cards.nth(i)
                try:
                    # Get title from a.title or similar
                    name_el = card.locator('a.title, h5, .product-name').first
                    if await name_el.count() == 0: continue
                    name = (await name_el.inner_text()).strip()
                    
                    # Get price - Priority to user's XPath structure (relative)
                    # User's XPath: /html/body/div/div[3]/section[2]/div/div[1]/div[2]/div[2]/div[2]/span
                    # This often maps to the third or fourth span in the details section
                    price_el = card.locator('span.price, .price-new, .amount, span:text-matches("₹")').first
                    if await price_el.count() > 0:
                        price_text = await price_el.inner_text()
                    else:
                        price_text = await card.inner_text()
                    
                    price_match = re.search(r'₹\s*([0-9,.]+)', price_text)
                    if price_match:
                        price_val = int(float(price_match.group(1).replace(',', '')))
                    else:
                        continue
                        
                    if name and price_val > 0:
                        supplier_products.append({
                            'supplier_name': name,
                            'original_price': price_val
                        })
                except:
                    continue
        
        # Fallback if card-based extraction failed
        if not supplier_products:
            print("Card extraction failed. Falling back to element-based extraction...")
            names = page.locator('a.title')
            for i in range(await names.count()):
                try:
                    name = (await names.nth(i).inner_text()).strip()
                    # Price is usually in a sibling or parent of the name
                    # We'll use a broader search in the parent container
                    container = names.nth(i).locator('xpath=./ancestor::div[contains(@class, "card") or contains(@class, "product")]').first
                    if await container.count() == 0:
                        container = names.nth(i).locator('xpath=../..')
                    
                    price_text = await container.inner_text()
                    price_match = re.search(r'₹\s*([0-9,.]+)', price_text)
                    if price_match:
                        price_val = int(price_match.group(1).replace(',', '').split('.')[0])
                        supplier_products.append({'supplier_name': name, 'original_price': price_val})
                except:
                    continue

        # Final cleanup and save
        valid_products = []
        for p in supplier_products:
            name = p.get('supplier_name', '').strip()
            if name and len(name) > 2: # Ensure name is not empty and has reasonable length
                valid_products.append(p)
        
        # Deduplicate by name
        unique_products = {p['supplier_name']: p for p in valid_products}.values()
        supplier_products = list(unique_products)[:max_products]
        
        if not supplier_products:
            print("❌ Critical: No valid products found on Holiday Wholesale.")
            await browser.close()
            return

        df = pd.DataFrame(supplier_products)
        df.to_csv("supplier_products.csv", index=False)
        print(f"✅ Saved {len(supplier_products)} valid products to supplier_products.csv")
        
        await browser.close()

    print("\n" + "=" * 60)
    print("  STEP 1 COMPLETE!")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(orchestrator())
