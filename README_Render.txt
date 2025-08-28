INSTALLAZIONE SEMPLICE SU RENDER (principianti)
===============================================
1) Crea un repository su GitHub e carica TUTTI questi file.
2) Su render.com → New → Web Service → collega il repo.
   - Name: fabiolottobot   (URL: https://fabiolottobot.onrender.com)
   - Region: Frankfurt (EU)
   - Build Command:    pip install -r requirements.txt
   - Start Command:    python FabioLottoBot_auto.py
   - Plan: Free
3) Environment → Add SOLO:
   - BOT_TOKEN = <incolla il token del tuo bot @BotFather>
   (NON aggiungere WEBHOOK_BASE: parte subito in POLLING, più semplice)
4) Create Web Service → attendi LIVE → su Telegram invia /start.

(Facoltativo, per passare a WEBHOOK dopo che funziona)
- Aggiungi anche:
  WEBHOOK_BASE = https://fabiolottobot.onrender.com
  WEBHOOK_PATH = /webhook
  poi Manual Deploy → Clear build cache & deploy
