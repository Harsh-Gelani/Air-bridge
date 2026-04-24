import pandas as pd
import sys

def main():
    print("=" * 60)
    print("  STEP 3: Profit Calculator")
    print("=" * 60)
    
    # 1. Read Flipkart scraped data
    try:
        df = pd.read_csv('raw_flipkart_data.csv')
    except Exception as e:
        print(f"Error reading 'raw_flipkart_data.csv': {e}")
        print("Please run scraper.py first (Step 2).")
        sys.exit(1)
    
    # 2. Read supplier products (for original prices)
    try:
        supplier_df = pd.read_csv('supplier_products.csv')
    except Exception as e:
        print(f"Error reading 'supplier_products.csv': {e}")
        print("Please run orchestrator.py first (Step 1).")
        sys.exit(1)

    print(f"Loaded {len(df)} Flipkart products and {len(supplier_df)} supplier products.")
    
    # Normalize column names
    price_col = 'selling_price' if 'selling_price' in df.columns else 'price'
    rating_col = 'star_rating' if 'star_rating' in df.columns else 'rating'
    reviews_col = 'total_reviews' if 'total_reviews' in df.columns else 'reviews'

    # Filter out missing required data rows
    df = df.dropna(subset=[price_col, rating_col, reviews_col])
    
    # Ensure they are numeric
    df[price_col] = pd.to_numeric(df[price_col], errors='coerce')
    df[rating_col] = pd.to_numeric(df[rating_col], errors='coerce')
    df[reviews_col] = pd.to_numeric(df[reviews_col], errors='coerce')
    df = df.dropna(subset=[price_col, rating_col, reviews_col])
    
    print(f"Analyzing {len(df)} valid products...")

    # 3. Merge supplier cost into the Flipkart data
    # Calculate: supplier_cost = original_price + 5 (packing) + 1 (label) + 2 (transport)
    supplier_cost_map = {}
    for _, row in supplier_df.iterrows():
        name = str(row['supplier_name'])
        original_price = float(row['original_price'])
        supplier_cost_map[name] = original_price + 5 + 1 + 2  # packing + label + transport
    
    # Map supplier cost to each Flipkart product row
    df['supplier_cost'] = df['supplier_name'].map(supplier_cost_map).fillna(0)
    
    # Drop rows where we couldn't match a supplier cost
    df = df[df['supplier_cost'] > 0].copy()
    
    if df.empty:
        print("No products could be matched with supplier costs.")
        sys.exit(0)

    # 4. Apply Margin Calculations
    # Estimated_Shipping: 75
    df['Estimated_Shipping'] = 75.0

    # Flipkart_Commission: User requested 0
    df['Flipkart_Commission'] = 0.0

    # Fixed_Fee: 15 if price < 300, else 30
    df['Fixed_Fee'] = df[price_col].apply(lambda x: 15.0 if x < 300 else 30.0)

    # GST_on_Fees: 18% of (Shipping + Commission + Fixed_Fee)
    df['GST_on_Fees'] = (df['Estimated_Shipping'] + df['Flipkart_Commission'] + df['Fixed_Fee']) * 0.18

    # Product_GST: 18% GST included in selling price (Standard Indian E-commerce tax)
    # Calculation: (SellingPrice * 18) / 118
    df['Product_GST'] = (df[price_col] * 18) / 118

    # Total_Deductions: Full sum of all fees + Product GST
    df['Total_Deductions'] = df['Estimated_Shipping'] + df['Flipkart_Commission'] + df['Fixed_Fee'] + df['GST_on_Fees'] + df['Product_GST']

    # Net_Profit: selling_price - Total_Deductions - supplier_cost
    df['Net_Profit'] = df[price_col] - df['Total_Deductions'] - df['supplier_cost']

    # 5. Filter the results to find winners
    # Using consistent thresholds
    min_profit = 35
    min_rating = 3.5
    min_reviews = 100

    final_mask = (
        (df[rating_col] >= min_rating) & 
        (df[reviews_col] >= min_reviews) & 
        (df['Net_Profit'] >= min_profit)
    )
    
    winners_df = df[final_mask].copy()

    if winners_df.empty:
        print(f"\nNo products met the minimum winners criteria (Rating >= {min_rating}, Reviews >= {min_reviews}, Net Profit >= ₹{min_profit}).")
        # Even if no winners, we still save the complete data
    
    # --- SAVE OUTPUTS ---
    import os
    from datetime import datetime
    
    # 1. Ensure output folder exists
    if not os.path.exists('output'):
        os.makedirs('output')
    
    # 2. Generate timestamp
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    
    # Round decimals for cleaner output
    df['Net_Profit'] = df['Net_Profit'].round(2)
    winners_df['Net_Profit'] = winners_df['Net_Profit'].round(2)
    
    # 3. Export COMPLETE data (All matched results)
    user_requested_cols = [
        'supplier_name', 'title', 'url', price_col, 
        rating_col, 'total_ratings', reviews_col, 'Net_Profit'
    ]
    final_cols = [c for c in user_requested_cols if c in df.columns]
    
    complete_df = df[final_cols].sort_values(by='Net_Profit', ascending=False)
    # Root file for complete data
    complete_df.to_csv('full_scraped_data.csv', index=False)
    # Timestamped copy
    complete_df.to_csv(f'output/full_report_{timestamp}.csv', index=False)
    
    # 4. Export FILTERED data (Eligible Winners)
    # We save this to 'supplier_products.csv' as requested by the user, and a timestamped copy
    winners_df[final_cols].to_csv('supplier_products.csv', index=False)
    winners_df[final_cols].to_csv(f'output/eligible_results_{timestamp}.csv', index=False)
    
    # Also save the detailed winners file
    winners_df.to_csv('verified_holiday_wholesale_winners.csv', index=False)
    
    print(f"\n✅ FULL DATA saved to: full_scraped_data.csv")
    print(f"📁 Timestamped copy: output/full_report_{timestamp}.csv")
    
    print(f"\n✅ ELIGIBLE RESULTS saved to: supplier_products.csv")
    print(f"📁 Timestamped copy: output/eligible_results_{timestamp}.csv")
    
    if winners_df.empty:
        print("\n⚠️ Note: No products met the eligibility criteria (Profit/Rating/Reviews). The eligible files are empty but saved.")
    else:
        print(f"\n🏆 Found {len(winners_df)} winning products!")
        print("\n--- Top Winners Preview ---")
        preview_columns = ['title', 'supplier_name', 'supplier_cost', price_col, 'Net_Profit', rating_col, reviews_col]
        preview_columns = [c for c in preview_columns if c in winners_df.columns]
        print(winners_df[preview_columns].head(10).to_string(index=False))
    
    print("\n" + "=" * 60)
    print("  STEP 3 COMPLETE!")
    print("=" * 60)

if __name__ == "__main__":
    main()
