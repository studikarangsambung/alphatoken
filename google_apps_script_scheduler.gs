/**
 * AlphaToken Cloud Scheduler (Google Apps Script)
 * ------------------------------------------------
 * Memicu GitHub Actions `workflow_dispatch` secara akurat di zona waktu Asia/Jakarta (WIB)
 * untuk mengatasi keterlambatan antrean cron gratis GitHub (`on: schedule` bisa telat 13-22 jam).
 *
 * Cara Pasang (1x setup, jalan 24/7 gratis di server Google tanpa laptop menyala):
 * 1. Buka Google Sheets AlphaToken -> menu Ekstensi -> Apps Script.
 * 2. Hapus kode bawaan, tempel seluruh file ini, lalu klik Save.
 * 3. Buka Project Settings (ikon gir) -> Script Properties -> Add script property:
 *    - Property: GH_TOKEN
 *    - Value: GitHub Personal Access Token (Fine-grained: izin Actions Read & Write khusus repo alphatoken)
 * 4. Kembali ke Editor -> pilih fungsi `setupAlphaTokenTriggers` di dropdown atas -> klik Run (izinkan akses).
 * 5. (Opsional) Pilih `testDispatchMorningNow` -> Run untuk tes langsung.
 */

const GH_OWNER = "studikarangsambung";
const GH_REPO = "alphatoken";
const GH_WORKFLOW = "alphatoken_autonomous.yml";
const GH_REF = "main";

function dispatchAlphaToken(mode, notifyTelegram, notifyType) {
  const token = PropertiesService.getScriptProperties().getProperty("GH_TOKEN");
  if (!token) {
    throw new Error("Script Property 'GH_TOKEN' belum diisi di Project Settings.");
  }

  const url =
    "https://api.github.com/repos/" +
    GH_OWNER +
    "/" +
    GH_REPO +
    "/actions/workflows/" +
    GH_WORKFLOW +
    "/dispatches";

  const payload = {
    ref: GH_REF,
    inputs: {
      mode: String(mode || "all"),
      notify_telegram: String(notifyTelegram || "true"),
      notify_type: String(notifyType || "auto"),
    },
  };

  const res = UrlFetchApp.fetch(url, {
    method: "post",
    contentType: "application/json",
    headers: {
      Authorization: "Bearer " + token,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    payload: JSON.stringify(payload),
    muteHttpExceptions: true,
  });

  const code = res.getResponseCode();
  const body = res.getContentText();
  if (code === 204) {
    Logger.log(
      "OK (HTTP 204): dispatched mode=" +
        mode +
        ", notify_telegram=" +
        notifyTelegram +
        ", notify_type=" +
        notifyType
    );
  } else {
    throw new Error("GitHub dispatch failed HTTP " + code + ": " + body);
  }
}

// 1. Pagi 07:30 WIB: Evaluasi PnL 24J + Watchlist Pra-Asia -> Kirim Telegram
function triggerMorningEvaluate() {
  dispatchAlphaToken("all", "true", "evaluate");
}

// 2. Sore 18:15 WIB: Screening Utama Multi-Chain & REKU -> Kirim Telegram
function triggerEveningScreen() {
  dispatchAlphaToken("screen", "true", "screen");
}

// 3. Malam 23:45 WIB: Refresh Web & CSV Senyap tanpa Telegram
function triggerNightQuietRefresh() {
  dispatchAlphaToken("screen", "false", "auto");
}

// 4. Minggu 20:00 WIB: Rapor Rekap Mingguan 7 Hari -> Kirim Telegram
function triggerSundayWeeklyRecap() {
  dispatchAlphaToken("evaluate", "true", "weekly");
}

// Jalankan SEKALI untuk memasang semua jadwal otomatis WIB di server Google
function setupAlphaTokenTriggers() {
  const managedHandlers = [
    "triggerMorningEvaluate",
    "triggerEveningScreen",
    "triggerNightQuietRefresh",
    "triggerSundayWeeklyRecap",
  ];

  ScriptApp.getProjectTriggers().forEach(function (tr) {
    if (managedHandlers.indexOf(tr.getHandlerFunction()) !== -1) {
      ScriptApp.deleteTrigger(tr);
    }
  });

  ScriptApp.newTrigger("triggerMorningEvaluate")
    .timeBased()
    .everyDays(1)
    .atHour(7)
    .nearMinute(30)
    .inTimezone("Asia/Jakarta")
    .create();

  ScriptApp.newTrigger("triggerEveningScreen")
    .timeBased()
    .everyDays(1)
    .atHour(18)
    .nearMinute(15)
    .inTimezone("Asia/Jakarta")
    .create();

  ScriptApp.newTrigger("triggerNightQuietRefresh")
    .timeBased()
    .everyDays(1)
    .atHour(23)
    .nearMinute(45)
    .inTimezone("Asia/Jakarta")
    .create();

  ScriptApp.newTrigger("triggerSundayWeeklyRecap")
    .timeBased()
    .onWeekDay(ScriptApp.WeekDay.SUNDAY)
    .atHour(20)
    .nearMinute(0)
    .inTimezone("Asia/Jakarta")
    .create();

  Logger.log("Berhasil memasang 4 trigger WIB AlphaToken di Google Apps Script.");
}

// Tes 1-klik untuk memicu Evaluasi Pagi + Telegram sekarang
function testDispatchMorningNow() {
  triggerMorningEvaluate();
}
