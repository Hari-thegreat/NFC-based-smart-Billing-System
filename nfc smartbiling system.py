import serial
import threading
import time
import os
import random
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

# ==============================
# CONFIGURATION
# ==============================
SERIAL_PORT = "COM3"        # <-- change this for your system (e.g., "/dev/ttyUSB0" on Linux)
BAUD_RATE = 9600
# Network/shared folder where bills are stored (Samba share or local folder)
BILL_FOLDER = r"\\10.238.235.147\pdfs"   # <-- change to your share or local path
os.makedirs(BILL_FOLDER, exist_ok=True)

# Fixed path (latest bill) and archive pattern
FIXED_BILL_PATH = os.path.join(BILL_FOLDER, "bill.pdf")
BILL_NUMBER_FILE = os.path.join(BILL_FOLDER, "bill_number.txt")

# ==============================
# CART & STATE VARIABLES
# ==============================
cart = {}          # {item_name: [product_id, price, qty]}
item_ids = {}      # mapping item name -> product id
lock = threading.Lock()

# Stages: 'adding' -> 'returning' -> 'finalizing'
stage = "adding"
last_action_time = None

# Customer details
customer_name = "Not Provided"
cashier_name = "Cashier"

# ==============================
# HELPERS
# ==============================
def extract_price(price_str):
    """Extract numeric price (integer) from strings like 'Rs.100' or '100'."""
    digits = ''.join(c for c in price_str if c.isdigit())
    if not digits:
        raise ValueError(f"No digits found in price: '{price_str}'")
    return int(digits)

def generate_product_id(item_name):
    """Create a simple product id using first two letters + random digits."""
    random_num = random.randint(1000, 9999)
    prefix = ''.join(ch for ch in item_name if ch.isalnum())[:2].upper() or "IT"
    return f"{prefix}{random_num}"

def get_next_bill_number():
    """Read/initialize/increment bill number stored in BILL_NUMBER_FILE."""
    # If file doesn't exist, create with 0 then increment to 1
    if not os.path.exists(BILL_NUMBER_FILE):
        try:
            with open(BILL_NUMBER_FILE, "w") as f:
                f.write("0")
        except Exception:
            pass

    # Read, increment, write back
    try:
        with open(BILL_NUMBER_FILE, "r+") as f:
            content = f.read().strip()
            last_num = int(content) if content.isdigit() else 0
            new_num = last_num + 1
            f.seek(0)
            f.truncate()
            f.write(str(new_num))
            return new_num
    except Exception:
        # Fallback: use timestamp as bill number (should be rare)
        return int(time.time())

# ==============================
# CART OPERATIONS
# ==============================
def add_to_cart(item, price):
    if item not in item_ids:
        item_ids[item] = generate_product_id(item)
    product_id = item_ids[item]
    if item in cart:
        cart[item][2] += 1
    else:
        cart[item] = [product_id, price, 1]
    print(f"🛒 Added: {item} (ID: {product_id}, Rs.{price}) | Qty: {cart[item][2]}")

def return_item(item):
    if item in cart:
        product_id, price, qty = cart[item]
        if qty > 1:
            cart[item][2] -= 1
            print(f"↩️ Returned: {item} (ID: {product_id}) | Remaining Qty: {cart[item][2]}")
        else:
            del cart[item]
            print(f"❌ Removed {item} (ID: {product_id}) from cart completely.")
    else:
        print(f"⚠️ Item '{item}' not found in cart.")

# ==============================
# PDF GENERATION
# ==============================
def generate_bill():
    """Generate PDF bill: fixed 'bill.pdf' and an archived timestamped copy."""
    global cart
    if not cart:
        print("Cart empty. No bill generated.")
        return

    # bill metadata
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    current_datetime = time.strftime("%d-%m-%Y  %H:%M:%S")
    bill_number = get_next_bill_number()

    unique_bill_path = os.path.join(BILL_FOLDER, f"bill_{bill_number}_{timestamp}.pdf")

    # Build document objects
    try:
        doc = SimpleDocTemplate(FIXED_BILL_PATH, pagesize=A4)
        doc_unique = SimpleDocTemplate(unique_bill_path, pagesize=A4)

        styles = getSampleStyleSheet()
        elements = [
            Paragraph("Supermarket Bill", styles['Title']),
            Paragraph(f"Bill Number: {bill_number}", styles['Normal']),
            Paragraph(f"Bill ID: {timestamp}", styles['Normal']),
            Paragraph(f"Customer Name: {customer_name}", styles['Normal']),
            Paragraph(f"Date & Time: {current_datetime}", styles['Normal']),
            Spacer(1, 14)
        ]

        # Table contents
        data = [["Product ID", "Item", "Quantity", "Price (Rs.)", "Total (Rs.)"]]
        grand_total = 0
        for item, (product_id, price, qty) in cart.items():
            total = price * qty
            grand_total += total
            data.append([product_id, item, qty, price, total])

        data.append(["", "", "", "Grand Total", grand_total])

        table = Table(data, colWidths=[100, 150, 80, 80, 100])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("GRID", (0, 0), (-1, -1), 1, colors.black),
            ("BACKGROUND", (-2, -1), (-1, -1), colors.lightgrey)
        ]))
        elements.append(table)

        # Build PDFs
        doc.build(elements)
        doc_unique.build(elements)

        print("\n🧾 Final Bill Generated Successfully!")
        print(f"📄 Latest Bill: {FIXED_BILL_PATH}")
        print(f"📄 Archived Bill: {unique_bill_path}")

        # Clear cart for next transaction
        cart.clear()
    except Exception as e:
        print("Error generating PDF:", e)

# ==============================
# STAGE MANAGEMENT (timed)
# ==============================
def manage_stages():
    """Switch from adding -> returning -> finalizing automatically after inactivity."""
    global stage, last_action_time
    while True:
        time.sleep(1)
        try:
            if last_action_time and (time.time() - last_action_time >= 10):
                with lock:
                    if stage == "adding":
                        stage = "returning"
                        print("\n🔁 Switching to RETURN MODE — scan any items to return (10 seconds)...")
                        last_action_time = time.time()  # reset timer for return window
                    elif stage == "returning":
                        stage = "finalizing"
                        print("\n🧾 Finalizing and generating bill...")
                        generate_bill()
                        stage = "adding"
                        last_action_time = None
        except Exception as e:
            print("Stage manager error:", e)

# ==============================
# SERIAL READER
# ==============================
def serial_reader(ser):
    """Read lines from serial port and parse expected format 'Read from card: Item = Rs.100'"""
    global last_action_time, stage
    while True:
        try:
            line = ser.readline().decode(errors="ignore").strip()
            if not line:
                continue
            print("Received:", line)
            if "Read from card:" in line:
                try:
                    item_data = line.split("Read from card:")[1].strip()
                    # Expecting format: "ITEM = Rs.100" or "ITEM=Rs.100"
                    if "=" in item_data:
                        parts = item_data.split("=")
                        item = parts[0].strip()
                        price_str = "=".join(parts[1:]).strip()
                    else:
                        # fallback - try splitting by whitespace
                        parts = item_data.split()
                        item = parts[0].strip()
                        price_str = parts[-1].strip()

                    price = extract_price(price_str)
                    with lock:
                        if stage == "adding":
                            add_to_cart(item, price)
                        elif stage == "returning":
                            return_item(item)
                        # update last action time on any successful parse
                        last_action_time = time.time()
                except Exception as e:
                    print("Parse error (expected 'Item = Rs.100'):", e)
            else:
                # If serial lines use other commands, handle here.
                pass
        except Exception as e:
            print("Serial read error:", e)
            time.sleep(0.5)

# ==============================
# MAIN
# ==============================
def main():
    global customer_name, cashier_name

    # Basic prompts
    try:
        print("=== NFC/RFID Billing System ===")
        customer_name = input("Enter Customer Name (or press Enter to skip): ").strip() or "Not Provided"
        cashier_name = input("Enter Cashier Name (or press Enter to skip): ").strip() or "Cashier"
        print("\nConnecting to serial port...")

        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        print("Connected to", SERIAL_PORT)
        print("Scan products now...\n")

        # Start threads
        threading.Thread(target=serial_reader, args=(ser,), daemon=True).start()
        threading.Thread(target=manage_stages, daemon=True).start()

        # main loop
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        try:
            ser.close()
        except Exception:
            pass
        print("\nExiting... Goodbye.")
    except Exception as e:
        print("Fatal error:", e)

if __name__ == "__main__":
    main()
