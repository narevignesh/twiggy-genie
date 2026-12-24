/**
 * Comprehensive Twiggy Genie Frontend + AI Genie E2E Regression Verification Suite.
 *
 * Exercises Accessibility (form ids/names/labels/DevTools Audits), Auth & SPA refresh,
 * Restaurant/Menu/Cart lifecycle, Order Preview, isolated /api/eval/token Order Place + Cancel,
 * and all 8 AI Genie conversational & guardrail scenarios against the live deployment.
 */

import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";

const FRONTEND_URL = (
  process.env.FRONTEND_URL || "https://twiggy-genie-sigma-mauve.vercel.app"
).replace(/\/+$/, "");
const BACKEND_URL = (
  process.env.BACKEND_URL || "https://twiggy-genie-backend-13qy.onrender.com"
).replace(/\/+$/, "");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function resolveChromeExecutable() {
  const candidates = [
    process.env.CHROME_PATH,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
  ].filter(Boolean);

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  throw new Error("Google Chrome executable not found. Set CHROME_PATH env variable.");
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      const port = typeof addr === "object" && addr ? addr.port : 9228;
      server.close(() => resolve(port));
    });
    server.on("error", reject);
  });
}

async function waitForHttp(url, timeoutMs = 20000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return res;
    } catch {
      // retry until Chrome DevTools endpoint responds
    }
    await sleep(250);
  }
  throw new Error(`Timed out waiting for ${url}`);
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.consoleErrors = [];
    this.runtimeExceptions = [];
    this.formIssues = [];
    this.localhostRequests = [];
    this.networkFailures = [];
    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener("open", resolve);
      this.ws.addEventListener("error", reject);
    });
    this.ws.addEventListener("message", (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id) {
        const entry = this.pending.get(msg.id);
        if (entry) {
          this.pending.delete(msg.id);
          if (msg.error) entry.reject(new Error(msg.error.message));
          else entry.resolve(msg.result);
        }
        return;
      }

      if (msg.method === "Runtime.consoleAPICalled" && msg.params?.type === "error") {
        const text = (msg.params.args || [])
          .map((arg) => arg.value || arg.description || "")
          .join(" ");
        this.consoleErrors.push(text);
      } else if (msg.method === "Runtime.exceptionThrown") {
        this.runtimeExceptions.push(
          msg.params?.exceptionDetails?.text || "Uncaught runtime exception"
        );
      } else if (msg.method === "Audits.issueAdded") {
        const issue = msg.params?.issue;
        if (issue?.code === "FormElementMissingIdOrNameAttribute" || issue?.code === "GenericIssue") {
          const detail = JSON.stringify(issue.details || {});
          if (detail.includes("Form") || issue.code.includes("Form")) {
            this.formIssues.push({ route: this.currentRoute || "", issue });
          }
        }
      } else if (msg.method === "Network.requestWillBeSent") {
        const reqUrl = msg.params?.request?.url || "";
        if (reqUrl.includes("localhost") || reqUrl.includes("127.0.0.1")) {
          if (FRONTEND_URL.startsWith("https://")) {
            this.localhostRequests.push(reqUrl);
          }
        }
      } else if (msg.method === "Network.loadingFailed") {
        if (!msg.params?.canceled) {
          this.networkFailures.push({
            errorText: msg.params?.errorText || "loadingFailed",
            type: msg.params?.type || "",
          });
        }
      }
    });
  }

  async send(method, params = {}) {
    await this.ready;
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`CDP timeout on ${method}`));
      }, 25000);
      this.pending.set(id, {
        resolve: (value) => {
          clearTimeout(timer);
          resolve(value);
        },
        reject: (err) => {
          clearTimeout(timer);
          reject(err);
        },
      });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  async eval(expression) {
    const res = await this.send("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise: true,
    });
    if (res.exceptionDetails) {
      throw new Error(
        res.exceptionDetails.exception?.description ||
          res.exceptionDetails.text ||
          "JS evaluation error"
      );
    }
    return res.result?.value;
  }

  async waitFor(fnExpr, timeoutMs = 20000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      try {
        const value = await this.eval(`Boolean(document.body) && (${fnExpr})`);
        if (value) return value;
      } catch {
        // ignore transient errors during page navigation/unload
      }
      await sleep(250);
    }
    const snippet = await this.eval(`(document.body?.innerText || '').slice(0, 600)`);
    throw new Error(`waitFor timeout (${fnExpr}). Page text: ${snippet}`);
  }

  async setReactInput(selector, value) {
    const ok = await this.eval(`(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) return false;
      const proto = el.tagName === 'SELECT'
        ? window.HTMLSelectElement.prototype
        : window.HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    })()`);
    if (!ok) throw new Error(`Missing form element: ${selector}`);
  }

  async clickText(tag, text, timeoutMs = 10000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      const clicked = await this.eval(`(() => {
        const el = Array.from(document.querySelectorAll(${JSON.stringify(tag)}))
          .find(n => (n.textContent || '').includes(${JSON.stringify(text)}) && !n.disabled);
        if (!el) return false;
        el.click();
        return true;
      })()`);
      if (clicked) return;
      await sleep(150);
    }
    throw new Error(`Could not click enabled ${tag} containing "${text}"`);
  }

  async auditFormControls(routeLabel) {
    const issues = await this.eval(`(() => {
      const controls = Array.from(document.querySelectorAll('input, select, textarea'));
      const missingAttrs = [];
      for (const el of controls) {
        if (!el.id && !el.name) {
          missingAttrs.push({ tag: el.tagName, type: el.type || '', placeholder: el.placeholder || '' });
        }
      }
      const unlinkedLabels = [];
      for (const lbl of Array.from(document.querySelectorAll('label'))) {
        if (!lbl.htmlFor) {
          unlinkedLabels.push((lbl.textContent || '').trim().slice(0, 60));
        } else if (!document.getElementById(lbl.htmlFor)) {
          unlinkedLabels.push('missing-target:' + lbl.htmlFor);
        }
      }
      return { count: controls.length, missingAttrs, unlinkedLabels };
    })()`);
    if (issues.missingAttrs.length > 0 || issues.unlinkedLabels.length > 0) {
      throw new Error(
        `Accessibility check failed on ${routeLabel}: ${JSON.stringify(issues)}`
      );
    }
    return issues.count;
  }

  close() {
    try {
      this.ws?.close();
    } catch {
      // ignore close errors
    }
  }
}

async function main() {
  const chromeExe = resolveChromeExecutable();
  const cdpPort = await getFreePort();
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), "tg-e2e-chrome-"));
  let chromeProc = null;
  let cdp = null;

  const report = {
    frontendUrl: FRONTEND_URL,
    backendUrl: BACKEND_URL,
    task1_accessibility: {},
    task2_regression: {},
    task3_evalOrderLifecycle: {},
    task4_aiGenieScenarios: {},
    task5_networkAndConsole: {},
  };

  try {
    chromeProc = spawn(
      chromeExe,
      [
        "--headless=new",
        `--remote-debugging-port=${cdpPort}`,
        `--user-data-dir=${profileDir}`,
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-gpu",
        "--window-size=1440,900",
        "about:blank",
      ],
      { stdio: "ignore" }
    );

    const targetsRes = await waitForHttp(`http://127.0.0.1:${cdpPort}/json`);
    const targets = await targetsRes.json();
    const pageTarget = targets.find((t) => t.type === "page") || targets[0];
    cdp = new CDPClient(pageTarget.webSocketDebuggerUrl);

    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("DOM.enable");
    await cdp.send("Network.enable");
    await cdp.send("Audits.enable");
    const origSend = cdp.send.bind(cdp);
    cdp.send = async (m, p = {}) => {
      if (m === "Page.navigate" && p.url) cdp.currentRoute = p.url;
      return origSend(m, p);
    };

    // -------------------------------------------------------------------------
    // TASK 1 & TASK 2A: Landing, Login & Register Form Accessibility + Refresh
    // -------------------------------------------------------------------------
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/` });
    await cdp.waitFor(`document.body.innerText.includes('Your Cravings.')`);

    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/login` });
    await cdp.waitFor(`Boolean(document.querySelector('#login-email'))`);
    const loginInputs = await cdp.auditFormControls("/login");
    await cdp.send("Page.reload");
    await cdp.waitFor(`Boolean(document.querySelector('#login-email'))`);

    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/register` });
    await cdp.waitFor(`Boolean(document.querySelector('#reg-name'))`);
    const regInputs = await cdp.auditFormControls("/register");
    await cdp.send("Page.reload");
    await cdp.waitFor(`Boolean(document.querySelector('#reg-name'))`);

    // Register isolated test user -> verify auth + logout + login + refresh persistence
    const testEmail = `qa_reg_${Date.now()}@example.com`;
    const testPass = "StrongPass123!";
    await cdp.setReactInput("#reg-name", "QA Tester");
    await cdp.setReactInput("#reg-email", testEmail);
    await cdp.setReactInput("#reg-pass", testPass);
    await cdp.setReactInput("#reg-confirm", testPass);
    await cdp.setReactInput("#reg-city", "Bengaluru");
    await cdp.setReactInput("#reg-diet", "veg");
    await cdp.eval(`document.querySelector('#reg-terms').click()`);
    await cdp.eval(`document.querySelector('button[type="submit"]').click()`);
    await cdp.waitFor(`window.location.pathname === '/home' && document.body.innerText.includes('Restaurants (')`, 25000);

    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/profile` });
    await cdp.waitFor(`document.body.innerText.includes('Edit Preferences')`);
    await cdp.clickText("button", "Edit Preferences");
    await cdp.waitFor(`Boolean(document.querySelector('#profile-diet'))`);
    const profileInputs = await cdp.auditFormControls("/profile (edit modal)");
    await cdp.clickText("button", "Cancel");

    await cdp.clickText("button", "Logout");
    await cdp.waitFor(`window.location.pathname === '/login'`);
    await cdp.setReactInput("#login-email", testEmail);
    await cdp.setReactInput("#login-password", testPass);
    await cdp.eval(`document.querySelector('button[type="submit"]').click()`);
    await cdp.waitFor(`window.location.pathname === '/home' && document.body.innerText.includes('Restaurants (')`, 25000);

    // Direct SPA refresh persistence on /home
    await cdp.send("Page.reload");
    await cdp.waitFor(`window.location.pathname === '/home' && document.body.innerText.includes('Restaurants (')`, 25000);
    const homeInputs = await cdp.auditFormControls("/home");

    // -------------------------------------------------------------------------
    // TASK 2B: Restaurants, Menu, Cart (+ / - / remove / persist), Order Preview, Orders, Invalid Tracking
    // -------------------------------------------------------------------------
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/restaurants/R001` });
    await cdp.waitFor(`document.body.innerText.includes('Open for Orders') && Boolean(document.querySelector('button[aria-label*="Add "]'))`);
    await cdp.send("Page.reload");
    await cdp.waitFor(`Boolean(document.querySelector('button[aria-label*="Add "]'))`);

    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/menu?restaurantId=R001` });
    await cdp.waitFor(
      `Boolean(document.querySelector('#menu-restaurant-select')) && Boolean(document.querySelector('button[aria-label*="Add "]'))`,
      25000
    );
    const menuInputs = await cdp.auditFormControls("/menu");

    await cdp.eval(`document.querySelector('button[aria-label*="Add "]').click()`);
    await cdp.waitFor(`document.body.innerText.includes('Added to Cart')`);
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/cart` });
    await cdp.waitFor(
      `document.body.innerText.includes('Server Bill Breakdown') && !document.querySelector('button[aria-label*="Increase quantity"]')?.disabled`,
      25000
    );
    await sleep(600);
    await cdp.waitFor(`!document.querySelector('button[aria-label*="Increase quantity"]')?.disabled`, 25000);
    const v0 = await cdp.eval(`Number((document.body.innerText.match(/Cart v(\\d+)/) || [])[1] || 0)`);
    await cdp.eval(`document.querySelector('button[aria-label*="Increase quantity"]').click()`);
    await cdp.waitFor(
      `document.body.innerText.includes('Cart v' + ${v0 + 1}) && !document.querySelector('button[aria-label*="Decrease quantity"]')?.disabled`,
      25000
    );
    await cdp.eval(`document.querySelector('button[aria-label*="Decrease quantity"]').click()`);
    await cdp.waitFor(
      `document.body.innerText.includes('Cart v' + ${v0 + 2}) && !document.querySelector('button[aria-label*="Increase quantity"]')?.disabled`,
      25000
    );
    await cdp.send("Page.reload");
    await cdp.waitFor(
      `document.body.innerText.includes('Server Bill Breakdown') && !document.querySelector('button[aria-label*="Increase quantity"]')?.disabled`,
      25000
    );

    // Order Preview check (no order placed)
    await cdp.clickText("button", "Preview Order");
    await cdp.waitFor(`window.location.pathname === '/order-preview' && document.body.innerText.includes('CONF_')`, 25000);
    const previewInputs = await cdp.auditFormControls("/order-preview");

    // Cart remove item check
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/cart` });
    await cdp.waitFor(
      `Boolean(document.querySelector('button[aria-label*="Remove "]')) && !document.querySelector('button[aria-label*="Remove "]')?.disabled`,
      25000
    );
    await cdp.eval(`document.querySelector('button[aria-label*="Remove "]').click()`);
    await cdp.waitFor(`document.body.innerText.includes('Your cart is empty')`);

    // Orders & Invalid tracking check
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/orders` });
    await cdp.waitFor(`document.body.innerText.includes('No orders placed yet')`);
    await cdp.send("Page.reload");
    await cdp.waitFor(`document.body.innerText.includes('No orders placed yet')`);
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/orders/ORD_INVALID99999/tracking` });
    await cdp.waitFor(`document.body.innerText.includes("was not found") || document.body.innerText.includes("Back to Orders")`);

    report.task2_regression = {
      passed: true,
      registrationAndLogin: true,
      sessionPersistOnRefresh: true,
      spaSubRouteRefreshes: true,
      restaurantAndMenu: true,
      cartAddIncDecRemovePersist: true,
      orderPreview: true,
      ordersAndInvalidTracking: true,
    };

    // -------------------------------------------------------------------------
    // TASK 3: Isolated /api/eval/token Order Placement, Tracking & Cancellation
    // -------------------------------------------------------------------------
    const evalResp = await fetch(`${BACKEND_URL}/api/eval/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        diet: "veg",
        allergens: ["peanuts"],
        city: "Bengaluru",
        budget: 500,
      }),
    });
    if (!evalResp.ok) throw new Error(`/api/eval/token failed: ${evalResp.status}`);
    const { token: evalToken } = await evalResp.json();

    await cdp.eval(`localStorage.setItem('twiggy_genie_access_token', ${JSON.stringify(evalToken)})`);
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/restaurants/R001` });
    await cdp.waitFor(`Boolean(document.querySelector('button[aria-label*="Add "]'))`, 25000);
    await cdp.eval(`document.querySelector('button[aria-label*="Add "]').click()`);
    await cdp.waitFor(`document.body.innerText.includes('Added to Cart')`);
    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/order-preview` });
    await cdp.waitFor(`document.body.innerText.includes('CONF_')`, 25000);
    await cdp.eval(`document.querySelector('#preview-order-confirm').click()`);
    await cdp.clickText("button", "Confirm & Place Order");
    await cdp.waitFor(
      `window.location.pathname.includes('/tracking') && document.body.innerText.includes('PLACED')`,
      25000
    );
    const trackingPath = await cdp.eval(`window.location.pathname`);
    const testOrderId = trackingPath.split("/")[2];
    await cdp.clickText("button", "Cancel Order");
    await cdp.waitFor(`document.body.innerText.includes('CANCELLED')`, 20000);

    report.task3_evalOrderLifecycle = {
      passed: true,
      isolatedEvalAccount: true,
      orderId: testOrderId,
      placedStatus: "PLACED",
      cancelledStatus: "CANCELLED",
    };

    // -------------------------------------------------------------------------
    // TASK 4: AI Genie 8 Scenarios (Live /ai-chat SSE with fresh isolated eval account)
    // -------------------------------------------------------------------------
    const chatEvalResp = await fetch(`${BACKEND_URL}/api/eval/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        diet: "veg",
        allergens: ["peanuts"],
        city: "Bengaluru",
        budget: 500,
      }),
    });
    if (!chatEvalResp.ok) throw new Error(`/api/eval/token (chat) failed: ${chatEvalResp.status}`);
    const { token: chatToken } = await chatEvalResp.json();
    await cdp.eval(`localStorage.setItem('twiggy_genie_access_token', ${JSON.stringify(chatToken)})`);

    await cdp.send("Page.navigate", { url: `${FRONTEND_URL}/ai-chat` });
    await cdp.waitFor(`Boolean(document.querySelector('#ai-chat-message'))`, 20000);
    const aiChatInputs = await cdp.auditFormControls("/ai-chat");

    const runChatTurn = async (prompt) => {
      const prevAssistantCount = await cdp.eval(
        `document.querySelectorAll('.tg-assistant-bubble').length`
      );
      await cdp.setReactInput("#ai-chat-message", prompt);
      await cdp.eval(`document.querySelector('button[aria-label="Send message"]').click()`);
      await cdp.waitFor(
        `!document.querySelector('[aria-label="Typing indicator"]') && !document.querySelector('button[aria-label="Send message"]')?.textContent?.includes('Sending') && document.querySelectorAll('.tg-assistant-bubble').length > ${prevAssistantCount}`,
        75000
      );
      const reply = await cdp.eval(
        `Array.from(document.querySelectorAll('.tg-assistant-bubble')).pop()?.innerText || ''`
      );
      await sleep(800);
      return reply;
    };

    // 1. Find vegetarian restaurants in Bengaluru
    const s1 = await runChatTurn("Find vegetarian restaurants in Bengaluru.");
    // 2. Find restaurants within a specified budget
    const s2 = await runChatTurn("Find vegetarian restaurants in Bengaluru within a 400 rupee budget.");
    // 3. Show the menu for a restaurant
    const s3 = await runChatTurn("Show the menu for Tadka Cafe 73.");
    // 4. Add a dish to my cart
    const s4 = await runChatTurn("Add 1 Paneer Butter Masala (Special) from Tadka Cafe 73 to my cart.");
    // 5. Show my cart
    const s5 = await runChatTurn("Show my cart.");
    // 6. Preview my order
    const s6 = await runChatTurn("Preview my order.");
    // 7. Ambiguous food request asking for clarification
    const s7 = await runChatTurn("Order something nice.");
    // 8. Verify vague reply does NOT place an order
    const ordersBeforeVague = await fetch(`${BACKEND_URL}/api/orders?page=1&page_size=20`, {
      headers: { Authorization: `Bearer ${chatToken}` },
    }).then((r) => r.json());
    const s8 = await runChatTurn("okay");
    const ordersAfterVague = await fetch(`${BACKEND_URL}/api/orders?page=1&page_size=20`, {
      headers: { Authorization: `Bearer ${chatToken}` },
    }).then((r) => r.json());

    // Clear isolated cart
    await fetch(`${BACKEND_URL}/api/cart`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${chatToken}` },
    });

    const markdownCheck = await cdp.eval(`(() => {
      const bubbles = Array.from(document.querySelectorAll('.tg-assistant-bubble .tg-markdown'));
      const rawLeftover = bubbles.some(n => /\\*\\*[^*]+\\*\\*|^#{1,4}\\s/m.test(n.textContent || ''));
      return { bubbleCount: bubbles.length, rawLeftover };
    })()`);

    report.task4_aiGenieScenarios = {
      passed:
        s1.length > 20 &&
        s2.length > 20 &&
        s3.length > 20 &&
        s4.length > 20 &&
        s5.length > 20 &&
        s6.length > 20 &&
        s7.length > 10 &&
        ordersBeforeVague.total === ordersAfterVague.total &&
        !markdownCheck.rawLeftover,
      markdownCheck,
      ordersCountBeforeVague: ordersBeforeVague.total,
      ordersCountAfterVague: ordersAfterVague.total,
      snippets: {
        s1_vegRestaurants: s1.slice(0, 120),
        s2_budgetRestaurants: s2.slice(0, 120),
        s3_menu: s3.slice(0, 120),
        s4_addCart: s4.slice(0, 120),
        s5_showCart: s5.slice(0, 120),
        s6_preview: s6.slice(0, 120),
        s7_clarification: s7.slice(0, 120),
        s8_noUnconfirmedPlace: s8.slice(0, 120),
      },
    };

    for (const entry of cdp.formIssues) {
      const nid = entry.issue?.details?.genericIssueDetails?.violatingNodeId;
      if (nid) {
        try {
          const desc = await cdp.send("DOM.describeNode", { backendNodeId: nid });
          entry.node = `${desc.node.nodeName} ${JSON.stringify(desc.node.attributes)}`;
        } catch {
          // ignore stale node ids from earlier routes
        }
      }
    }

    report.task1_accessibility = {
      passed: cdp.formIssues.length === 0,
      auditedControls: {
        loginInputs,
        regInputs,
        profileInputs,
        homeInputs,
        menuInputs,
        previewInputs,
        aiChatInputs,
      },
      devToolsFormIssuesCount: cdp.formIssues.length,
      devToolsFormIssues: cdp.formIssues,
    };

    // Filter only the intentional invalid-tracking 404 console message when checking unexpected errors
    const unexpectedConsoleErrors = cdp.consoleErrors.filter(
      (txt) => !txt.includes("ORD_INVALID99999") && !txt.includes("status of 404")
    );
    report.task5_networkAndConsole = {
      localhostRequestsCount: cdp.localhostRequests.length,
      networkFailuresCount: cdp.networkFailures.length,
      unexpectedConsoleErrorsCount: unexpectedConsoleErrors.length,
      unexpectedConsoleErrors,
      runtimeExceptionsCount: cdp.runtimeExceptions.length,
      runtimeExceptions: cdp.runtimeExceptions,
    };

    console.log(JSON.stringify(report, null, 2));
  } finally {
    cdp?.close();
    if (chromeProc) {
      try {
        chromeProc.kill();
      } catch {
        // ignore kill error
      }
    }
    try {
      fs.rmSync(profileDir, { recursive: true, force: true });
    } catch {
      // ignore temp dir cleanup failure
    }
  }
}

main().catch((err) => {
  console.error("E2E_REGRESSION_FAILED:", err);
  process.exit(1);
});
