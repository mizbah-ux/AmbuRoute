import yfinance as yf
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
import tkinter as tk
from tkinter import messagebox, ttk
import matplotlib
matplotlib.use("Agg")  # Use non-GUI backend

import matplotlib.pyplot as plt



# ------------------------------- ML MODEL ----------------------------------

def train_model(stock):
    data = yf.download(stock, period="60d", interval="1h")

    data["Return"] = data["Close"].pct_change()
    data["Trend"] = data["Return"].apply(lambda r: 1 if r > 0 else 0)  # 1=UP,0=DOWN
    data.dropna(inplace=True)

    X = data[["Open", "High", "Low", "Close", "Volume"]]
    y = data["Trend"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2)
    model = RandomForestClassifier()
    model.fit(X_train, y_train)

    accuracy = accuracy_score(y_test, model.predict(X_test))
    return model, accuracy, data


# ------------------------------- REFLEX AGENT ----------------------------------

def trading_agent(prediction, confidence):
    if prediction == 1 and confidence > 0.80:
        return "BUY"
    elif prediction == 0:
        return "SELL"
    else:
        return "HOLD"


# ------------------------------- UI & FEATURES ----------------------------------

class TradeBotUI:
    def __init__(self, root):
        self.root = root
        self.root.title("TradeBot - Smart Stock Assistant")
        self.balance = 0
        self.shares = 0
        self.history = []

        # Title Label
        tk.Label(root, text="TRADEBOT – Smart Stock Assistant", font=("Arial", 18, "bold")).pack(pady=10)

        # Inputs
        frame = tk.Frame(root)
        frame.pack()

        tk.Label(frame, text="Initial Budget: ").grid(row=0, column=0)
        self.budget_entry = tk.Entry(frame)
        self.budget_entry.grid(row=0, column=1)

        tk.Label(frame, text="Stock Ticker: ").grid(row=1, column=0)
        self.stock_entry = tk.Entry(frame)
        self.stock_entry.grid(row=1, column=1)

        tk.Button(root, text="Start Analysis", command=self.start_analysis, bg="lightgreen").pack(pady=10)

        # Status Box
        self.output = tk.Text(root, height=15, width=70)
        self.output.pack()

        # Extra Buttons
        tk.Button(root, text="Show Transaction History", command=self.show_history).pack(pady=5)
        tk.Button(root, text="Compare Multiple Stocks", command=self.compare_stocks).pack(pady=5)
        tk.Button(root, text="PANIC SELL", command=self.panic_sell, bg="red", fg="white").pack(pady=5)

    # ------------------ Logic When Clicking “Start Analysis” ------------------

    def start_analysis(self):
        try:
            self.balance = float(self.budget_entry.get())
        except:
            messagebox.showerror("Error", "Enter valid budget.")
            return
        
        stock = self.stock_entry.get().upper()

        self.output.insert(tk.END, f"\nTraining ML model for {stock}...\n")

        model, accuracy, data = train_model(stock)

        latest = data.iloc[-1][["Open","High","Low","Close","Volume"]].values.reshape(1,-1)
        pred = model.predict(latest)[0]
        proba = max(model.predict_proba(latest)[0])

        trend = "BULLISH" if pred == 1 else "BEARISH"
        decision = trading_agent(pred, proba)

        # Execute trade
        if decision == "BUY":
            price = data["Close"].iloc[-1]
            qty = int(self.balance / price)
            self.shares += qty
            self.balance -= qty * price
            self.history.append(f"BOUGHT {qty} shares of {stock} at {price:.2f}")

        elif decision == "SELL" and self.shares > 0:
            price = data["Close"].iloc[-1]
            self.balance += self.shares * price
            self.history.append(f"SOLD all {self.shares} shares at {price:.2f}")
            self.shares = 0

        # Display results
        self.output.insert(tk.END,
            f"\nPrediction: {trend}\n"
            f"Confidence: {proba*100:.2f}%\n"
            f"Decision (Agent): {decision}\n"
            f"Remaining Balance: {self.balance:.2f}\n"
            f"Shares Held: {self.shares}\n"
        )

    # ------------------ EXTRA FEATURE 1: Transaction History ------------------

    def show_history(self):
        if not self.history:
            messagebox.showinfo("History", "No transactions yet.")
        else:
            messagebox.showinfo("History", "\n".join(self.history))

    # ------------------ EXTRA FEATURE 2: Multi-Stock Comparison ------------------

    def compare_stocks(self):
        tickers = ["AAPL", "MSFT", "GOOGL", "TSLA"]

        for t in tickers:
            data = yf.download(t, period="30d")["Close"]
            plt.plot(data, label=t)

        plt.title("Multi-Stock Comparison")
        plt.legend()
        plt.show()

    # ------------------ EXTRA FEATURE 3: PANIC SELL ------------------

    def panic_sell(self):
        if self.shares == 0:
            messagebox.showinfo("Panic Sell", "No shares to sell!")
            return

        price = float(messagebox.askstring("Panic Sell", "Enter current market price:"))
        self.balance += self.shares * price
        self.history.append(f"PANIC SOLD {self.shares} shares at {price:.2f}")
        self.shares = 0

        messagebox.showinfo("Done", "All shares sold immediately!")


# ------------------------------- RUN APP ----------------------------------

root = tk.Tk()
app = TradeBotUI(root)
root.mainloop()