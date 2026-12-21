# Bot de turnos – Working Holiday Austria (Buenos Aires)

Revisa cada ~5 minutos https://appointment.bmeia.gv.at y te avisa por Telegram
cuando aparece algún turno. Solo avisa: el turno lo sacás vos a mano.

## 1. Crear el bot de Telegram
1. En Telegram abrí **@BotFather** → `/newbot` → elegí nombre y usuario.
2. Copiá el **token** que te da (algo como `123456:ABC...`).
3. Abrí tu bot nuevo y mandale cualquier mensaje ("hola").
4. En el navegador abrí `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`
   y buscá `"chat":{"id":NÚMERO` → ese número es tu **chat id**.

## 2. Subirlo a GitHub (gratis)
1. Creá una cuenta en github.com y un repositorio **público** nuevo
   (los repos públicos tienen minutos ilimitados en Actions).
2. Subí todos los archivos de esta carpeta, respetando `.github/workflows/check.yml`.
3. En el repo: **Settings → Secrets and variables → Actions → New repository secret**:
   - `TELEGRAM_TOKEN` = el token del paso 1
   - `TELEGRAM_CHAT_ID` = tu chat id

## 3. Probarlo
Pestaña **Actions → Revisar turnos → Run workflow**, tildá **test** y ejecutá.
Te tiene que llegar a Telegram una captura de la página final y un "✅ Bot funcionando".
Si la captura no es la de Working Holiday / 1 persona, o llega un error, mandámelo y lo ajusto.

## Notas
- Si hay turnos, el aviso se repite cada 5 min hasta que se agoten.
- Una vez por día (~9:00) manda "sigo revisando" para que sepas que está vivo.
- GitHub pausa los workflows programados si el repo está 60 días sin actividad.
- Si falla seguido, GitHub te manda un mail de "workflow failed".
- También corre en tu compu: `pip install -r requirements.txt && playwright install chromium`
  y `TELEGRAM_TOKEN=... TELEGRAM_CHAT_ID=... python bot.py`.
