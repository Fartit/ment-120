"""
Крипто мониторинг рынка (CoinGecko API)

Часть 1: загрузка данных через requests с retry-декоратором
Часть 2: анализ — топ-3 роста/падения, макс. объём, суммарная капитализация
Часть 3: цветной вывод таблицей через rich
Часть 4: сохранение отчёта в crypto_report.json
"""

import json
import time
from datetime import datetime
from functools import wraps

import requests
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

API_URL = "https://api.coingecko.com/api/v3/coins/markets"

PARAMS = {
    "vs_currency": "usd",
    "order": "market_cap_desc",
    "per_page": 50,
    "page": 1,
}

REPORT_FILE = "crypto_report.json"

console = Console()


# ---------- Часть 1. Базовая загрузка ----------

def retry(max_attempts=3, delay=2):
    """Декоратор: повторяет функцию при ошибках сети (RequestException)."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except requests.exceptions.RequestException as e:
                    console.print(
                        f"[yellow]Попытка {attempt}/{max_attempts} не удалась: {e}[/yellow]"
                    )
                    if attempt == max_attempts:
                        raise
                    time.sleep(delay)

        return wrapper

    return decorator


@retry(max_attempts=3, delay=2)
def fetch_market_data():
    """Загружает топ-50 монет по капитализации с CoinGecko API."""
    response = requests.get(API_URL, params=PARAMS, timeout=15)
    response.raise_for_status()
    return response.json()


# ---------- Часть 2. Анализ данных ----------

def analyze(coins):
    """Находит лидеров роста/падения, монету с макс. объёмом и суммарную капитализацию."""
    with_change = [c for c in coins if c.get("price_change_percentage_24h") is not None]

    gainers = sorted(
        with_change, key=lambda c: c["price_change_percentage_24h"], reverse=True
    )[:3]
    losers = sorted(with_change, key=lambda c: c["price_change_percentage_24h"])[:3]

    max_volume_coin = max(coins, key=lambda c: c.get("total_volume") or 0)
    total_market_cap = sum(c.get("market_cap") or 0 for c in coins)

    return {
        "gainers": gainers,
        "losers": losers,
        "max_volume_coin": max_volume_coin,
        "total_market_cap": total_market_cap,
    }


# ---------- Часть 3. Красивый вывод с Rich ----------

def print_results(analysis):
    """Выводит результаты анализа в виде цветной таблицы."""

    def coin_label(c):
        return f"{c['name']} ({c['symbol'].upper()})"

    table = Table(title="Крипто мониторинг рынка — топ-3 за 24ч")
    table.add_column("#", justify="right", style="cyan")
    table.add_column("Монета", style="white")
    table.add_column("Цена, USD", justify="right")
    table.add_column("Изм. 24ч, %", justify="right")
    table.add_column("Результат", justify="center")

    for i, c in enumerate(analysis["gainers"], 1):
        change = c["price_change_percentage_24h"]
        table.add_row(
            str(i),
            coin_label(c),
            f"{c['current_price']:,.2f}",
            f"+{change:.2f}",
            "[green]Рост[/green]",
        )

    for i, c in enumerate(analysis["losers"], 1):
        change = c["price_change_percentage_24h"]
        table.add_row(
            str(i),
            coin_label(c),
            f"{c['current_price']:,.2f}",
            f"{change:.2f}",
            "[red]Падение[/red]",
        )

    console.print(table)

    mv = analysis["max_volume_coin"]
    console.print(
        f"\n[b]Макс. объём торгов (24ч):[/b] {coin_label(mv)} — "
        f"{mv['total_volume']:,.0f} USD"
    )
    console.print(
        f"[b]Суммарная капитализация 50 монет:[/b] "
        f"{analysis['total_market_cap']:,.0f} USD"
    )


# ---------- Часть 4. Сохранение отчёта ----------

def build_report(analysis, coins_count):
    """Формирует словарь отчёта по эталонной структуре."""

    def mover_info(c):
        return {
            "name": c["name"],
            "symbol": c["symbol"],
            "change_24h": round(c["price_change_percentage_24h"], 2),
        }

    mv = analysis["max_volume_coin"]
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_coins_analyzed": coins_count,
        "total_market_cap_usd": analysis["total_market_cap"],
        "top_gainers": [mover_info(c) for c in analysis["gainers"]],
        "top_losers": [mover_info(c) for c in analysis["losers"]],
        "highest_volume": {
            "name": mv["name"],
            "symbol": mv["symbol"],
            "volume_usd": mv["total_volume"],
        },
    }


def save_report(report, filename=REPORT_FILE):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=4)


def main():
    # Загрузка со спиннером (Части 1 и 3)
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=True,
        ) as progress:
            progress.add_task("Загрузка данных с CoinGecko...", total=None)
            coins = fetch_market_data()
    except requests.exceptions.RequestException as e:
        console.print(f"[red]Не удалось загрузить данные после 3 попыток: {e}[/red]")
        return

    if not coins:
        console.print("[red]API вернул пустой список монет.[/red]")
        return

    analysis = analyze(coins)
    print_results(analysis)

    report = build_report(analysis, coins_count=len(coins))
    save_report(report)
    console.print(f"\n[green]Отчёт сохранён в {REPORT_FILE}[/green]")


if __name__ == "__main__":
    main()
