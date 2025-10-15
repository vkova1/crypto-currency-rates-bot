import logging
import requests
import os
from datetime import time
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz

# Configuration
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")  # Gets token from environment variable
CRYPTO_PAIRS = ["BTCUSDT", "ETHUSDT"]  # Binance trading pairs
DAILY_TIME = "09:00"  # Time to send daily updates (24-hour format)
TIMEZONE = "America/Toronto"  # Toronto timezone (EST/EDT)
BINANCE_API_URL = "https://api.binance.com/api/v3"

# Set up logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Store user chat IDs (in production, use a database)
subscribed_users = set()

# Mapping for display names
CRYPTO_NAMES = {
    "BTCUSDT": "Bitcoin",
    "ETHUSDT": "Ethereum",
    "ADAUSDT": "Cardano",
    "SOLUSDT": "Solana",
    "XRPUSDT": "Ripple",
    "BNBUSDT": "Binance Coin",
    "DOGEUSDT": "Dogecoin",
    "MATICUSDT": "Polygon",
    "DOTUSDT": "Polkadot",
    "LINKUSDT": "Chainlink"
}


def get_usd_to_cad_rate():
    """Get current USD to CAD exchange rate from Binance"""
    try:
        ticker_url = f"{BINANCE_API_URL}/ticker/price"
        params = {'symbol': 'USDCUSDT'}
        response = requests.get(ticker_url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        # USDC is pegged to USD, so we can use it as a proxy
        # Alternatively, use a forex API or fixed rate
        # For Binance, we'll use a more reliable method
        
        # Using Bank of Canada or a forex API would be better
        # For now, using a typical CAD rate endpoint
        forex_response = requests.get('https://api.exchangerate-api.com/v4/latest/USD', timeout=10)
        if forex_response.ok:
            rates = forex_response.json()
            return rates['rates'].get('CAD', 1.35)  # Default fallback to ~1.35
        return 1.35  # Fallback rate
    except Exception as e:
        logger.warning(f"Error fetching USD/CAD rate: {e}, using fallback rate")
        return 1.35  # Fallback rate if API fails


def get_crypto_prices():
    """Fetch cryptocurrency prices from Binance API and convert to CAD"""
    try:
        # Get USD to CAD rate
        usd_to_cad = get_usd_to_cad_rate()
        
        # Get current prices
        ticker_url = f"{BINANCE_API_URL}/ticker/24hr"
        response = requests.get(ticker_url, timeout=10)
        response.raise_for_status()
        all_tickers = response.json()
        
        # Filter for our desired pairs and convert to CAD
        prices_data = {}
        for ticker in all_tickers:
            symbol = ticker['symbol']
            if symbol in CRYPTO_PAIRS:
                prices_data[symbol] = {
                    'price': float(ticker['lastPrice']) * usd_to_cad,
                    'change_percent': float(ticker['priceChangePercent']),
                    'high_24h': float(ticker['highPrice']) * usd_to_cad,
                    'low_24h': float(ticker['lowPrice']) * usd_to_cad,
                    'volume': float(ticker['volume']),
                    'usd_to_cad_rate': usd_to_cad
                }
        
        return prices_data
    except Exception as e:
        logger.error(f"Error fetching crypto prices from Binance: {e}")
        return None


def format_price_message(prices_data):
    """Format the price data into a readable message"""
    if not prices_data:
        return "❌ Unable to fetch cryptocurrency prices at this time."
    
    # Get USD to CAD rate from the first entry
    usd_to_cad = next(iter(prices_data.values()))['usd_to_cad_rate']
    
    message = "💰 *Daily Crypto Update (CAD)*\n\n"
    
    for symbol, data in prices_data.items():
        price = data['price']
        change = data['change_percent']
        high = data['high_24h']
        low = data['low_24h']
        
        # Get display name
        crypto_name = CRYPTO_NAMES.get(symbol, symbol.replace('USDT', ''))
        
        # Format change with emoji
        if change > 0:
            change_emoji = "📈"
            change_sign = "+"
        else:
            change_emoji = "📉"
            change_sign = ""
        
        message += f"{change_emoji} *{crypto_name}*\n"
        message += f"   Price: ${price:,.2f} CAD\n"
        message += f"   24h Change: {change_sign}{change:.2f}%\n"
        message += f"   High: ${high:,.2f} | Low: ${low:,.2f}\n\n"
    
    message += f"_Exchange rate: 1 USD = {usd_to_cad:.4f} CAD_"
    
    return message


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command"""
    chat_id = update.effective_chat.id
    subscribed_users.add(chat_id)
    
    await update.message.reply_text(
        f"👋 Welcome to Binance Crypto Price Bot!\n\n"
        f"You'll receive daily crypto updates in CAD at {DAILY_TIME} Toronto time (EST/EDT).\n\n"
        f"Tracking: Bitcoin & Ethereum\n\n"
        f"Commands:\n"
        f"/start - Subscribe to daily updates\n"
        f"/stop - Unsubscribe from updates\n"
        f"/prices - Get current prices now\n"
        f"/help - Show this message"
    )


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /stop command"""
    chat_id = update.effective_chat.id
    if chat_id in subscribed_users:
        subscribed_users.remove(chat_id)
        await update.message.reply_text("👋 You've been unsubscribed from daily updates.")
    else:
        await update.message.reply_text("You're not currently subscribed.")


async def prices(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /prices command - send prices immediately"""
    await update.message.reply_text("Fetching current prices from Binance...")
    
    prices_data = get_crypto_prices()
    message = format_price_message(prices_data)
    
    await update.message.reply_text(message, parse_mode='Markdown')


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command"""
    tracked_cryptos = [CRYPTO_NAMES.get(pair, pair.replace('USDT', '')) for pair in CRYPTO_PAIRS]
    
    await update.message.reply_text(
        f"*Binance Crypto Price Bot Help*\n\n"
        f"📊 Tracked cryptocurrencies:\n"
        f"{', '.join(tracked_cryptos)}\n\n"
        f"⏰ Daily update time: {DAILY_TIME} Toronto time (EST/EDT)\n\n"
        f"Commands:\n"
        f"/start - Subscribe to daily updates\n"
        f"/stop - Unsubscribe from updates\n"
        f"/prices - Get current prices now\n"
        f"/help - Show this message\n\n"
        f"💵 All prices shown in CAD\n"
        f"Data source: Binance API",
        parse_mode='Markdown'
    )


async def send_daily_update(application):
    """Send daily crypto updates to all subscribed users"""
    logger.info(f"Sending daily update to {len(subscribed_users)} users")
    
    prices_data = get_crypto_prices()
    message = format_price_message(prices_data)
    
    for chat_id in list(subscribed_users):
        try:
            await application.bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Error sending message to {chat_id}: {e}")


def main():
    """Start the bot"""
    # Create the Application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("stop", stop))
    application.add_handler(CommandHandler("prices", prices))
    application.add_handler(CommandHandler("help", help_command))
    
    # Set up scheduler for daily updates with Toronto timezone
    scheduler = AsyncIOScheduler(timezone=TIMEZONE)
    toronto_tz = pytz.timezone(TIMEZONE)
    hour, minute = map(int, DAILY_TIME.split(':'))
    
    scheduler.add_job(
        send_daily_update,
        trigger=CronTrigger(hour=hour, minute=minute, timezone=toronto_tz),
        args=[application],
        id='daily_crypto_update'
    )
    
    scheduler.start()
    
    logger.info(f"Bot started! Daily updates scheduled for {DAILY_TIME} Toronto time ({TIMEZONE})")
    logger.info(f"Tracking pairs: {', '.join(CRYPTO_PAIRS)}")
    
    # Start the bot
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
