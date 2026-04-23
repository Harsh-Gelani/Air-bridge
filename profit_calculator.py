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
    # Each Flipkart row has a 'supplier_name' column linking back to the supplier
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

    print(f"{len(df)} products matched with supplier costs.")

    # 4. Apply Margin Calculations
    # Estimated_Shipping: 75
    df['Estimated_Shipping'] = 75.0

    # Flipkart_Commission: 10% of selling price
    df['Flipkart_Commission'] = df[price_col] * 0

    # Fixed_Fee: 15 if price < 300, else 30
    df['Fixed_Fee'] = df[price_col].apply(lambda x: 15.0 if x < 300 else 30.0)

    # GST_on_Fees: 18% of (Estimated_Shipping + Flipkart_Commission + Fixed_Fee)
    df['GST_on_Fees'] = (df['Estimated_Shipping'] + df['Flipkart_Commission'] + df['Fixed_Fee']) * 0.18

    # Total_Deductions: Estimated_Shipping + Flipkart_Commission + Fixed_Fee + GST_on_Fees
    df['Total_Deductions'] = df['Estimated_Shipping'] + df['Fixed_Fee'] + df['GST_on_Fees']

    # Net_Profit: selling_price - Total_Deductions - supplier_cost
    df['Net_Profit'] = df[price_col] - df['Total_Deductions'] - df['supplier_cost']

    # 5. Filter the results to find winners
    final_mask = (
        (df[rating_col] >= 3.5) & 
        (df[reviews_col] >= 100) & 
        (df['Net_Profit'] >= 35)
    )
    
    winners_df = df[final_mask].copy()

    if winners_df.empty:
        print("\nNo products met the minimum winners criteria (Rating >= 4.0, Reviews >= 100, Net Profit >= ₹70).")
        print("Try adjusting the thresholds or scraping more products.")
    else:
        # 6. Sort by Net_Profit descending
        winners_df = winners_df.sort_values(by='Net_Profit', ascending=False)
        
        # Round decimals for cleaner output
        winners_df['Net_Profit'] = winners_df['Net_Profit'].round(2)
        winners_df['Total_Deductions'] = winners_df['Total_Deductions'].round(2)
        winners_df['supplier_cost'] = winners_df['supplier_cost'].round(2)

        # 7. Export to CSV
        output_file = 'verified_holiday_wholesale_winners.csv'
        winners_df.to_csv(output_file, index=False)
        print(f"\nSuccess! Found {len(winners_df)} winning products.")
        print(f"Exported data to {output_file}\n")
        
        print("--- Top 5 Winners Preview ---")
        preview_columns = ['title', 'supplier_name', 'supplier_cost', price_col, 'Net_Profit', rating_col, reviews_col]
        # Only use columns that exist
        preview_columns = [c for c in preview_columns if c in winners_df.columns]
        print(winners_df[preview_columns].head(5).to_string(index=False))
    
    print("\n" + "=" * 60)
    print("  STEP 3 COMPLETE!")
    print("=" * 60)

if __name__ == "__main__":
    main()
