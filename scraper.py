import asyncio
import re
import random
import urllib.parse
import pandas as pd
from playwright.async_api import async_playwright

async def run_scraper():
    print("=" * 60)
    print("  STEP 2: Flipkart Search Scraper")
    print("=" * 60)
    
    # Read supplier products from Step 1
    try:
        supplier_df = pd.read_csv('supplier_products.csv')
    except Exception as e:
        print(f"Error: Could not read 'supplier_products.csv': {e}")
        print("Please run orchestrator.py first (Step 1).")
        return
    
    print(f"Loaded {len(supplier_df)} supplier products from supplier_products.csv")
    
    print("Initializing Playwright...")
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
        )
        
        page = await context.new_page()
        
        # Override webdriver to bypass basic bot detection
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
        """)
        
        all_extracted_data = []
        max_pages = 3  # Max Flipkart pages per search
        
        for idx, row in supplier_df.iterrows():
            supplier_name = str(row['supplier_name'])
            
            # Use first 3-4 descriptive words as search keyword
            words = supplier_name.split()
            search_keyword = " ".join(words[:4]) if len(words) > 3 else supplier_name
            
            encoded_query = urllib.parse.quote(search_keyword)
            target_url = f"https://www.flipkart.com/search?q={encoded_query}"
            
            print(f"\n[{idx + 1}/{len(supplier_df)}] Searching Flipkart for: '{search_keyword}'")
            print(f"  URL: {target_url}")
            
            try:
                await page.goto(target_url, timeout=60000)
            except Exception as e:
                print(f"  -> Failed to load page: {e}. Skipping.")
                continue
            
            title = await page.title()
            print(f"  Page Title: {title}")
            
            current_page = 1
            
            while current_page <= max_pages:
                print(f"  Scraping page {current_page}...")
                
                try:
                    await page.wait_for_selector('div[data-id]', timeout=15000)
                except Exception:
                    print(f"  -> No products found on page {current_page}. Moving on.")
                    break
                
                product_cards = page.locator('div[data-id]')
                count = await product_cards.count()
                print(f"  Found {count} products on page {current_page}.")
                
                for i in range(count):
                    card = product_cards.nth(i)
                    product_data = {
                        'search_keyword': search_keyword,
                        'supplier_name': supplier_name
                    }
                    
                    try:
                        text_content = await card.inner_text()
                    except Exception:
                        text_content = ""
                    
                    # 1. Product Title
                    try:
                        img_tag = card.locator('img').first
                        title_attr = await img_tag.get_attribute('alt')
                        if title_attr and "image" not in title_attr.lower() and len(title_attr) > 5:
                            product_data['title'] = title_attr
                        else:
                            product_data['title'] = text_content.split('\n')[0] if text_content else None
                    except Exception:
                        product_data['title'] = None
                        
                    # 2. Product URL
                    try:
                        a_tag = card.locator('a').first
                        url = await a_tag.get_attribute('href')
                        if url:
                            if url.startswith('/'):
                                url = "https://www.flipkart.com" + url
                            if '?' in url:
                                base_url, query_params = url.split('?', 1)
                                important_params = [p for p in query_params.split('&') if p.startswith('pid=') or p.startswith('lid=')]
                                product_data['url'] = base_url + ("?" + "&".join(important_params) if important_params else "")
                            else:
                                product_data['url'] = url
                        else:
                            product_data['url'] = None
                    except Exception:
                        product_data['url'] = None
                        
                    # 3. Selling Price
                    try:
                        price_match = re.search(r'₹([0-9,]+)', text_content)
                        if price_match:
                            price_clean = price_match.group(1).replace(',', '')
                            product_data['selling_price'] = int(price_clean)
                        else:
                            product_data['selling_price'] = 0
                    except Exception:
                        product_data['selling_price'] = 0
                        
                    # 4. Star Rating
                    try:
                        rating_locator = card.locator('[id^="productRating_"] > div').first
                        if await rating_locator.count() > 0:
                            rating_text = await rating_locator.inner_text()
                            product_data['star_rating'] = float(rating_text.strip())
                        else:
                            fallback_match = re.search(r'\b([1-5]\.\d)\b', text_content)
                            product_data['star_rating'] = float(fallback_match.group(1)) if fallback_match else 0.0
                    except Exception:
                        product_data['star_rating'] = 0.0
                        
                    # 5. Rating Count & Review Count
                    try:
                        ratings_match = re.search(r'(?:[1-5]\.\d\s*)?([0-9,]+)\s*Ratings', text_content, re.IGNORECASE)
                        reviews_match = re.search(r'(?:[1-5]\.\d\s*)?([0-9,]+)\s*Reviews', text_content, re.IGNORECASE)
                        
                        if ratings_match:
                            product_data['total_ratings'] = int(ratings_match.group(1).replace(',', ''))
                        else:
                            generic_match = re.search(r'\(([0-9,]+)\)', text_content)
                            product_data['total_ratings'] = int(generic_match.group(1).replace(',', '')) if generic_match else 0
                            
                        if reviews_match:
                            product_data['total_reviews'] = int(reviews_match.group(1).replace(',', ''))
                        else:
                            product_data['total_reviews'] = 0
                    except Exception:
                        product_data['total_ratings'] = 0
                        product_data['total_reviews'] = 0
                        
                    all_extracted_data.append(product_data)
                    
                # Handle Pagination
                if current_page < max_pages:
                    try:
                        next_button = page.locator('a:has-text("NEXT")').first
                        if await next_button.count() > 0:
                            print(f"  Clicking 'Next' page button...")
                            await next_button.click()
                            
                            wait_seconds = random.uniform(3.0, 7.0)
                            print(f"  Waiting {wait_seconds:.2f} seconds...")
                            await asyncio.sleep(wait_seconds)
                            
                            current_page += 1
                        else:
                            print(f"  No 'Next' button. End of results for this search.")
                            break
                    except Exception as e:
                        print(f"  Error navigating to next page: {e}")
                        break
                else:
                    break
            
            # Randomized delay between different product searches
            if idx < len(supplier_df) - 1:
                delay = random.uniform(3.0, 6.0)
                print(f"  Waiting {delay:.2f}s before next search...")
                await asyncio.sleep(delay)
        
        # Print preview
        print("\n--- First 3 Extracted Products ---")
        for i, item in enumerate(all_extracted_data[:3]):
            print(f"Product {i+1}:")
            for k, v in item.items():
                print(f"  {k}: {v}")
            print()
            
        # Export to CSV
        if all_extracted_data:
            print("Converting data to Pandas DataFrame...")
            df = pd.DataFrame(all_extracted_data)
            output_filename = "raw_flipkart_data.csv"
            df.to_csv(output_filename, index=False)
            print(f"Successfully saved {len(all_extracted_data)} products to {output_filename}.")
        else:
            print("No data extracted to save.")
            
        print("Closing the browser instance securely...")
        await context.close()
        await browser.close()
        
    print("\n" + "=" * 60)
    print("  STEP 2 COMPLETE!")
    print("  Next: Run profit_calculator.py to find winners")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(run_scraper())
