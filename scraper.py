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
        return
    
    print(f"Loaded {len(supplier_df)} supplier products.")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        # Override webdriver
        await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        all_extracted_data = []
        max_pages = 2  # Reduced to avoid detection and save time
        
        # Generic words to filter from search queries
        stop_words = {'new', 'arrival', 'trending', 'latest', 'best', 'seller', 'top', 'quality', 'product', 'deal', 'offer'}

        for idx, row in supplier_df.iterrows():
            supplier_name = row['supplier_name']
            if pd.isna(supplier_name) or str(supplier_name).strip() == "":
                print(f"  -> Skipping row {idx+1}: Missing supplier name")
                continue
            
            supplier_name = str(supplier_name).strip()
            clean_words = [w for w in supplier_name.split() if w.lower() not in stop_words and len(w) > 2]
            search_keyword = " ".join(clean_words[:4]) if clean_words else supplier_name
            
            encoded_query = urllib.parse.quote(search_keyword)
            target_url = f"https://www.flipkart.com/search?q={encoded_query}"
            
            print(f"\n[{idx + 1}/{len(supplier_df)}] Searching: '{search_keyword}'")
            
            try:
                await page.goto(target_url, timeout=60000)
                await asyncio.sleep(2) # Brief wait for hydration
            except Exception as e:
                print(f"  -> Navigation failed: {e}")
                continue
            
            current_page = 1
            while current_page <= max_pages:
                # Wait for any product-like element
                try:
                    await page.wait_for_selector('div[data-id], ._1AtVbE, ._4ddWXP', timeout=10000)
                except:
                    break
                
                # Broad selector for product cards
                product_cards = page.locator('div[data-id]')
                count = await product_cards.count()
                
                for i in range(count):
                    card = product_cards.nth(i)
                    try:
                        text_content = await card.inner_text()
                        if not text_content: continue
                        
                        # 1. Title: Prefer actual text element over img alt
                        title = None
                        title_selectors = ['a.IRpw9w', 'a._2Wk9S9', 'a.s1Q9rs', '.Y_uSf7']
                        for sel in title_selectors:
                            el = card.locator(sel).first
                            if await el.count() > 0:
                                title = (await el.inner_text()).strip()
                                break
                        
                        if not title:
                            # Fallback to first non-empty line that isn't "Ad" or rating
                            lines = [l.strip() for l in text_content.split('\n') if l.strip() and l.strip() not in ['Ad', 'Sponsored']]
                            title = lines[0] if lines else "Unknown"

                        # 2. URL
                        a_tag = card.locator('a').first
                        url = await a_tag.get_attribute('href')
                        full_url = "https://www.flipkart.com" + url.split('?')[0] if url else None

                        # 3. Price: Target specific Flipkart price class
                        price = 0
                        price_selectors = ['._30jeq3', '.nxS7YZ', '._25b18c ._30jeq3']
                        for sel in price_selectors:
                            el = card.locator(sel).first
                            if await el.count() > 0:
                                p_text = await el.inner_text()
                                p_match = re.search(r'₹\s*([0-9,.]+)', p_text)
                                if p_match:
                                    price = int(float(p_match.group(1).replace(',', '')))
                                    break
                        
                        if price == 0:
                            # Fallback
                            price_match = re.search(r'₹([0-9,.]+)', text_content)
                            if price_match:
                                price = int(float(price_match.group(1).replace(',', '')))

                        # 4. Ratings
                        rating_match = re.search(r'([1-5]\.\d)\b', text_content)
                        star_rating = float(rating_match.group(1)) if rating_match else 0.0
                        
                        counts_match = re.search(r'([0-9,]+)\s*Ratings', text_content)
                        total_ratings = int(counts_match.group(1).replace(',', '')) if counts_match else 0

                        reviews_match = re.search(r'([0-9,]+)\s*Reviews', text_content)
                        total_reviews = int(reviews_match.group(1).replace(',', '')) if reviews_match else 0

                        if price > 0:
                            all_extracted_data.append({
                                'supplier_name': supplier_name,
                                'title': title,
                                'url': full_url,
                                'selling_price': price,
                                'star_rating': star_rating,
                                'total_ratings': total_ratings,
                                'total_reviews': total_reviews
                            })
                    except:
                        continue
                
                # Pagination
                if current_page < max_pages:
                    next_btn = page.locator('a:has-text("NEXT")').first
                    if await next_btn.count() > 0:
                        await next_btn.click()
                        await asyncio.sleep(random.uniform(3, 5))
                        current_page += 1
                    else:
                        break
                else:
                    break
            
            await asyncio.sleep(random.uniform(2, 4))

        if all_extracted_data:
            df = pd.DataFrame(all_extracted_data)
            df.to_csv("raw_flipkart_data.csv", index=False)
            print(f"✅ Successfully saved {len(all_extracted_data)} products.")
        
        await browser.close()

if __name__ == "__main__":
    asyncio.run(run_scraper())
