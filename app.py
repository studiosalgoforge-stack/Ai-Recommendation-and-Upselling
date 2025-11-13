                   # //key ->   AIzaSyAtFDYD3bIEznOHIpwlnHN_6iBW2ooaBvk






import streamlit as st
import google.generativeai as genai
import re
import pandas as pd
import matplotlib.pyplot as plt
from fpdf import FPDF

# --- Configuration & Initialization ---
try:
    genai.configure(api_key="AIzaSyAtFDYD3bIEznOHIpwlnHN_6iBW2ooaBvk")
except Exception as e:
    st.error("Gemini configuration failed.")
    st.exception(e)
    st.stop()

MODEL_NAME = "gemini-2.5-flash"


# --- Helper Functions ---

def parse_menu_items(menu_text: str) -> dict:
    menu = {}
    item_pattern = re.compile(r'(.+?)\s*-\s*([\d\.]+)', re.IGNORECASE)
    
    for match in item_pattern.finditer(menu_text):
        item = match.group(1).strip()
        try:
            price = float(match.group(2))
            if price > 0:
                menu[item] = price
        except ValueError:
            continue
    return menu


def generate_prompt(menu_data, avg_order, orders_per_day, profit_margin) -> str:
    formatted_menu = "\n".join([f"- {item}: ₹{price:.2f}" for item, price in menu_data.items()])
    
    return f"""
You are a highly analytical Restaurant Profit Optimization AI.
Your task is to identify profitable upselling and cross-selling opportunities
for the restaurant based on the following data:

## Input Data
- **Menu Items and Prices:**
{formatted_menu}

- **Operational Data:**
- Average Order Value (AOV): ₹{avg_order}
- Orders per Day: {orders_per_day}
- Profit Margin (Gross): {profit_margin}%

## Task & Output Requirements
1. **Suggest 4–5 strategic upselling or cross-selling combo offers.**
2. **Present the combos in a clear Markdown table** with the following columns:
    - **Combo Name**
    - **Items Included**
    - **Suggested Combo Price (₹)**
    - **Regular Total Price (₹)**
    - **Savings for Customer (₹)**
    - **Estimated Combo Gross Profit (₹)**
    - **Why it will sell**
3. **Provide a final Financial Impact Estimation section** with these exact metrics and show the final result clearly:
    - Estimated % Increase in Average Order Value (Assume 20% combo adoption rate) = [FINAL RESULT]%
    - New Estimated Daily Revenue (₹) = [FINAL RESULT]
    - Potential Daily Profit Increase (₹) = [FINAL RESULT]

The entire output MUST be in clear Markdown formatting.
"""


def extract_combo_table(text: str) -> pd.DataFrame | None:
    lines = text.split('\n')
    
    try:
        start_index = next(i for i, line in enumerate(lines) if '| Combo Name |' in line or '| Combo Name |' in line.strip())
        
        table_data = []
        for line in lines[start_index:]:
            line = line.strip()
            if not line or not line.startswith('|'):
                break
            if '---' in line:
                continue
            
            cols = [c.strip().replace('₹', '').replace(',', '') for c in line.strip().split('|')[1:-1]]
            table_data.append(cols)
        
        if len(table_data) > 1:
            headers = [c.replace(' Name', '').replace('Included', '').strip() for c in table_data[0]]
            df = pd.DataFrame(table_data[1:], columns=headers)
            
            df.columns = [
                "Combo Name", "Items Included", "Combo Price (₹)", 
                "Regular Price (₹)", "Savings (₹)", "Combo Gross Profit (₹)", 
                "Why it will sell"
            ]
            
            price_cols = ["Combo Price (₹)", "Regular Price (₹)", "Savings (₹)", "Combo Gross Profit (₹)"]
            for col in price_cols:
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
            
            return df
    except Exception:
        return None


def extract_financials(text: str) -> pd.DataFrame:
    """
    FINAL FIX: Highly resilient extraction logic targeting the FINAL RESULT values.
    """
    
    # Regex helper function for cleaning the extracted string
    def clean_and_convert(match):
        if match:
            # Group 1 contains the number
            value_str = match.group(1).replace(',', '').replace('₹', '').strip()
            try:
                return float(value_str)
            except ValueError:
                # Fallback to None if conversion fails (this is the N/A source)
                return None
        return None

    # 1. AOV Increase (%) - Targets the final number before the % sign.
    aov_match = re.search(r'Average Order Value.*?=\s*([\d\.]+)\s*%', text, re.IGNORECASE | re.DOTALL)
    aov_val = clean_and_convert(aov_match)
    
    # 2. New Daily Revenue (₹) - Targets the final number immediately after the '='.
    rev_match = re.search(r'New Estimated Daily Revenue.*?=\s*[\₹]?([\d,]+\.?\d*)', text, re.IGNORECASE | re.DOTALL)
    rev_val = clean_and_convert(rev_match)
    
    # 3. Potential Daily Profit Increase (₹) - Targets the final number immediately after the '='.
    profit_match = re.search(r'Potential Daily Profit Increase.*?=\s*[\₹]?([\d,]+\.?\d*)', text, re.IGNORECASE | re.DOTALL)
    profit_val = clean_and_convert(profit_match)
    
    # --- DataFrame Creation ---
    
    df = pd.DataFrame({
        "Metric": ["AOV Increase (%)", "New Daily Revenue (₹)", "Profit Increase (₹)"],
        "Value": [
            f"{aov_val:.2f}%" if aov_val is not None else "N/A",
            f"₹{rev_val:,.2f}" if rev_val is not None else "N/A", 
            f"₹{profit_val:,.2f}" if profit_val is not None else "N/A"
        ]
    })

    st.markdown("### Financial Impact Summary")
    st.dataframe(df, use_container_width=True, hide_index=True)

    # --- Chart Logic ---
    st.markdown("### Revenue and Profit Comparison")
    
    # Get CURRENT baseline data from user input
    try:
        current_daily_revenue = st.session_state.orders_day * st.session_state.avg_order
        current_daily_profit = current_daily_revenue * (st.session_state.profit_margin / 100)
    except AttributeError:
        current_daily_revenue = 0
        current_daily_profit = 0

    # Use extracted values for projected data
    # If extraction failed (val is None), use the current baseline.
    projected_daily_revenue = rev_val if rev_val is not None else current_daily_revenue
    profit_increase = profit_val if profit_val is not None else 0
    
    # Projected Profit is always calculated as Current + Increase.
    projected_daily_profit = current_daily_profit + profit_increase
    
    
    chart_df = pd.DataFrame({
        'Category': ['Current', 'Projected'],
        'Revenue': [current_daily_revenue, projected_daily_revenue],
        'Profit (Daily)': [current_daily_profit, projected_daily_profit]
    }).set_index('Category')
    
    fig, ax = plt.subplots(figsize=(8, 4))
    chart_df[['Revenue', 'Profit (Daily)']].plot(kind='bar', ax=ax, color=["#4a90e2", "#50c878"], rot=0)
    ax.set_title("Current vs. Projected Daily Financials (₹)")
    ax.set_ylabel("Amount (₹)")
    ax.legend(loc='upper left')
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    
    st.pyplot(fig)

    return df


def generate_pdf(report_text: str, combo_df: pd.DataFrame, financial_df: pd.DataFrame) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    
    pdf.set_font("Arial", "B", 18)
    pdf.cell(0, 15, "AI Restaurant Upselling Report", ln=True, align="C")

    pdf.ln(5)

    if combo_df is not None and not combo_df.empty:
        pdf.set_font("Arial", "B", 14)
        pdf.cell(0, 10, "2. Suggested Combo Offers", ln=True)
        pdf.set_font("Arial", "", 10)
        
        for _, row in combo_df.iterrows():
            pdf.set_font("Arial", "B", 10)
            pdf.cell(0, 6, f"Combo: {row['Combo Name']}", ln=True)
            pdf.set_font("Arial", "", 10)
            pdf.multi_cell(0, 5, 
                f"Items: {row['Items Included']} | Combo Price: Rs.{row['Combo Price (₹)']:.0f} | Profit: Rs.{row['Combo Gross Profit (₹)']:.0f} | Saving: Rs.{row['Savings (₹)']:.0f}", 
                border=0)
            pdf.ln(1)
    
    pdf.ln(5)
    
    pdf.set_font("Arial", "B", 14)
    pdf.cell(0, 10, "3. Detailed AI Analysis", ln=True)
    pdf.set_font("Arial", "", 10)
    
    safe_text = report_text.replace("₹", "Rs.")
    pdf.multi_cell(0, 5, safe_text[:4000])

    pdf_output = pdf.output(dest="S").encode("latin-1")
    return pdf_output


# --- Main App ---

def main():
    st.set_page_config(
        page_title="AI Restaurant Upselling Model", 
        layout="wide", 
        initial_sidebar_state="expanded"
    )
    
    st.title("AI Restaurant Profit Model")
    st.markdown("This tool analyzes your menu and operations to project daily **revenue improvements**.")
    
    # --- Sidebar Input ---
    st.sidebar.header("Input Operational Data")
    default_menu = """Burger - 120
Pizza - 250
Pasta - 200
Coffee - 90
Brownie - 110
Fries - 60"""

    menu_raw = st.sidebar.text_area("Enter Menu Items (Format: Item - Price)", default_menu, height=220, key="menu_input")
    menu_data = parse_menu_items(menu_raw)

    if not menu_data:
        st.sidebar.warning("Please ensure the menu format is correct (e.g., 'Burger - 120').")
        return

    st.sidebar.success(f"Parsed **{len(menu_data)}** valid menu items.")
    
    avg_order = st.sidebar.number_input("Avg Order Value (₹)", min_value=1.0, value=400.0, step=10.0, key="avg_order")
    orders_per_day = st.sidebar.number_input("Orders per Day", min_value=1, value=200, step=10, key="orders_day")
    profit_margin = st.sidebar.number_input("Gross Profit Margin (%)", min_value=1.0, max_value=100.0, value=25.0, step=1.0, key="profit_margin")
    
    run_ai = st.sidebar.button("Generate Strategy", key="run_button", type="primary")

    # --- Main Content/Output ---
    if run_ai:
        
        if not (avg_order > 0 and orders_per_day > 0 and profit_margin > 0):
             st.error("Please ensure all operational data inputs are greater than zero.")
             return

        prompt = generate_prompt(menu_data, avg_order, orders_per_day, profit_margin)
        st.info("Generating strategic upselling plan and financial projections...")

        try:
            model = genai.GenerativeModel(MODEL_NAME)
            with st.spinner("AI is analyzing menu pairings and projecting profits..."):
                response = model.generate_content(prompt)
            
            st.success("Recommendations Ready!")
            
            # 1. Extract and Display Combo Summary Table
            combo_df = extract_combo_table(response.text)
            if combo_df is not None and not combo_df.empty:
                st.markdown("## 1. Top Combo Offers (Structured Data)")
                
                display_cols = [
                    "Combo Name", "Items Included", "Combo Price (₹)", 
                    "Regular Price (₹)", "Savings (₹)", "Combo Gross Profit (₹)" 
                ]
                st.dataframe(combo_df[display_cols], use_container_width=True, hide_index=True)
                
            st.markdown("---")

            # 2. Display Detailed AI Report
            st.markdown("## 2. Detailed AI Strategy & Reasoning")
            st.markdown(response.text)

            st.markdown("---")
            
            # 3. Extract and Display Financials + Chart
            financial_df = extract_financials(response.text)
            
            # 4. Generate and Offer PDF Download
            pdf_data = generate_pdf(response.text, combo_df, financial_df)
            
            st.markdown("---")
            st.download_button(
                label="Download Full Report (PDF)",
                data=pdf_data,
                file_name="AI_Upselling_Profit_Report.pdf",
                mime="application/pdf",
                help="Download a printable PDF report containing the strategy and financial summary."
            )

        except Exception as e:
            st.error(f"An error occurred during AI processing: {e}")
            st.exception(e)

    st.markdown("---")


if __name__ == "__main__":
    main()