const JSON_HEADERS = { "content-type": "application/json; charset=utf-8" };

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: JSON_HEADERS });
}

function sameSecret(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || !a || !b) return false;
  const enc = new TextEncoder();
  const aa = enc.encode(a);
  const bb = enc.encode(b);
  if (aa.length !== bb.length) return false;
  let diff = 0;
  for (let i = 0; i < aa.length; i++) diff |= aa[i] ^ bb[i];
  return diff === 0;
}

async function telegram(env, method, payload) {
  const response = await fetch(
    `https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`,
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  const result = await response.json().catch(() => null);
  if (!response.ok || !result?.ok) {
    // Never log request URLs or bot tokens.
    throw new Error(`Telegram ${method} request failed`);
  }
  return result.result;
}

async function answerCallback(env, callbackQueryId, text, showAlert = false) {
  try {
    await telegram(env, "answerCallbackQuery", {
      callback_query_id: callbackQueryId,
      text,
      show_alert: showAlert,
    });
  } catch {
    // The callback still must not cause an unauthenticated action.
  }
}

async function updateReviewMessage(env, callback, text) {
  const message = callback.message;
  if (!message?.chat?.id || !message?.message_id) return;
  try {
    await telegram(env, "editMessageText", {
      chat_id: message.chat.id,
      message_id: message.message_id,
      text,
      reply_markup: { inline_keyboard: [] },
    });
  } catch {
    // Keep the decision in D1 even if the preview message cannot be edited.
  }
}

function isValidProduct(product) {
  return product &&
    typeof product === "object" &&
    typeof product.name === "string" &&
    product.name.length > 0 &&
    product.name.length <= 300;
}

async function createPending(request, env) {
  const auth = request.headers.get("authorization") || "";
  if (!sameSecret(auth, `Bearer ${env.PENDING_API_SECRET}`)) {
    return json({ error: "Unauthorized" }, 401);
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return json({ error: "Invalid JSON" }, 400);
  }

  const id = String(body.id || "");
  const product = body.product;
  if (!/^[A-Za-z0-9_-]{8,64}$/.test(id) || !isValidProduct(product)) {
    return json({ error: "Invalid pending product payload" }, 400);
  }

  try {
    await env.DB.prepare(
      "INSERT INTO pending_products (id, product_json, status) VALUES (?, ?, 'pending')"
    ).bind(id, JSON.stringify(product)).run();
  } catch {
    return json({ error: "Could not save pending product; ID may already exist" }, 409);
  }

  return json({ ok: true, id }, 201);
}

async function handleCallback(update, env) {
  const callback = update.callback_query;
  if (!callback) return;

  const senderId = String(callback.from?.id ?? "");
  const chatId = String(callback.message?.chat?.id ?? "");
  const allowedUser = String(env.TELEGRAM_ADMIN_USER_ID || "");
  const allowedChat = String(env.TELEGRAM_ADMIN_CHAT_ID || "");

  if (!allowedUser || !allowedChat || senderId !== allowedUser || chatId !== allowedChat) {
    await answerCallback(env, callback.id, "You are not authorized to review products.", true);
    return;
  }

  const data = String(callback.data || "");
  const match = /^(approve|reject):([A-Za-z0-9_-]{8,64})$/.exec(data);
  if (!match) {
    await answerCallback(env, callback.id, "Invalid approval action.", true);
    return;
  }

  const action = match[1];
  const id = match[2];
  const row = await env.DB.prepare(
    "SELECT id, product_json, status FROM pending_products WHERE id = ?"
  ).bind(id).first();

  if (!row || row.status !== "pending") {
    await answerCallback(env, callback.id, "This review is no longer pending.", true);
    return;
  }

  let product;
  try {
    product = JSON.parse(row.product_json);
  } catch {
    await answerCallback(env, callback.id, "Product record is invalid.", true);
    return;
  }

  if (action === "reject") {
    const result = await env.DB.prepare(
      "UPDATE pending_products SET status = 'rejected', decided_at = CURRENT_TIMESTAMP, decided_by = ? WHERE id = ? AND status = 'pending'"
    ).bind(senderId, id).run();

    if ((result.meta?.changes ?? 0) !== 1) {
      await answerCallback(env, callback.id, "This review was already handled.", true);
      return;
    }

    const rejectedLabel = product.kind === "trend_lead" ? "Trend idea" : "Product";
    await answerCallback(env, callback.id, `${rejectedLabel} rejected.`);
    await updateReviewMessage(
      env,
      callback,
      `❌ REJECTED\n\n${product.name}\n\nThis ${rejectedLabel.toLowerCase()} was not published.`,
    );
    return;
  }

  // Safety barrier: fictional examples must never be sent to a public channel.
  const isTest = product.is_test === true ||
    String(product.asin || "").startsWith("SAMPLE");
  if (isTest) {
    await env.DB.prepare(
      "UPDATE pending_products SET status = 'test_blocked', decided_at = CURRENT_TIMESTAMP, decided_by = ? WHERE id = ? AND status = 'pending'"
    ).bind(senderId, id).run();
    await answerCallback(env, callback.id, "Sample data cannot be published.", true);
    await updateReviewMessage(
      env,
      callback,
      `🧪 TEST PRODUCT — NOT PUBLISHABLE\n\n${product.name}\n\nThis fictional sample was not posted to the public channel.`,
    );
    return;
  }

  // Google Trends candidates are research leads, never publishable product listings.
  // Approving a lead only saves the idea for manual Amazon product verification.
  if (product.kind === "trend_lead") {
    const result = await env.DB.prepare(
      "UPDATE pending_products SET status = 'approved_waiting_publish', decided_at = CURRENT_TIMESTAMP, decided_by = ? WHERE id = ? AND status = 'pending'"
    ).bind(senderId, id).run();

    if ((result.meta?.changes ?? 0) !== 1) {
      await answerCallback(env, callback.id, "This review was already handled.", true);
      return;
    }

    await answerCallback(env, callback.id, "Idea approved for manual product research. Nothing was published.");
    const category = String(product.category || "Uncategorized");
    const researchUrl = String(product.search_url || "");
    await updateReviewMessage(
      env,
      callback,
      `✅ IDEA APPROVED — MANUAL PRODUCT RESEARCH\n\n${product.name}\nCategory: ${category}\n\nThis is only a search-trend signal, not an Amazon product listing or verified deal. Find and check the actual product on Amazon.in, create a SiteStripe link, and submit that product for a separate review.\n\n${researchUrl}\n\nNothing was published to a public channel.`,
    );
    return;
  }

  // Keep public publishing disabled until the Amazon channel/property policy is confirmed.
  if (String(env.ENABLE_CHANNEL_PUBLISHING).toLowerCase() !== "true") {
    await env.DB.prepare(
      "UPDATE pending_products SET status = 'approved_waiting_publish', decided_at = CURRENT_TIMESTAMP, decided_by = ? WHERE id = ? AND status = 'pending'"
    ).bind(senderId, id).run();
    await answerCallback(env, callback.id, "Approved, but channel publishing is disabled.", true);
    await updateReviewMessage(
      env,
      callback,
      `✅ APPROVED — WAITING FOR PUBLISHING CONFIGURATION\n\n${product.name}\n\nPublishing remains disabled until your Amazon Associates promotional-property eligibility is confirmed.`,
    );
    return;
  }

  const affiliateUrl = String(product.affiliate_url || "");
  let parsedUrl;
  try {
    parsedUrl = new URL(affiliateUrl);
  } catch {
    await answerCallback(env, callback.id, "This product has no valid affiliate URL.", true);
    return;
  }
  if (
    parsedUrl.protocol !== "https:" ||
    !["amazon.in", "www.amazon.in"].includes(parsedUrl.hostname)
  ) {
    await answerCallback(env, callback.id, "The product URL is not an Amazon.in URL.", true);
    return;
  }

  const claim = await env.DB.prepare(
    "UPDATE pending_products SET status = 'processing', decided_at = CURRENT_TIMESTAMP, decided_by = ? WHERE id = ? AND status = 'pending'"
  ).bind(senderId, id).run();

  if ((claim.meta?.changes ?? 0) !== 1) {
    await answerCallback(env, callback.id, "This review was already handled.", true);
    return;
  }

  const lines = [`🛍️ ${product.name}`];
  if (product.price_display) lines.push(`💰 Price: ${product.price_display}`);
  else if (product.price_amount != null) lines.push(`💰 Price: ${product.currency || "INR"} ${product.price_amount}`);
  if (product.reference_price_amount != null) {
    lines.push(`🏷️ Reference price: ${product.currency || "INR"} ${product.reference_price_amount}`);
  }
  if (product.savings_percentage != null) lines.push(`📉 Savings: ${product.savings_percentage}%`);
  if (product.rating != null) lines.push(`⭐ Rating: ${product.rating}`);
  if (product.reviews != null) lines.push(`🗳️ Reviews: ${product.reviews}`);
  lines.push(`🔗 Buy on Amazon: ${affiliateUrl}`);
  lines.push("");
  lines.push("As an Amazon Associate I earn from qualifying purchases.");

  try {
    const posted = await telegram(env, "sendMessage", {
      chat_id: env.TELEGRAM_CHANNEL_ID,
      text: lines.join("\n"),
      link_preview_options: { is_disabled: false },
    });
    await env.DB.prepare(
      "UPDATE pending_products SET status = 'published', published_message_id = ? WHERE id = ? AND status = 'processing'"
    ).bind(posted.message_id, id).run();
    await answerCallback(env, callback.id, "Approved and published.");
    await updateReviewMessage(env, callback, `✅ PUBLISHED TO ${env.TELEGRAM_CHANNEL_ID}\n\n${product.name}`);
  } catch {
    await env.DB.prepare(
      "UPDATE pending_products SET status = 'publish_failed' WHERE id = ? AND status = 'processing'"
    ).bind(id).run();
    await answerCallback(env, callback.id, "Publishing failed. Check the Worker logs.", true);
    await updateReviewMessage(env, callback, `⚠️ APPROVED BUT NOT PUBLISHED\n\n${product.name}\n\nThe publish attempt failed. Please inspect Worker logs before retrying.`);
  }
}

async function telegramWebhook(request, env) {
  const suppliedSecret = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
  if (!sameSecret(suppliedSecret, env.TELEGRAM_WEBHOOK_SECRET)) {
    return json({ error: "Unauthorized webhook" }, 401);
  }

  let update;
  try {
    update = await request.json();
  } catch {
    return json({ error: "Invalid JSON" }, 400);
  }

  try {
    await handleCallback(update, env);
  } catch {
    // Avoid returning internal details or secrets to Telegram.
    return json({ ok: true, warning: "Update received; handler encountered an error" });
  }
  return json({ ok: true });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/health" && request.method === "GET") {
      return json({ ok: true, service: "amazon-deals-review" });
    }
    if (url.pathname === "/api/pending" && request.method === "POST") {
      return createPending(request, env);
    }
    if (url.pathname === "/telegram/webhook" && request.method === "POST") {
      return telegramWebhook(request, env);
    }
    return json({ error: "Not found" }, 404);
  },
};
