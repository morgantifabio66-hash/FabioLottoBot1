#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import math
import itertools
from datetime import datetime
from typing import List, Tuple, Dict, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from fpdf import FPDF

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# ====== ENV ======
BOT_TOKEN = os.environ.get("BOT_TOKEN")  # obbligatorio (anche per locale: il launcher lo imposta)
WEBHOOK_BASE = os.environ.get("WEBHOOK_BASE")  # opzionale
WEBHOOK_PATH = os.environ.get("WEBHOOK_PATH", "/webhook")  # opzionale
PORT = int(os.environ.get("PORT", "8000"))

if not BOT_TOKEN:
    raise RuntimeError("Missing BOT_TOKEN env var. Impostalo su Render (Environment) o usa il launcher locale.")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "storico.csv")
LOGO_FILE = os.path.join(BASE_DIR, "logo.png")
REPORT_FILE = os.path.join(BASE_DIR, "report.pdf")

RUOTE = [
    "Bari", "Cagliari", "Firenze", "Genova", "Milano", "Napoli",
    "Palermo", "Roma", "Torino", "Venezia", "Nazionale",
]

TOP_N = 10
DEFAULT_PROB_TARGET = 0.5  # 50%

# =============================
# I/O DATI
# =============================
def salva_estrazione(ruota: str, numeri: List[int]) -> None:
    df = pd.DataFrame([{
        "data": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "ruota": ruota.strip(),
        "numeri": ",".join(map(str, numeri)),
    }])
    write_header = not os.path.exists(DATA_FILE)
    df.to_csv(DATA_FILE, mode="a" if not write_header else "w", index=False, header=write_header)

def leggi_storico() -> pd.DataFrame:
    if os.path.exists(DATA_FILE):
        try:
            return pd.read_csv(DATA_FILE)
        except Exception:
            return pd.DataFrame(columns=["data", "ruota", "numeri"])
    return pd.DataFrame(columns=["data", "ruota", "numeri"])

# Util: ordina e normalizza le estrazioni per ruota
def draw_list_per_ruota(ruota: str) -> List[Tuple[datetime, List[int]]]:
    df = leggi_storico()
    if df.empty:
        return []
    df = df[df["ruota"].str.lower() == ruota.lower()].copy()
    if df.empty:
        return []

    def _parse_date(s: str) -> datetime:
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"):
            try:
                return datetime.strptime(str(s), fmt)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(str(s))
        except Exception:
            return datetime.fromtimestamp(0)

    df["__dt"] = df["data"].apply(_parse_date)
    df = df.sort_values("__dt", ascending=True)

    out: List[Tuple[datetime, List[int]]] = []
    for row in df.itertuples(index=False):
        nums = []
        for x in str(row.numeri).replace(";", ",").replace(" ", ",").split(","):
            x = x.strip()
            if not x:
                continue
            try:
                n = int(x)
                if 1 <= n <= 90:
                    nums.append(n)
            except Exception:
                continue
        if nums:
            out.append((getattr(row, "__dt"), sorted(set(nums))))
    return out

# =============================
# STATISTICHE NUMERI
# =============================
def number_frequencies(ruota: str) -> List[Tuple[int, int]]:
    pairs = draw_list_per_ruota(ruota)
    draws = [d for _, d in pairs]
    freq: Dict[int, int] = {i: 0 for i in range(1, 91)}
    for d in draws:
        for n in d:
            freq[n] += 1
    return sorted(freq.items(), key=lambda x: (-x[1], x[0]))

def number_delays(ruota: str) -> List[Tuple[int, Optional[int]]]:
    pairs = draw_list_per_ruota(ruota)
    draws = [d for _, d in pairs]
    last_seen: Dict[int, Optional[int]] = {i: None for i in range(1, 91)}
    for idx, d in enumerate(draws):
        for n in d:
            last_seen[n] = idx
    total = len(draws)
    delays: List[Tuple[int, Optional[int]]] = []
    for n in range(1, 91):
        delays.append((n, None if last_seen[n] is None else total - 1 - last_seen[n]))
    def _key(item):
        num, delay = item
        return (delay is not None, -(delay or -10**9), num)
    return sorted(delays, key=_key)

# =============================
# STATISTICHE COMBINAZIONI
# =============================
def k_from_label(label: str) -> int:
    return {"ambo": 2, "terno": 3, "quaterna": 4, "cinquina": 5}[label]

def combinations_frequency(ruota: str, comb_label: str) -> List[Tuple[Tuple[int, ...], int]]:
    k = k_from_label(comb_label)
    pairs = draw_list_per_ruota(ruota)
    draws = [d for _, d in pairs]
    counter: Dict[Tuple[int, ...], int] = {}
    for d in draws:
        if len(d) < k:
            continue
        for combo in itertools.combinations(sorted(d), k):
            counter[combo] = counter.get(combo, 0) + 1
    return sorted(counter.items(), key=lambda x: (-x[1], x[0]))

# =============================
# CO-OCCORRENZE (per suggerimenti)
# =============================
def co_partner_counts(ruota: str, seed: List[int]) -> Dict[int, int]:
    pairs = draw_list_per_ruota(ruota)
    draws = [d for _, d in pairs]
    seed_set = set(seed)
    counter: Dict[int, int] = {}
    for d in draws:
        s = set(d)
        if seed_set.issubset(s):
            for x in s - seed_set:
                counter[x] = counter.get(x, 0) + 1
    return dict(sorted(counter.items(), key=lambda x: (-x[1], x[0])))

def top_ruote_for_numbers(nums: List[int], max_ruote: int = 3) -> List[Tuple[str, int]]:
    results: List[Tuple[str, int]] = []
    for r in RUOTE:
        pairs = draw_list_per_ruota(r)
        draws = [d for _, d in pairs]
        count = 0
        nset = set(nums)
        for d in draws:
            s = set(d)
            if len(nums) == 1:
                if nums[0] in s:
                    count += 1
            else:
                if nset.issubset(s):
                    count += 1
        results.append((r, count))
    results.sort(key=lambda x: (-x[1], x[0]))
    return [x for x in results if x[1] > 0][:max_ruote]

# =============================
# STIMA GIOCATE
# =============================
def single_draw_success_prob(comb_label: str) -> float:
    from math import comb
    k = k_from_label(comb_label)
    total = comb(90, 5)
    success = comb(90 - k, 5 - k)
    return success / total

def plays_for_probability(p_single: float, target: float = 0.5) -> int:
    if p_single <= 0 or target <= 0:
        return 10**9
    n = math.log(1 - target) / math.log(1 - p_single)
    return max(1, math.ceil(n))

# =============================
# REPORT PDF
# =============================
def genera_report() -> None:
    df = leggi_storico()
    pdf = FPDF()
    pdf.add_page()
    if os.path.exists(LOGO_FILE):
        try:
            pdf.image(LOGO_FILE, 10, 8, 33)
        except Exception:
            pass
    pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 10, "Report FabioLottoBot", ln=True, align="C")
    pdf.ln(10)

    if df.empty:
        pdf.set_font("Arial", "", 12)
        pdf.cell(0, 10, "Nessun dato disponibile.", ln=True)
    else:
        pdf.set_font("Arial", "", 12)
        pdf.cell(0, 10, f"Estr. registrate: {len(df)}", ln=True)
        freq: Dict[int, int] = {}
        for nums in df["numeri"]:
            try:
                for n in map(int, str(nums).split(",")):
                    freq[n] = freq.get(n, 0) + 1
            except ValueError:
                continue
        if freq:
            keys = sorted(freq.keys())
            values = [freq[k] for k in keys]
            plt.figure(figsize=(10, 5))
            plt.bar(keys, values)
            plt.title("Frequenza numeri")
            plt.xlabel("Numero")
            plt.ylabel("Occorrenze")
            plt.tight_layout()
            img_path = os.path.join(BASE_DIR, "grafico_tmp.png")
            plt.savefig(img_path)
            plt.close()
            try:
                pdf.image(img_path, x=10, y=None, w=180)
            except Exception:
                pass
            try:
                os.remove(img_path)
            except OSError:
                pass
    pdf.output(REPORT_FILE)

# =============================
# ANALISI ULTIME 5 + COMMENTO
# =============================
def analisi_ultime_5(ruota: str) -> str:
    pairs = draw_list_per_ruota(ruota)
    if len(pairs) < 5:
        return "⚠️ Servono almeno 5 estrazioni registrate per la ruota *{}*.".format(ruota)

    lines: List[str] = [f"🔍 *Analisi ultime 5 estrazioni* — Ruota *{ruota}*"]
    hits_total_freq = 0
    hits_total_delay = 0

    last5 = pairs[-5:]  # [(dt, [nums])]

    def fmt_dt(dt: datetime) -> str:
        return dt.strftime("%Y-%m-%d %H:%M")

    for (dt, nums_draw) in last5:
        # Storico PRIMA di questa estrazione
        upto_pairs = [p for p in pairs if p[0] < dt]
        draws_before = [d for _, d in upto_pairs]
        if not draws_before:
            lines.append(f"— {fmt_dt(dt)} → (nessun storico precedente per una previsione)")
            continue

        # Top5 frequenti
        freq_counts: Dict[int, int] = {i: 0 for i in range(1, 91)}
        for d in draws_before:
            for n in d:
                freq_counts[n] += 1
        top5_freq = [n for n, c in sorted(freq_counts.items(), key=lambda x: (-x[1], x[0]))[:5]]

        # Top5 ritardi
        last_seen: Dict[int, Optional[int]] = {i: None for i in range(1, 91)}
        for j, d in enumerate(draws_before):
            for n in d:
                last_seen[n] = j
        total_prev = len(draws_before)
        delays: List[Tuple[int, int]] = []
        for n in range(1, 91):
            if last_seen[n] is None:
                delay_val = total_prev
            else:
                delay_val = total_prev - 1 - last_seen[n]
            delays.append((n, delay_val))
        top5_delay = [n for n, d in sorted(delays, key=lambda x: (-x[1], x[0]))[:5]]

        s_draw = set(nums_draw)
        hit_freq = len(s_draw.intersection(top5_freq))
        hit_delay = len(s_draw.intersection(top5_delay))
        hits_total_freq += hit_freq
        hits_total_delay += hit_delay

        # combinazioni suggerite dai frequenti
        combo_comment = ""
        if len(top5_freq) >= 2:
            ambo = set(top5_freq[:2])
            combo_comment += f" | ambo {sorted(list(ambo))}: {'✅' if ambo.issubset(s_draw) else '—'}"
        if len(top5_freq) >= 3:
            terno = set(top5_freq[:3])
            combo_comment += f" | terno {sorted(list(terno))}: {'✅' if terno.issubset(s_draw) else '—'}"

        lines.append(f"— {fmt_dt(dt)} → estratti {nums_draw} | colpiti: freq {hit_freq}, ritardi {hit_delay}{combo_comment}")

    lines.append("")
    lines.append(f"📌 *Sintesi*: su 5 estrazioni — colpi totali da 'frequenti': {hits_total_freq}, da 'ritardatari': {hits_total_delay}.")
    lines.append("_Nota: è un controllo ex-post su regole semplici; non garantisce risultati futuri._")
    return "\n".join(lines)

# =============================
# UI – Tastiere
# =============================
def kb(rows: list[list[str]], prefix: str = "") -> InlineKeyboardMarkup:
    keyboard = []
    for r in rows:
        row = []
        for label in r:
            row.append(InlineKeyboardButton(label, callback_data=f"{prefix}{label}"))
        keyboard.append(row)
    return InlineKeyboardMarkup(keyboard)

def ruote_keyboard(prefix: str) -> InlineKeyboardMarkup:
    labels = RUOTE
    rows = [labels[i:i+3] for i in range(0, len(labels), 3)]
    rows.append(["⬅️ Indietro"])
    return kb(rows, prefix=prefix)

# =============================
# UI – Menu & Callback
# =============================
async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE, edit: bool = False):
    text = (
        "📊 **FabioLottoBot – Menu**\n\n"
        "Scegli cosa vuoi analizzare:\n"
        "• Numeri → ritardatari / frequenti (con suggerimenti)\n"
        "• Combinazioni → frequenti / rare (ambo/terno/quaterna/cinquina)\n"
        "• 🎯 Giocate per probabilità (30/50/70%)\n"
        "• 🔍 Analisi ultime 5 estrazioni + commento\n"
        "• 💡 /consiglio <numeri...> [ruota]\n\n"
        "_Prima carica dati con /inserisci._"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔢 Numeri ritardatari", callback_data="action:numbers_ritardo")],
        [InlineKeyboardButton("📈 Numeri frequenti", callback_data="action:numbers_freq")],
        [InlineKeyboardButton("🧩 Combinazioni frequenti", callback_data="action:comb_freq")],
        [InlineKeyboardButton("🧩 Combinazioni rare", callback_data="action:comb_rare")],
        [InlineKeyboardButton("🎯 Giocate per probabilità", callback_data="action:prob")],
        [InlineKeyboardButton("🔍 Analisi ultime 5", callback_data="action:analysis5")],
    ])
    if edit and update.callback_query:
        await update.callback_query.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)
    else:
        await update.effective_chat.send_message(text, parse_mode="Markdown", reply_markup=keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_main_menu(update, context)

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await start(update, context)

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_main_menu(update, context)

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    data = q.data or ""
    u = context.user_data

    if data in ("⬅️ Indietro", "back:main"):
        u.clear()
        await show_main_menu(update, context, edit=True)
        return

    if data.startswith("action:"):
        action = data.split(":", 1)[1]
        u.clear()
        u["action"] = action
        await q.edit_message_text(
            "Seleziona la **ruota**:",
            parse_mode="Markdown",
            reply_markup=ruote_keyboard(prefix="ruota:")
        )
        return

    if data.startswith("ruota:"):
        ruota = data.split(":", 1)[1]
        if ruota == "⬅️ Indietro":
            await show_main_menu(update, context, edit=True)
            return
        u["ruota"] = ruota
        action = u.get("action")
        if action in ("numbers_ritardo", "numbers_freq"):
            await handle_numbers(update, context)
        elif action in ("comb_freq", "comb_rare"):
            await ask_comb_type(update, context)
        elif action == "prob":
            await ask_comb_type(update, context, for_probability=True)
        elif action == "analysis5":
            await handle_analysis5(update, context)
        return

    if data.startswith("combtype:"):
        comb = data.split(":", 1)[1]
        u["comb"] = comb
        action = u.get("action")
        if action in ("comb_freq", "comb_rare"):
            await handle_combinations(update, context)
        elif action == "prob":
            await handle_probability(update, context)
        return

    if data.startswith("probset:"):
        try:
            target = float(data.split(":", 1)[1])
        except Exception:
            target = DEFAULT_PROB_TARGET
        u["prob_target"] = target
        await handle_probability(update, context)
        return

async def ask_comb_type(update: Update, context: ContextTypes.DEFAULT_TYPE, for_probability: bool=False):
    q = update.callback_query
    u = context.user_data
    ruota = u.get("ruota", "")
    title = "Scegli il tipo di **combinazione**:" if not for_probability else "Per la stima, scegli la **combinazione**:"
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Ambo", callback_data="combtype:ambo"),
            InlineKeyboardButton("Terno", callback_data="combtype:terno"),
        ],
        [
            InlineKeyboardButton("Quaterna", callback_data="combtype:quaterna"),
            InlineKeyboardButton("Cinquina", callback_data="combtype:cinquina"),
        ],
        [InlineKeyboardButton("⬅️ Indietro", callback_data="back:main")],
    ])
    await q.edit_message_text(
        f"Ruota: *{ruota}*\n{title}",
        parse_mode="Markdown",
        reply_markup=keyboard,
    )

# =============================
# HANDLERS DI CONTENUTO
# =============================
async def handle_numbers(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    u = context.user_data
    ruota = u.get("ruota", "")
    action = u.get("action")

    if action == "numbers_freq":
        freq = number_frequencies(ruota)[:TOP_N]
        lines = [f"📈 *Numeri più frequenti* – Ruota *{ruota}* (top {TOP_N})"]
        for n, c in freq:
            lines.append(f"• {n:>2} — {c} occorrenze")
        top3 = [n for n, _ in freq[:3]]
        if len(top3) >= 2:
            sug = [f"Prova ambo: {top3[0]}-{top3[1]}"]
            if len(top3) >= 3:
                sug.append(f"Prova terno: {top3[0]}-{top3[1]}-{top3[2]}")
            lines.append("\n💡 Suggerimento: " + " • ".join(sug))
    else:
        delays = number_delays(ruota)[:TOP_N]
        lines = [f"⏳ *Numeri ritardatari* – Ruota *{ruota}* (top {TOP_N})"]
        for n, d in delays:
            if d is None:
                lines.append(f"• {n:>2} — mai uscito nei tuoi dati")
            else:
                lines.append(f"• {n:>2} — ritardo: {d} estrazioni")
        try:
            top_delay = [n for n, _ in delays[:2]]
            mfreq = number_frequencies(ruota)[0][0]
            if len(top_delay) == 2:
                lines.append(f"\n💡 Suggerimento: ambo {top_delay[0]}-{top_delay[1]} e terno {top_delay[0]}-{top_delay[1]}-{mfreq} su *{ruota}*")
        except Exception:
            pass

    text = "\n".join(lines) + "\n\n_Nota: statistiche storiche non garantiscono risultati futuri._"
    await q.edit_message_text(
        text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Indietro", callback_data="back:main")]])
    )

async def handle_combinations(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    u = context.user_data
    ruota = u.get("ruota", "")
    comb = u.get("comb", "ambo")
    want_freq = (u.get("action") == "comb_freq")

    combos = combinations_frequency(ruota, comb)
    if not combos:
        await q.edit_message_text(
            f"Per la ruota *{ruota}* non ho combinazioni {comb} nei tuoi dati.",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Indietro", callback_data="back:main")]])
        )
        return

    if want_freq:
        show = combos[:TOP_N]
        title = f"🧩 *{comb.capitalize()} più frequenti* – Ruota *{ruota}*"
        advice = "💡 Suggerimento: valuta le prime combinazioni elencate su questa ruota."
    else:
        minc = combos[-1][1]
        rares = [c for c in combos if c[1] == minc]
        show = rares[:TOP_N]
        title = f"🧩 *{comb.capitalize()} più rari* – Ruota *{ruota}*"
        advice = "💡 Suggerimento: combinazioni rare = rischio alto; gioca poco e responsabilmente."

    lines = [f"{title} (top {len(show)})"]
    for tup, c in show:
        lines.append(f"• {', '.join(map(str, tup))} — {c} occorrenze")
    lines.append("\n" + advice)
    text = "\n".join(lines) + "\n\n_Le frequenze si riferiscono solo al tuo storico._"

    await q.edit_message_text(
        text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Indietro", callback_data="back:main")]])
    )

async def handle_probability(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    u = context.user_data
    comb = u.get("comb", "ambo")
    ruota = u.get("ruota", "")
    target = float(u.get("prob_target", DEFAULT_PROB_TARGET))

    p = single_draw_success_prob(comb)
    n_target = plays_for_probability(p, target=target)

    text = (
        f"🎯 *Giocate per probabilità target*\n"
        f"Ruota: *{ruota}* — Combinazione: *{comb}*\n"
        f"Probabilità teorica per UNA giocata: *{p:.10f}*\n"
        f"Giocate stimate per ~{int(target*100)}% di almeno una presa: *{n_target}*\n\n"
        f"_Nessuna garanzia di vincita; le estrazioni sono indipendenti._"
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Cambia soglia 30%", callback_data="probset:0.3"),
            InlineKeyboardButton("50%", callback_data="probset:0.5"),
            InlineKeyboardButton("70%", callback_data="probset:0.7"),
        ],
        [InlineKeyboardButton("⬅️ Indietro", callback_data="back:main")],
    ])

    await q.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)

async def handle_analysis5(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    u = context.user_data
    ruota = u.get("ruota", "")
    text = analisi_ultime_5(ruota)
    await q.edit_message_text(
        text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Indietro", callback_data="back:main")]])
    )

# =============================
# /consiglio – suggerimenti su numeri indicati
# =============================
def format_combo(t: Tuple[int, ...]) -> str:
    return "-".join(map(str, t))

async def consiglio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text(
            "Uso: /consiglio <numeri...> [ruota]\n"
            "Esempi: /consiglio 13   |   /consiglio 13 27   |   /consiglio 13 Roma"
        )
        return

    nums: List[int] = []
    ruota_arg: Optional[str] = None
    tokens = [t.strip(",") for t in context.args]
    for t in tokens:
        tl = t.capitalize()
        if tl in RUOTE:
            ruota_arg = tl
            continue
        try:
            n = int(t)
            if 1 <= n <= 90:
                nums.append(n)
        except ValueError:
            continue
    nums = sorted(set(nums))
    if not nums:
        await update.message.reply_text("Inserisci almeno un numero tra 1 e 90.")
        return

    if not ruota_arg:
        ruota_arg = context.user_data.get("ruota")

    lines: List[str] = [f"💡 *Consigli di gioco* per {', '.join(map(str, nums))}"]
    considered_ruote: List[str] = []
    if ruota_arg:
        considered_ruote.append(ruota_arg)
    else:
        top = top_ruote_for_numbers(nums, max_ruote=3)
        considered_ruote = [r for r, c in top] or RUOTE[:3]
        if top:
            lines.append("Ruote suggerite (storico): " +
                         ", ".join([f"{r} (x{c})" for r, c in top]))

    for r in considered_ruote:
        partners = co_partner_counts(r, nums)
        partner_list = list(partners.keys())
        sug_ambo: List[Tuple[int, ...]] = []
        sug_terno: List[Tuple[int, ...]] = []
        sug_qua: List[Tuple[int, ...]] = []
        sug_cinq: List[Tuple[int, ...]] = []

        base = nums[:]
        if not partner_list:
            partner_list = [n for n, _ in number_frequencies(r)[:5]]

        if len(base) == 1 and partner_list:
            sug_ambo.append(tuple(sorted([base[0], partner_list[0]])))
        elif len(base) >= 2:
            sug_ambo.append(tuple(sorted(base[:2])))

        if len(base) == 1 and len(partner_list) >= 2:
            sug_terno.append(tuple(sorted([base[0], partner_list[0], partner_list[1]])))
        elif len(base) == 2 and len(partner_list) >= 1:
            sug_terno.append(tuple(sorted([base[0], base[1], partner_list[0]])))
        elif len(base) >= 3:
            sug_terno.append(tuple(sorted(base[:3])))

        need = 4 - len(base)
        if need > 0 and len(partner_list) >= need:
            sug_qua.append(tuple(sorted(base + partner_list[:need])))
        elif len(base) >= 4:
            sug_qua.append(tuple(sorted(base[:4])))

        need = 5 - len(base)
        if need > 0 and len(partner_list) >= need:
            sug_cinq.append(tuple(sorted(base + partner_list[:need])))
        elif len(base) >= 5:
            sug_cinq.append(tuple(sorted(base[:5])))

        lines.append(f"\n• Ruota *{r}*")
        if sug_ambo:
            lines.append("  Ambo: " + ", ".join(format_combo(t) for t in sug_ambo))
        if sug_terno:
            lines.append("  Terno: " + ", ".join(format_combo(t) for t in sug_terno))
        if sug_qua:
            lines.append("  Quaterna: " + ", ".join(format_combo(t) for t in sug_qua))
        if sug_cinq:
            lines.append("  Cinquina: " + ", ".join(format_combo(t) for t in sug_cinq))

    lines.append("\n_Consigli basati solo sul tuo storico; nessuna garanzia di esito._")
    text = "\n".join(lines)
    await update.message.reply_text(text, parse_mode="Markdown")

# =============================
# COMANDI CLASSICI
# =============================
async def inserisci(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.message.reply_text(
            "Uso: /inserisci <ruota> <n1 n2 n3 n4 n5>\nEsempio: /inserisci Roma 1 2 3 4 5"
        )
        return
    ruota = context.args[0].capitalize()
    if ruota not in RUOTE:
        await update.message.reply_text(f"⚠️ Ruota non valida. Scegli tra: {', '.join(RUOTE)}")
        return
    numeri_input = " ".join(context.args[1:]).replace(",", " ")
    numeri: List[int] = []
    for token in numeri_input.split():
        try:
            n = int(token)
            if 1 <= n <= 90:
                numeri.append(n)
            else:
                raise ValueError
        except ValueError:
            await update.message.reply_text(f"⚠️ '{token}' non è un numero valido (1–90).")
            return
    numeri = sorted(set(numeri))
    if len(numeri) != 5:
        await update.message.reply_text("⚠️ Devi indicare esattamente 5 numeri distinti (1–90).")
        return
    salva_estrazione(ruota, numeri)
    await update.message.reply_text(
        f"✅ Estrazione salvata! Ruota: {ruota}, Numeri: {', '.join(map(str, numeri))}\n"
        "Usa /menu per statistiche e consigli."
    )

async def ritardi_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 1:
        await update.message.reply_text("Uso: /ritardi <ruota> [N=10]")
        return
    ruota = context.args[0].capitalize()
    topn = int(context.args[1]) if len(context.args) >= 2 else TOP_N
    items = number_delays(ruota)[:topn]
    if not items:
        await update.message.reply_text(f"Nessun dato per la ruota {ruota}.")
        return
    lines = [f"⏳ Ritardatari – Ruota {ruota} (top {topn})"]
    for n, d in items:
        if d is None:
            lines.append(f"• {n:>2} — mai uscito nei tuoi dati")
        else:
            lines.append(f"• {n:>2} — ritardo: {d} estrazioni")
    lines.append("\n💡 Suggerimento: prova ambo coi primi due; per terno aggiungi il più frequente della ruota.")
    await update.message.reply_text("\n".join(lines))

async def report(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    genera_report()
    if os.path.exists(REPORT_FILE):
        try:
            with open(REPORT_FILE, "rb") as pdf_file:
                await update.message.reply_document(pdf_file)
        except Exception:
            await update.message.reply_text("❌ Errore durante l'invio del report.")
    else:
        await update.message.reply_text("⚠️ Nessun report disponibile.")

# =============================
# MAIN
# =============================
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CommandHandler("inserisci", inserisci))
    app.add_handler(CommandHandler("ritardi", ritardi_cmd))
    app.add_handler(CommandHandler("report", report))
    app.add_handler(CommandHandler("consiglio", consiglio))

    app.add_handler(CallbackQueryHandler(on_button))

    # AUTO: webhook se WEBHOOK_BASE c'è; altrimenti polling (più semplice)
    if WEBHOOK_BASE:
        url = WEBHOOK_BASE.rstrip("/") + WEBHOOK_PATH
        print(f"[AUTO] Avvio in modalità WEBHOOK su {url}")
        app.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path=WEBHOOK_PATH,
            webhook_url=url,
            drop_pending_updates=True,
        )
    else:
        print("[AUTO] Avvio in modalità POLLING (WEBHOOK_BASE non impostato)")
        app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
