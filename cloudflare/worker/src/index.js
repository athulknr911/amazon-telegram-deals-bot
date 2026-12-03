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

function isAuthorizedPrivateMessage(message, env) {
  const senderId = String(message?.from?.id ?? "");
  const chatId = String(message?.chat?.id ?? "");
  return message?.chat?.type === "private" &&
    !!env.TELEGRAM_ADMIN_USER_ID &&
    !!env.TELEGRAM_ADMIN_CHAT_ID &&
    senderId === String(env.TELEGRAM_ADMIN_USER_ID) &&
    chatId === String(env.TELEGRAM_ADMIN_CHAT_ID);
}

function titleFromAmazonUrl(parsedUrl) {
  const segments = parsedUrl.pathname.split("/").filter(Boolean);
  const dpIndex = segments.findIndex((part) => part.toLowerCase() === "dp");
  let slug = dpIndex > 0 ? segments[dpIndex - 1] : "";

  if (!slug && segments[0]?.toLowerCase() !== "gp" && segments[0]?.toLowerCase() !== "dp") {
    slug = segments[0] || "";
  }

  try {
    slug = decodeURIComponent(slug);
  } catch {
    // Keep the original path segment if percent-encoding is malformed.
  }

  const title = slug
    .replace(/[-_]+/g, " ")
    .replace(/[^\p{L}\p{N}\s()+]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();

  return title.length >= 4 ? title.slice(0, 250) : "";
}

function extractAmazonAffiliateUrl(text) {
  const matches = text.match(/https:\/\/[^\s<>]+/gi) || [];
  if (matches.length !== 1) {
    return { error: "Please send one long Amazon.in SiteStripe affiliate URL per message." };
  }

  const raw = matches[0].replace(/[),.;!?]+$/g, "");
  if (raw.length > 2000) {
    return { error: "That link is too long. Please copy the long SiteStripe link again." };
  }

  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    return { error: "I could not read that link. Please send a valid HTTPS Amazon.in SiteStripe URL." };
  }

  if (parsed.protocol !== "https:" || !["amazon.in", "www.amazon.in"].includes(parsed.hostname)) {
    return { error: "Please send a long HTTPS link from amazon.in or www.amazon.in. Short links are not supported." };
  }

  if (!parsed.searchParams.get("tag")) {
    return { error: "This link does not show a SiteStripe Tracking ID (tag=). Copy it again from SiteStripe and send the full link." };
  }

  return { url: raw, parsed };
}

function classifyProductCategory(name, details) {
  const value = (String(name || "") + " " + String(details || "")).toLowerCase();
  const categories = [
    ["Electronics & Gadgets", /\b(phone|smartphone|iphone|ipad|tablet|laptop|macbook|computer|headphone|earbud|speaker|smart ?watch|watch|camera|television|smart tv|monitor|router|power ?bank|charger|gaming|console|gadget|electronics|bluetooth|ssd|keyboard|mouse)\b/i],
    ["Fashion & Clothing", /\b(shirt|t-?shirt|jeans|dress|kurta|saree|sari|lehenga|clothing|apparel|jacket|coat|hoodie|sweater|trouser|skirt|fashion|clothing|fabric|top wear|ethnic wear)\b/i],
    ["Shoes & Accessories", /\b(shoe|sneaker|boot|sandal|slipper|flip[ -]?flop|heel|handbag|bag|backpack|wallet|sunglass|belt|jewell?ery|necklace|earring|bracelet|luggage|suitcase|accessor(y|ies))\b/i],
    ["Home & Kitchen Products", /\b(kitchen|cookware|cooker|mixer|grinder|blender|kettle|toaster|air fryer|furniture|sofa|mattress|bedsheet|curtain|pillow|vacuum|refrigerator|fridge|washing machine|air conditioner|microwave|home decor|lamp|appliance|storage)\b/i],
  ];
  for (const [category, pattern] of categories) {
    if (pattern.test(value)) return category;
  }
  return "Other / needs manual category check";
}

function isAuthorizedPrivateMessage(message, env) {
  const senderId = String(message?.from?.id ?? "");
  const chatId = String(message?.chat?.id ?? "");
  return message?.chat?.type === "private" &&
    !!env.TELEGRAM_ADMIN_USER_ID &&
    !!env.TELEGRAM_ADMIN_CHAT_ID &&
    senderId === String(env.TELEGRAM_ADMIN_USER_ID) &&
    chatId === String(env.TELEGRAM_ADMIN_CHAT_ID);
}

function titleFromAmazonUrl(parsedUrl) {
  const segments = parsedUrl.pathname.split("/").filter(Boolean);
  const dpIndex = segments.findIndex((part) => part.toLowerCase() === "dp");
  let slug = dpIndex > 0 ? segments[dpIndex - 1] : "";

  if (!slug && segments[0]?.toLowerCase() !== "gp" && segments[0]?.toLowerCase() !== "dp") {
    slug = segments[0] || "";
  }

  try {
    slug = decodeURIComponent(slug);
  } catch {
    // Keep the original path segment if percent-encoding is malformed.
  }

  return slug
    .replace(/[-_]+/g, " ")
    .replace(/[^\p{L}\p{N}\s()+]/gu, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 250);
}

function parseAmazonInput(text) {
  const lines = String(text || "").split(/\r?\n/);
  const amazonUrls = [];
  const fields = { title: "", category: "", details: "", imageUrl: "", affiliateUrl: "" };

  for (const line of lines) {
    const imageMatch = line.match(/^\s*(?:image|image url|product image)\s*:\s*(https:\/\/\S+)/i);
    if (imageMatch) {
      fields.imageUrl = imageMatch[1].replace(/[),.;!?]+$/g, "");
      continue;
    }

    const titleMatch = line.match(/^\s*(?:title|product|product name)\s*:\s*(.+)$/i);
    if (titleMatch) {
      fields.title = titleMatch[1].trim().slice(0, 300);
      continue;
    }

    const categoryMatch = line.match(/^\s*category\s*:\s*(.+)$/i);
    if (categoryMatch) {
      fields.category = categoryMatch[1].trim().slice(0, 100);
      continue;
    }

    const detailsMatch = line.match(/^\s*(?:details|features|notes?)\s*:\s*(.*)$/i);
    if (detailsMatch) {
      fields.details += (fields.details ? "\n" : "") + detailsMatch[1].trim();
      continue;
    }

    const affiliateMatch = line.match(/https:\/\/(?:www\.)?amazon\.in\/\S+/i);
    if (affiliateMatch) {
      amazonUrls.push(affiliateMatch[0].replace(/[),.;!?]+$/g, ""));
    } else if (line.trim() && !/^affiliate url\s*:/i.test(line)) {
      fields.details += (fields.details ? "\n" : "") + line.trim();
    }
  }

  if (amazonUrls.length !== 1) {
    return { error: "Please send exactly one long Amazon.in SiteStripe affiliate URL per message." };
  }

  const affiliateUrl = amazonUrls[0];
  if (affiliateUrl.length > 2000) {
    return { error: "That affiliate URL is too long. Please copy the full SiteStripe URL again." };
  }

  let parsed;
  try {
    parsed = new URL(affiliateUrl);
  } catch {
    return { error: "I could not read that link. Please send a valid HTTPS Amazon.in SiteStripe URL." };
  }

  if (parsed.protocol !== "https:" || !["amazon.in", "www.amazon.in"].includes(parsed.hostname)) {
    return { error: "Please send a long HTTPS link from amazon.in or www.amazon.in." };
  }
  if (!parsed.searchParams.get("tag")) {
    return { error: "This link does not contain a SiteStripe Tracking ID (tag=). Copy the full affiliate link again." };
  }

  if (fields.imageUrl) {
    try {
      const image = new URL(fields.imageUrl);
      if (image.protocol !== "https:") throw new Error("invalid");
    } catch {
      return { error: "Image URL must be a valid HTTPS image link." };
    }
  }

  fields.affiliateUrl = affiliateUrl;
  fields.parsedUrl = parsed;
  if (fields.details.length > 900) fields.details = fields.details.slice(0, 900);
  return { fields };
}

async function researchProduct(env, productName, asin) {
  if (!env.BRAVE_SEARCH_API_KEY) {
    return { error: "Product research is not configured yet. Add the BRAVE_SEARCH_API_KEY Worker secret, then try again." };
  }

  const searchTerm = productName
    ? productName + (asin ? " " + asin : "") + " product features specifications India"
    : "Amazon India product " + asin + " name model features specifications";

  const endpoint = new URL("https://api.search.brave.com/res/v1/web/search");
  endpoint.searchParams.set("q", searchTerm.slice(0, 550));
  endpoint.searchParams.set("country", "IN");
  endpoint.searchParams.set("search_lang", "en");
  endpoint.searchParams.set("count", "8");

  let response;
  try {
    response = await fetch(endpoint.toString(), {
      headers: {
        "Accept": "application/json",
        "X-Subscription-Token": env.BRAVE_SEARCH_API_KEY,
      },
    });
  } catch {
    return { error: "The product research service could not be reached. Please try again later." };
  }

  if (!response.ok) {
    return { error: "The product research service rejected the request. Check that the Brave Search API key is active and has Web Search access." };
  }

  let payload;
  try {
    payload = await response.json();
  } catch {
    return { error: "The product research service returned unreadable data." };
  }

  const results = payload?.web?.results || [];
  const sources = [];
  const seen = new Set();

  for (const result of results) {
    const sourceUrl = String(result.url || "");
    let source;
    try {
      source = new URL(sourceUrl);
    } catch {
      continue;
    }

    // Do not use Amazon product pages as a scraping source.
    if (source.protocol !== "https:" || /(^|\.)amazon\./i.test(source.hostname)) continue;
    if (seen.has(source.hostname)) continue;

    const title = String(result.title || "").trim();
    const description = String(result.description || "").replace(/\s+/g, " ").trim();
    if (!title || !description) continue;

    seen.add(source.hostname);
    sources.push({
      title: title.slice(0, 180),
      url: sourceUrl.slice(0, 1000),
      description: description.slice(0, 380),
      hostname: source.hostname,
    });
    if (sources.length >= 3) break;
  }

  if (!sources.length) {
    return { error: "No useful independent product-research results were found. Send the exact product name and verified details with the affiliate URL." };
  }

  return { sources };
}

function shortExcerpt(text, maximumWords = 20) {
  const words = String(text || "").replace(/\s+/g, " ").trim().split(" ").filter(Boolean);
  if (words.length <= maximumWords) return words.join(" ");
  return words.slice(0, maximumWords).join(" ") + "…";
}

function buildProductPost(product) {
  const highlights = (product.research_sources || [])
    .slice(0, 2)
    .map((source) => "• " + shortExcerpt(source.description, 20));

  const lines = [
    "🛍️ " + product.name,
    "📂 " + product.category,
    "",
    "Product highlights to check:",
    ...(highlights.length ? highlights : ["• Check the product listing for current features and compatibility."]),
  ];

  if (product.user_details) {
    lines.push("", "Additional details: " + product.user_details.slice(0, 250));
  }

  const sources = (product.research_sources || []).slice(0, 2);
  if (sources.length) {
    lines.push("", "Research sources:");
    for (const source of sources) {
      lines.push(source.hostname + ": " + source.url);
    }
  }

  lines.push(
    "",
    "🔗 View product: " + product.affiliate_url,
    "",
    "As an Amazon Associate I earn from qualifying purchases.",
  );

  return lines.join("\n");
}

function buildPublishCaption(product) {
  const disclosure = "As an Amazon Associate I earn from qualifying purchases.";
  const essentials = [
    "🛍️ " + String(product.name || "Product").slice(0, 150),
    "📂 " + String(product.category || "Product").slice(0, 70),
    "",
    ...(product.user_details ? ["Details: " + shortExcerpt(product.user_details, 18), ""] : []),
    "🔗 View product: " + String(product.affiliate_url || ""),
    "",
    disclosure,
  ];
  let caption = essentials.join("\n");
  const additions = (product.research_sources || []).slice(0, 2).map((source) =>
    "Research (" + source.hostname + "): " + source.url
  );
  for (const addition of additions) {
    const candidate = caption.replace("\n\n" + disclosure, "\n" + addition + "\n\n" + disclosure);
    if (candidate.length <= 1024) caption = candidate;
  }
  const highlights = (product.research_sources || []).slice(0, 2).map((source) =>
    "• " + shortExcerpt(source.description, 12)
  );
  for (const highlight of highlights) {
    const candidate = caption.replace("\n🔗 View product:", "\n" + highlight + "\n🔗 View product:");
    if (candidate.length <= 1024) caption = candidate;
  }
  return caption;
}

function buildResearchPreview(product, publishingEnabled) {
  const lines = [
    "📝 PRODUCT RESEARCH — PRIVATE REVIEW",
    "",
    "Product: " + product.name,
    "Category: " + product.category,
    "Product URL: " + product.affiliate_url,
    "Image URL: " + (product.image_url || "Not supplied"),
    "",
    "RESEARCH FINDINGS (independent web search; verify before publishing):",
  ];

  for (const [index, source] of (product.research_sources || []).entries()) {
    lines.push(
      "",
      (index + 1) + ". " + source.title,
      shortExcerpt(source.description, 22),
      "Source: " + source.url,
    );
  }

  lines.push(
    "",
    "POST DRAFT:",
    product.post_draft,
    "",
    "Check each feature against the source before publishing. Prices, availability, ratings and reviews are intentionally omitted.",
    publishingEnabled
      ? "✅ Approve will publish this post to the configured Telegram channel."
      : "✅ Approve will save the draft only. Channel publishing is currently disabled.",
    "❌ Reject = discard this draft.",
  );

  return lines.join("\n");
}

async function handleIncomingMessage(message, env) {
  if (!isAuthorizedPrivateMessage(message, env)) return;

  const text = String(message.text || message.caption || "").trim();
  if (!text || text === "/start" || text === "/help") {
    await telegram(env, "sendMessage", {
      chat_id: message.chat.id,
      text:
        "Send one long Amazon.in SiteStripe affiliate URL to research a product and create a private post draft.\n\n" +
        "Optional fields:\nTitle: exact product name\nCategory: one of the shopping categories\nDetails: features you have personally checked\nImage URL: HTTPS image URL you have permission to use\nAffiliate URL: full Amazon.in SiteStripe link\n\n" +
        "The bot searches independent web sources, displays research links, and sends you an Approve / Reject review. It does not scrape Amazon product pages or invent prices, availability, ratings, or reviews.",
      link_preview_options: { is_disabled: true },
    });
    return;
  }

  const parsedInput = parseAmazonInput(text);
  if (parsedInput.error) {
    await telegram(env, "sendMessage", {
      chat_id: message.chat.id,
      text: parsedInput.error,
      link_preview_options: { is_disabled: true },
    });
    return;
  }

  const fields = parsedInput.fields;
  const asinMatch = fields.parsedUrl.pathname.match(/\/(?:dp|gp\/product)\/([A-Z0-9]{10})(?:[/?]|$)/i);
  const asin = asinMatch ? asinMatch[1].toUpperCase() : "";
  let productName = fields.title || titleFromAmazonUrl(fields.parsedUrl);

  const research = await researchProduct(env, productName, asin);
  if (research.error) {
    await telegram(env, "sendMessage", {
      chat_id: message.chat.id,
      text: research.error,
      link_preview_options: { is_disabled: true },
    });
    return;
  }

  // When the URL is only a /dp/ASIN path, use the best matching search title.
  if (!productName && research.sources.length) {
    productName = research.sources[0].title.slice(0, 300);
  }
  if (!productName) {
    await telegram(env, "sendMessage", {
      chat_id: message.chat.id,
      text: "I found research links but could not identify the product name. Please resend the affiliate URL with a Title: line.",
      link_preview_options: { is_disabled: true },
    });
    return;
  }

  const allowedCategories = [
    "Electronics & Gadgets",
    "Fashion & Clothing",
    "Shoes & Accessories",
    "Home & Kitchen Products",
  ];
  const category = allowedCategories.includes(fields.category)
    ? fields.category
    : classifyProductCategory(productName, fields.details);
  const product = {
    name: productName,
    category,
    description: fields.details,
    user_details: fields.details,
    affiliate_url: fields.affiliateUrl,
    image_url: fields.imageUrl || "",
    research_sources: research.sources,
    post_draft: "",
    source: "telegram_manual_affiliate_url",
    kind: "manual_url_draft",
    is_test: false,
  };
  product.post_draft = buildProductPost(product);

  const id = crypto.randomUUID().replace(/-/g, "");
  try {
    await env.DB.prepare(
      "INSERT INTO pending_products (id, product_json, status) VALUES (?, ?, 'pending')"
    ).bind(id, JSON.stringify(product)).run();
  } catch {
    await telegram(env, "sendMessage", {
      chat_id: message.chat.id,
      text: "I could not save this researched draft. Please try again later.",
      link_preview_options: { is_disabled: true },
    });
    return;
  }

  const publishingEnabled = String(env.ENABLE_CHANNEL_PUBLISHING).toLowerCase() === "true";
  const preview = buildResearchPreview(product, publishingEnabled);
  const keyboard = {
    inline_keyboard: [[
      {
        text: publishingEnabled ? "✅ Approve & publish" : "✅ Approve draft",
        callback_data: "approve:" + id,
      },
      { text: "❌ Reject", callback_data: "reject:" + id },
    ]],
  };

  if (product.image_url) {
    try {
      await telegram(env, "sendPhoto", {
        chat_id: message.chat.id,
        photo: product.image_url,
        caption: ("🖼️ " + product.name + " — " + product.category).slice(0, 900),
      });
    } catch {
      // If Telegram cannot fetch the supplied image, continue with a text review.
    }
  }

  await telegram(env, "sendMessage", {
    chat_id: message.chat.id,
    text: preview.slice(0, 3900),
    reply_markup: keyboard,
    link_preview_options: { is_disabled: true },
  });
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

  if (product.kind === "manual_url_draft") {
    if (String(env.ENABLE_CHANNEL_PUBLISHING).toLowerCase() !== "true") {
      const result = await env.DB.prepare(
        "UPDATE pending_products SET status = 'approved_waiting_publish', decided_at = CURRENT_TIMESTAMP, decided_by = ? WHERE id = ? AND status = 'pending'"
      ).bind(senderId, id).run();

      if ((result.meta?.changes ?? 0) !== 1) {
        await answerCallback(env, callback.id, "This draft was already handled.", true);
        return;
      }

      await answerCallback(env, callback.id, "Draft approved, but public publishing is disabled.");
      await updateReviewMessage(
        env,
        callback,
        "✅ DRAFT APPROVED — NOT PUBLISHED\n\n" + product.name +
          "\n\nThe draft is saved. Enable public publishing only after confirming that your exact promotional channel is permitted by Amazon.",
      );
      return;
    }

    const affiliateUrl = String(product.affiliate_url || "");
    let parsedAffiliateUrl;
    try {
      parsedAffiliateUrl = new URL(affiliateUrl);
    } catch {
      await answerCallback(env, callback.id, "Invalid affiliate URL; nothing was published.", true);
      return;
    }
    if (
      parsedAffiliateUrl.protocol !== "https:" ||
      !["amazon.in", "www.amazon.in"].includes(parsedAffiliateUrl.hostname) ||
      !parsedAffiliateUrl.searchParams.get("tag")
    ) {
      await answerCallback(env, callback.id, "The affiliate URL is not a valid tagged Amazon.in link.", true);
      return;
    }

    const claim = await env.DB.prepare(
      "UPDATE pending_products SET status = 'processing', decided_at = CURRENT_TIMESTAMP, decided_by = ? WHERE id = ? AND status = 'pending'"
    ).bind(senderId, id).run();
    if ((claim.meta?.changes ?? 0) !== 1) {
      await answerCallback(env, callback.id, "This draft was already handled.", true);
      return;
    }

    const caption = buildPublishCaption(product);
    let posted;
    try {
      if (product.image_url) {
        try {
          posted = await telegram(env, "sendPhoto", {
            chat_id: env.TELEGRAM_CHANNEL_ID,
            photo: product.image_url,
            caption,
          });
        } catch {
          // A manually supplied image URL may not be fetchable by Telegram.
          posted = await telegram(env, "sendMessage", {
            chat_id: env.TELEGRAM_CHANNEL_ID,
            text: caption + "\n\n(Image could not be attached.)",
            link_preview_options: { is_disabled: true },
          });
        }
      } else {
        posted = await telegram(env, "sendMessage", {
          chat_id: env.TELEGRAM_CHANNEL_ID,
          text: caption,
          link_preview_options: { is_disabled: false },
        });
      }

      await env.DB.prepare(
        "UPDATE pending_products SET status = 'published', published_message_id = ? WHERE id = ? AND status = 'processing'"
      ).bind(posted.message_id, id).run();

      await answerCallback(env, callback.id, "Approved and published to the channel.");
      await updateReviewMessage(
        env,
        callback,
        "✅ PUBLISHED TO " + env.TELEGRAM_CHANNEL_ID + "\n\n" + product.name,
      );
    } catch {
      await env.DB.prepare(
        "UPDATE pending_products SET status = 'publish_failed' WHERE id = ? AND status = 'processing'"
      ).bind(id).run();
      await answerCallback(env, callback.id, "Publishing failed. Check Worker logs.", true);
      await updateReviewMessage(
        env,
        callback,
        "⚠️ APPROVED BUT NOT PUBLISHED\n\n" + product.name + "\n\nThe channel post failed. Check Worker logs before retrying.",
      );
    }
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
    if (update.callback_query) {
      await handleCallback(update, env);
    } else if (update.message) {
      await handleIncomingMessage(update.message, env);
    }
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
