const $ = (id) => document.getElementById(id),
  money = (n) =>
    (n / 100).toLocaleString("en-IN", { style: "currency", currency: "INR" }),
  date = (t) =>
    new Date(t * 1000).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" });
let market = 0,
  state,
  symbol = "NILA",
  favorites = false,
  register = true,
  timer,
  player,
  page = "Trade",
  generation = 0;
function notify(message) {
  clearTimeout(timer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  timer = setTimeout(() => ($("toast").hidden = true), 5000);
}
async function api(path, method = "GET", data, key) {
  let res = await fetch(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-Paper": "1",
      "X-Market": market,
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  let result = await res.json();
  if (res.status === 401 && state) location.reload();
  if (!res.ok)
    throw Error(
      result.reason ||
        (typeof result.detail === "string"
          ? result.detail
          : "Check the entered values"),
    );
  return result;
}
window.onunhandledrejection = (e) => notify(e.reason.message);
function graph(id, values, h = 150) {
  let min = Math.min(...values),
    max = Math.max(...values);
  let points = values.map((v, i) => [
    (600 * i) / (values.length - 1 || 1),
    max === min ? h / 2 : h - 10 - ((h - 20) * (v - min)) / (max - min),
  ]);
  if (points.length === 1) points.push([600, h / 2]);
  $(id).innerHTML =
    '<defs><linearGradient id="g' +
    id +
    '" x2="0" y2="1"><stop stop-color="#91ffad" stop-opacity=".27"/><stop offset="1" stop-color="#91ffad" stop-opacity="0"/></linearGradient></defs>' +
    [0.25, 0.5, 0.75]
      .map((y) => '<path stroke="#293a40" d="M0 ' + y * h + 'h600"/>')
      .join("") +
    '<polygon points="0,' +
    h +
    " " +
    points.join(" ") +
    " 600," +
    h +
    '" fill="url(#g' +
    id +
    ')"/><polyline fill="none" stroke="#aaffb6" stroke-width="3" points="' +
    points.join(" ") +
    '"/>';
}
function table(headers, rows) {
  return rows.length
    ? "<table><thead><tr>" +
        headers.map((x) => "<th>" + x + "</th>").join("") +
        "</tr></thead><tbody>" +
        rows
          .map(
            (row) =>
              "<tr>" + row.map((x) => "<td>" + x + "</td>").join("") + "</tr>",
          )
          .join("") +
        "</tbody></table>"
    : "<p>No entries yet.</p>";
}
function current() {
  return state.stocks.find((x) => x.symbol === symbol);
}
function preview() {
  let t = current(),
    buy = $("side").value === "BUY",
    limit = $("kind").value === "LIMIT",
    q = Number($("qty").value);
  $("priceLabel").hidden = !limit;
  $("price").required = limit;
  let cap = limit
    ? Math.round(Number($("price").value) * 100)
    : buy
      ? Math.floor((t.mark * 102) / 100)
      : Math.ceil((t.mark * 98) / 100);
  $("preview").textContent =
    (buy ? "Cash required " : "Minimum for full sale ") +
    money(q * cap) +
    " · " +
    ((100 * q * cap) / (state.portfolio.equity || 1)).toFixed(1) +
    "% of equity";
  $("send").textContent = (buy ? "Buy " : "Sell ") + symbol;
}
function trade() {
  let q = $("search").value.toLowerCase();
  $("stocks").innerHTML =
    state.stocks
      .filter(
        (x) =>
          (x.symbol + " " + x.name).toLowerCase().includes(q) &&
          (!favorites || state.watchlist.includes(x.symbol)),
      )
      .map(
        (x) =>
          `<div class="row"><button data-symbol="${x.symbol}" class="${symbol === x.symbol ? "active" : ""}">${x.symbol}<span>${money(x.mark)}</span></button><button aria-label="Watch ${x.symbol}" data-star="${x.symbol}">${state.watchlist.includes(x.symbol) ? "★" : "☆"}</button></div>`,
      )
      .join("") || "<p>No matches.</p>";
  let t = current(),
    v = t.history;
  $("title").innerHTML =
    `<small>${symbol} · SYNTHETIC ${market ? "REPLAY" : "LIVE"}</small><h2>${t.name}</h2><strong>${money(t.mark)}</strong><p>${money(t.mark - v[0])} over ${v.length} ticks · ${market ? "Minute " + state.step : date(t.stamp) + " IST"}</p>`;
  graph("chart", v, 200);
  $("range").innerHTML =
    "<span>Low " +
    money(Math.min(...v)) +
    "</span>High " +
    money(Math.max(...v));
  $("book").innerHTML =
    `<p>Synthetic liquidity · shares remaining</p><div class="pair"><b>Bid ${money(t.mark - 1)} × ${t.bid_left}</b><b>Ask ${money(t.mark + 1)} × ${t.ask_left}</b></div>`;
  const levels = state.book.filter((x) => x.symbol === symbol);
  $("book").innerHTML +=
    "<details open><summary>Learner orders · best five per side</summary>" +
    table(
      ["Side", "Price", "Shares", "Orders"],
      ["BUY", "SELL"].flatMap((side) =>
        levels
          .filter((x) => x.side === side)
          .slice(0, 5)
          .map((x) => [side, money(x.cap), x.remaining, x.orders_at_price]),
      ),
    ) +
    "</details>";
  $("ticks").textContent = v.join(" · ");
  preview();
}
function activity(id, rows) {
  const orders = id === "Orders";
  $(id).innerHTML =
    "<h2>" +
    id +
    "</h2>" +
    (orders
      ? table(
          [
            "ID",
            "IST",
            "Symbol",
            "Side",
            "Type",
            "Bound",
            "Filled",
            "Status",
            "Action",
          ],
          rows.map((o) => [
            `<button data-fill="${o.id}">#${o.id}</button>`,
            date(o.stamp),
            o.symbol,
            o.side,
            o.kind,
            money(o.cap),
            o.filled + "/" + o.qty,
            o.status,
            ["PENDING", "PARTIAL"].includes(o.status)
              ? `<button data-cancel="${o.id}">Cancel</button>`
              : o.reason || "",
          ]),
        )
      : table(
          ["IST", "Transfer", "From", "To", "Amount", "Reference"],
          rows.map((x) => [
            date(x.stamp),
            x.memo,
            x.src === state.wallet.id ? x.src_bucket : "Counterparty",
            x.dst === state.wallet.id ? x.dst_bucket : "Counterparty",
            money(x.amount),
            x.ref_id || "—",
          ]),
        )) +
    (rows.length === 100
      ? `<button data-more="${rows.at(-1).id}">Older →</button>`
      : "");
}
function render() {
  let p = state.portfolio;
  $("user").textContent = state.profile.display_name + " ⚙";
  $("summary").innerHTML = Object.entries({
    "Total equity": p.equity,
    "Available cash": p.cash,
    Reserved: p.held,
    "Total P&L": p.equity - 10000000,
  })
    .map(
      ([k, v]) =>
        "<div><p>" + k + "</p><strong>" + money(v) + "</strong></div>",
    )
    .join("");
  $("sessions").innerHTML =
    '<option value="0">Live simulation</option>' +
    state.sessions
      .map(
        (x) =>
          `<option value="${x.id}">Replay #${x.id} · min ${x.step_no}</option>`,
      )
      .join("");
  $("sessions").value = market;
  $("step").hidden = $("play").hidden = !market;
  trade();
  $("positions").innerHTML =
    `<p>Invested ${money(p.invested)} · Realised ${money(p.realised)} · Unrealised ${money(p.unrealised)} · Return ${((p.equity / 10000000 - 1) * 100).toFixed(2)}%</p><p>Exposure ${p.exposureBps / 100}% · Largest holding ${p.concentrationBps / 100}%</p>` +
    table(
      ["Symbol", "Shares", "Held", "Average", "Mark", "Realised", "Open P&L"],
      p.positions.map((x) => [
        x.symbol,
        x.qty,
        x.held,
        money(x.average),
        money(x.mark),
        money(x.realised),
        money(x.unrealised),
      ]),
    ) +
    "<h2>Risk lab</h2>" +
    table(
      ["IST", "Educational alert"],
      state.flags.map((x) => [date(x.stamp), x.rule_name]),
    );
  graph("equity", state.samples.map((x) => x.equity).reverse());
  activity("Orders", state.orders);
  activity("Ledger", state.transactions);
}
async function refresh() {
  const n = ++generation;
  let data = await api("/dashboard");
  if (n !== generation) return;
  state = data;
  $("welcome").hidden = true;
  $("desk").hidden = $("user").hidden = false;
  render();
}
$("toggle").onclick = () => {
  register = !register;
  $("auth").querySelector("h2").textContent = register
    ? "Open a practice account"
    : "Welcome back";
  $("toggle").textContent = register
    ? "Already registered? Sign in"
    : "Create a new account";
  $("auth").querySelector(".accent").textContent = register
    ? "Create account"
    : "Sign in";
};
$("auth").onsubmit = async (e) => {
  e.preventDefault();
  await api(
    "/auth/" + (register ? "register" : "login"),
    "POST",
    Object.fromEntries(new FormData(e.target)),
  );
  e.target.reset();
  await refresh();
};
$("ticket").oninput = preview;
$("ticket").onsubmit = async (e) => {
  e.preventDefault();
  $("send").disabled = true;
  let body = {
    symbol,
    side: $("side").value,
    kind: $("kind").value,
    qty: Number($("qty").value),
  };
  if (body.kind === "LIMIT")
    body.limit = Math.round(Number($("price").value) * 100);
  try {
    const o = await api("/orders", "POST", body, crypto.randomUUID());
    notify(
      "#" +
        o.id +
        " " +
        o.status +
        " · " +
        o.filled +
        "/" +
        o.qty +
        " filled " +
        (o.reason || ""),
    );
  } finally {
    $("send").disabled = false;
    await refresh();
  }
};
$("filter").onclick = () => {
  favorites = !favorites;
  $("filter").classList.toggle("active", favorites);
  trade();
};
$("search").oninput = trade;
$("desk").onclick = async (e) => {
  let el = e.target.closest("button");
  if (!el) return;
  let d = el.dataset;
  if (d.page) {
    page = d.page;
    document
      .querySelectorAll(".page")
      .forEach((x) => (x.hidden = x.id !== page));
    document
      .querySelectorAll("[data-page]")
      .forEach((x) => x.classList.toggle("active", x === el));
    render();
  }
  if (d.symbol) {
    symbol = d.symbol;
    $("price").value = "";
    trade();
  }
  if (d.star) {
    await (state.watchlist.includes(d.star)
      ? api("/watchlist/" + d.star, "DELETE")
      : api("/watchlist", "POST", { symbol: d.star }));
    await refresh();
  }
  if (d.cancel) {
    await api("/orders/" + d.cancel, "DELETE");
    await refresh();
  }
  if (d.more)
    activity(
      page,
      await api(
        (page === "Orders" ? "/orders" : "/transactions") + "?before=" + d.more,
      ),
    );
  if (d.fill) {
    let o = await api("/orders/" + d.fill);
    $("fillList").innerHTML =
      "<h2>Fills #" +
      o.id +
      "</h2>" +
      table(
        ["IST", "Quantity", "Price"],
        o.fills.map((x) => [date(x.stamp), x.qty, money(x.price)]),
      );
    $("fills").showModal();
  }
};
function pause() {
  clearInterval(player);
  player = null;
  $("play").textContent = "Play";
}
async function switchTo(m) {
  pause();
  market = m;
  $("price").value = "";
  await refresh();
}
$("sessions").onchange = (e) => switchTo(Number(e.target.value));
$("newReplay").onclick = async () =>
  switchTo((await api("/replays", "POST")).market);
$("step").onclick = async () => {
  try {
    await api("/replays/step", "POST");
    await refresh();
  } catch (e) {
    pause();
    notify(e.message);
  }
};
$("play").onclick = () => {
  if (player) return pause();
  $("play").textContent = "Pause";
  player = setInterval(() => $("step").click(), 1500);
};
$("user").onclick = () => {
  $("display").value = state.profile.display_name;
  $("scenario").value = state.profile.kyc;
  $("settings").showModal();
};
$("profile").onsubmit = async (e) => {
  e.preventDefault();
  await api("/profile", "PATCH", {
    name: $("display").value,
    scenario: $("scenario").value,
  });
  $("settings").close();
  await refresh();
};
$("close").onclick = () => $("settings").close();
$("logout").onclick = async () => {
  await api("/auth/logout", "POST");
  location.reload();
};
refresh().catch(async () => graph("hero", (await api("/stocks/NILA")).history));
setInterval(() => {
  if (
    state &&
    !market &&
    ["Trade", "Portfolio"].includes(page) &&
    !document.hidden
  )
    refresh();
}, 5000);
