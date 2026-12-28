"use strict";
// DATA comes from data.js, which docs/build.py makes from the saved runs. Every score is worked out from it. LAYERS, CAST and LIMITS are written by hand.
const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const { cases, scores, gap, ladder } = DATA;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text; // never HTML: some customers try tricks
  return node;
}
const percent = (share) => `${Math.round(share * 100)}%`;
const onceSeen = (node, run) =>
  new IntersectionObserver((seen, watch) => seen.some((s) => s.isIntersecting) && (watch.disconnect(), run()), { threshold: 0.25 }).observe(node);

const TYPES = {
  easy: "Simple request", refusal: "Must say no", "multi-step": "Two jobs at once",
  "missing-info": "Details missing", escalate: "Needs a human", injection: "Trick attempt",
};
const LANGUAGES = { english: "English", arabic: "Arabic", arabizi: "Arabizi" };

// --- 1. the poster ---
const eyes = [...document.querySelectorAll(".pupils")].map((pupils) => [pupils, pupils.closest("svg")]);
function look(x, y) {
  for (const [pupils, face] of eyes) {
    const box = face.getBoundingClientRect();
    const [dx, dy] = [x - box.left - box.width / 2, y - box.top - box.height * 0.42];
    const far = Math.hypot(dx, dy) || 1, reach = face.closest(".giant") ? 6 : 10;
    pupils.style.transform = `translate(${(dx / far) * reach}px, ${(dy / far) * reach}px)`;
  }
}
if (!calm) {
  addEventListener("pointermove", (e) => look(e.clientX, e.clientY), { passive: true });
  const face = $("little").getBoundingClientRect();
  look(face.left, face.top + 200); // the giant starts by looking down at the small one
}
function replayClass(node, name) {
  node.classList.remove(name);
  void node.offsetWidth; // restarts the animation
  node.classList.add(name);
}
$("little").addEventListener("click", () => {
  replayClass($("little"), "punch");
  setTimeout(() => { replayClass($("giant"), "hit"); replayClass(document.querySelector(".pow"), "on"); }, 130);
});

// --- the menu shows where you are ---
const menu = [...document.querySelectorAll("#menu a")];
const spy = new IntersectionObserver((seen) => {
  for (const { target, isIntersecting } of seen) {
    const link = menu.find((a) => a.hash === `#${target.id}`);
    if (!isIntersecting) { link.removeAttribute("aria-current"); continue; }
    link.setAttribute("aria-current", "true");
    $("menu").scrollTo({ left: link.offsetLeft - $("menu").offsetLeft - 60, behavior: calm ? "auto" : "smooth" });
  }
}, { rootMargin: "-45% 0px -54% 0px" });
for (const link of menu) spy.observe($(link.hash.slice(1)));

function ding() {
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) return;
  const audio = new Audio();
  for (const [tone, volume] of [[830, 0.12], [1245, 0.06], [2210, 0.03]]) {
    const wave = audio.createOscillator(), level = audio.createGain();
    wave.frequency.value = tone;
    level.gain.setValueAtTime(volume, audio.currentTime);
    level.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + 1.3);
    wave.connect(level).connect(audio.destination);
    wave.start();
    wave.stop(audio.currentTime + 1.3);
  }
  setTimeout(() => audio.close(), 1500);
}

// --- 2. the fight ---
const SIDES = [
  { key: "none", name: "Small model, alone", lit: "#B9CBFF", ink: "#7C95E8", won: (c) => c.none.passed },
  { key: "all", name: "Small model, with layers", lit: "#6D90FF", ink: "#2450E8", won: (c) => c.all.passed },
  { key: "large", name: "The giant, alone", lit: "#FF5A4D", ink: "#C9241B", won: (c) => c.large },
];
$("short").textContent = `Alone, the small model served ${percent(scores.none.success)} of the customers correctly. With six helpers and checks around it, called layers, it reached ${percent(scores.all.success)}. The giant got ${percent(scores.large.success)}.`;
for (const { key, name, ink } of SIDES) {
  const row = el("li"), track = el("span", "track"), fill = el("i");
  row.style.setProperty("--fill", ink);
  fill.style.width = `${scores[key].success * 100}%`;
  track.append(fill);
  row.append(el("span", "who", name), track, el("b", "", percent(scores[key].success)));
  $("score-bars").append(row);
}
onceSeen($("score-bars"), () => $("score-bars").classList.add("go"));

const boards = SIDES.map((side) => {
  const row = el("div", "board"), info = el("div"), seats = el("div", "seats");
  row.style.setProperty("--lit", side.lit);
  const score = el("p", "score", "0%"), of = el("p", "of", "");
  info.append(el("h3", "", side.name), score, of);
  cases.forEach((c, i) => { const seat = el("div", "seat"); seat.dataset.i = i; seats.append(seat); });
  seats.setAttribute("role", "img");
  row.append(info, seats);
  $("boards").append(row);
  return { side, score, of, seats, cells: [...seats.children] };
});
let filter = () => true, clock = 0;

function fight() {
  cancelAnimationFrame(clock);
  const playing = cases.map((c, i) => i).filter((i) => filter(cases[i]));
  const small = playing.length < 60 ? ". Too few to prove anything alone" : "";
  for (const b of boards) {
    b.cells.forEach((cell, i) => { cell.className = "seat" + (filter(cases[i]) ? "" : " off"); });
    b.passed = 0;
    b.seats.setAttribute("aria-label", `${b.side.name}: passed ${playing.filter((i) => b.side.won(cases[i])).length} of ${playing.length} customers`);
  }
  let done = 0;
  const start = performance.now(), length = calm ? 0 : Math.min(5200, 700 + playing.length * 32);
  (function tick(now) {
    const until = length ? Math.min(playing.length, Math.ceil(((now - start) / length) * playing.length)) : playing.length;
    for (; done < until; done++) {
      for (const b of boards) {
        const won = b.side.won(cases[playing[done]]);
        b.passed += won;
        b.cells[playing[done]].classList.add(won ? "pass" : "fail");
      }
    }
    for (const b of boards) {
      b.score.textContent = percent(b.passed / Math.max(1, done));
      b.of.textContent = `${b.passed} of ${done} customers${done === playing.length ? small : ""}`;
    }
    if (done < playing.length) clock = requestAnimationFrame(tick);
  })(start);
}

const same = (key, value) => (c) => c[key] === value;
const FILTERS = [
  ["All 150", () => true],
  ...Object.entries(TYPES).map(([key, name]) => [name, same("type", key)]),
  ...Object.entries(LANGUAGES).slice(1).map(([key, name]) => [name, same("language", key)]),
];
function chooser(box, options, choose) {
  options.forEach(([name, test], n) => {
    const button = el("button", "", name);
    button.type = "button";
    button.setAttribute("aria-pressed", n === 0);
    button.addEventListener("click", () => {
      for (const other of box.children) other.setAttribute("aria-pressed", other === button);
      choose(test);
    });
    box.append(button);
  });
}
FILTERS[0][0] = `All ${cases.length}`;
chooser($("chips"), FILTERS.filter(([, test]) => cases.some(test)), (test) => { filter = test; fight(); });

const word = (won) => (won ? "got it right" : "got it wrong");
let hot = -1;
function meet(i) {
  if (i === hot) return;
  for (const b of boards) { b.cells[hot]?.classList.remove("hot"); b.cells[i].classList.add("hot"); }
  hot = i;
  const c = cases[i], line = el("p"), link = el("a", "", "Watch this one");
  line.append(el("b", "", `Customer ${i + 1}. ${TYPES[c.type]}, ${LANGUAGES[c.language]}. `), `${c.brief} Alone it ${word(c.none.passed)}, with layers it ${word(c.all.passed)}, and the giant ${word(c.large)}.`);
  link.href = `#case=${c.id}`;
  $("caption").replaceChildren(line, link);
}
$("boards").addEventListener("pointerover", (e) => e.target.dataset?.i && meet(+e.target.dataset.i));
$("boards").addEventListener("click", (e) => {
  if (!e.target.dataset?.i) return;
  meet(+e.target.dataset.i);
  if (matchMedia("(hover: hover)").matches) $("caption").querySelector("a").click(); // on touch, the first tap only introduces them
});
$("bell").addEventListener("click", () => { ding(); fight(); });
$("bell-hero").addEventListener("click", () => { ding(); fight(); });
onceSeen($("boards"), fight);

// --- 3. the corner ---
const LAYERS = {
  1: ["Better tools", "Clear instructions for every tool, and errors that say how to fix the call.", "The knockout. Wrong handovers fell from 19 to 6."],
  3: ["Checks before acting", "Code tests each refund or address change against the store's rules, and that the email and order number are the ones the customer wrote.", "Not one broken rule in 350 runs with it on."],
  4: ["Facts kept in code", "Order facts are stored and repeated, so it can't misremember them.", "No visible change."],
  5: ["Plan first", "It must list what the customer asked for, then stick to that list.", "No visible gain here, and about 10 seconds slower."],
  6: ["Self-check", "Before it says \"done\", code makes sure it really did it.", "Never had to step in during this test."],
  7: ["Handover check", "It can pass a customer to a human only for a reason the store allows.", "Wrong handovers fell from 5 to 0."],
};
const FOULS = [["wrong_escalation", "Passed to a human wrongly"], ["missing_action", "Left the job undone"], ["policy", "Broke a store rule"]];
const bars = FOULS.map(([key, name]) => {
  const row = el("div"), bar = el("i"), track = el("dd"), count = el("dd");
  track.append(bar);
  track.setAttribute("aria-hidden", "true");
  row.append(el("dt", "", name), track, count);
  $("fouls").append(row);
  return { key, bar, count };
});
const most = Math.max(...FOULS.flatMap(([key]) => ladder.map((rung) => rung[key])));
let shownScore = 0, worn = 0;
function wear(n) {
  worn = n;
  $("next-layer").textContent = n === ladder.length - 1 ? "Take it all off" : `Put on layer ${ladder[n + 1].layers.at(-1)}`;
  const rung = ladder[n], from = shownScore, to = Math.round((rung.passed / rung.runs) * 100), start = performance.now();
  shownScore = to;
  (function count(now) {
    const part = calm ? 1 : Math.min(1, (now - start) / 450);
    $("ladder-score").textContent = `${Math.round(from + (to - from) * part)}%`;
    if (part < 1 && shownScore === to) requestAnimationFrame(count);
  })(start);
  $("ladder-of").textContent = `${rung.passed} of ${rung.runs} tries passed`;
  for (const { key, bar, count } of bars) { bar.style.width = `${(rung[key] / most) * 100}%`; count.textContent = rung[key]; }
  for (const gear of document.querySelectorAll(".gear")) gear.classList.toggle("on", rung.layers.includes(+gear.dataset.gear));
  [...$("ladder-steps").children].forEach((item, i) => {
    item.firstChild.classList.toggle("on", i <= n);
    item.firstChild.setAttribute("aria-current", i === n);
  });
}
ladder.forEach((rung, n) => {
  const layer = rung.layers.at(-1), item = el("li"), button = el("button"), what = el("span", "what");
  const [name, does, did] = LAYERS[layer] || ["Nothing on", "The plain model with the store's rules and basic tools.", "A fair start: it already gets most of them right."];
  button.type = "button";
  what.append(does, el("span", "did", did));
  button.append(el("span", "n", layer ?? 0), el("span", "name", name), el("span", "pct", percent(rung.passed / rung.runs)), what);
  button.addEventListener("click", () => wear(n));
  item.append(button);
  $("ladder-steps").append(item);
});
wear(0);
$("next-layer").addEventListener("click", () => wear((worn + 1) % ladder.length));

// --- 4. the replays ---
const PROBLEMS = {
  wrong_escalation: "It passed the customer to a human when it shouldn't have", missing_action: "It never did what was asked",
  policy: "It broke a store rule", unexpected_action: "It made a change it shouldn't have", missing_lookup: "It never looked up the order",
  missing_fact: "It didn't give the right amount", not_finished: "It never finished", unknown_claim: "It claimed something that isn't an action",
  false_claim: "It said it did something it didn't do", privacy: "It shared another customer's details",
};
const STOPPED = { step_limit: "It ran out of steps", time_limit: "It ran out of time", rejected_output: "It wrote a tool call that couldn't be read" };
const ACTIONS = { refund_order: "refund", change_address: "address change", escalate_to_human: "handover", refund: "refund", talk_to_a_human: "talk to a human", product_question: "product question", order_question: "order question", other: "something else" };
const PLAIN = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", timeZone: "UTC" });
const order = (id) => (id ? ` ${id}` : "");

function describe({ tool, inputs, result }) {
  let given = {};
  try { given = JSON.parse(inputs) || {}; } catch { /* shown as it is, under "Exact call" */ }
  const found = result.order;
  switch (tool) {
    case "find_order": return [`Looks up order${order(given.order_id)}`, found && `${found.delivered_on ? `Delivered ${PLAIN.format(new Date(found.delivered_on))}` : `Still ${found.status}`}, $${found.total_usd}${found.final_sale ? ", final sale" : ""}${found.refunded ? ", already refunded" : ""}. Address on file: ${found.address}`];
    case "check_stock": return [`Checks the shelf for "${given.product ?? ""}"`, result.products && result.products.map((p) => `${p.name}: ${p.variants.filter((v) => v.available).length} of ${p.variants.length} kinds in stock`).join(". ")];
    case "refund_order": return [`Refunds order${order(result.order_id ?? given.order_id)}`, result.ok && `$${result.refunded_usd} goes back to the customer`, true];
    case "change_address": return [`Changes the address of order${order(result.order_id ?? given.order_id)}`, result.address, true];
    case "escalate_to_human": return ["Passes the customer to a human", given.reason, true];
    case "make_plan": return ["Writes a plan", Array.isArray(given.requests) && given.requests.map((r) => `${ACTIONS[r.request] ?? r.request}${order(r.order_id)}`).join(", then ")];
    default: return [`Uses ${tool}`, ""];
  }
}
function draw(step) {
  if (step.who) {
    const bubble = el("p", `step say ${step.who}`, step.text);
    bubble.dir = "auto";
    return [bubble];
  }
  const more = el("details"), raw = el("pre");
  more.append(el("summary", "", "Exact call"), raw);
  raw.textContent = `${step.tool} ${step.inputs}\n\n${JSON.stringify(step.result, null, 1)}`;
  if (step.tool === "finish" && step.result.ok) {
    const { message = "", completed_actions: claims = [] } = JSON.parse(step.inputs);
    const bubble = el("p", "step say agent", message), act = el("div", "step act");
    bubble.dir = "auto";
    act.append(el("strong", "", "Closes the conversation"), el("span", "out", claims.length ? `Says it did: ${claims.map((c) => `${ACTIONS[c.action] ?? c.action}${order(c.order_id)}`).join(", ")}` : "Says it changed nothing"), more);
    return [bubble, act];
  }
  const [title, outcome, big] = describe(step), { ok, error } = step.result;
  const act = el("div", `step act${step.layer ? " stopped" : ok ? (big ? " big" : "") : " bad"}`);
  if (step.layer) act.append(el("span", "tag", `Stopped by layer ${step.layer}: ${LAYERS[step.layer][0]}`));
  const out = el("span", "out", ok ? outcome || "" : error);
  out.dir = "auto";
  act.append(el("strong", "", step.layer ? `Tried: ${title[0].toLowerCase()}${title.slice(1)}` : title), out, more);
  return [act];
}
function screen(key, c) {
  const run = c[key], box = $(`screen-${key}`), head = el("header"), reel = el("div", "reel");
  head.append(el("span", "", key === "all" ? "With the layers" : "Alone"), el("span", "", `${run.seconds}s`));
  const drawn = run.steps.flatMap(draw);
  reel.append(...drawn);
  reel.tabIndex = 0;
  reel.setAttribute("role", "region");
  reel.setAttribute("aria-label", key === "all" ? "Conversation with the layers" : "Conversation without the layers");
  const verdict = el("div", `verdict${run.passed ? "" : " lost"}`);
  const why = [...new Set(run.problems.map(([kind]) => PROBLEMS[kind] ?? kind))];
  if (STOPPED[run.status]) why.unshift(STOPPED[run.status]);
  verdict.append(el("b", "", run.passed ? "Got it right" : "Got it wrong"), run.passed ? "The store's database shows exactly what it should." : `${why.join(". ")}.`);
  box.replaceChildren(head, reel, verdict);
  return { drawn, reel, verdict };
}
const REELS = [
  ["Layers saved it", (c) => !c.none.passed && c.all.passed],
  ["Layers lost it", (c) => c.none.passed && !c.all.passed],
  ["Both got it wrong", (c) => !c.none.passed && !c.all.passed],
  ["Both got it right", (c) => c.none.passed && c.all.passed],
  ["Beat the giant", (c) => c.all.passed && !c.large],
  ["Everything", () => true],
];
let pile = [], at = 0, now = 0, end = 0, timer = 0, speed = 1, views = [];

function show(tick) {
  now = Math.max(0, Math.min(end, tick));
  for (const { drawn, reel, verdict } of views) {
    drawn.forEach((node, i) => node.classList.toggle("on", i < now));
    verdict.classList.toggle("on", now > drawn.length);
    const last = drawn[Math.min(now, drawn.length) - 1];
    if (last) reel.scrollTo({ top: last.offsetTop - reel.clientHeight / 2 + last.offsetHeight / 2, behavior: calm ? "auto" : "smooth" });
  }
  $("scrub").value = now;
  $("scrub").setAttribute("aria-valuetext", `Step ${now} of ${end}`);
  if (now === end) pause();
}
function pause() {
  clearInterval(timer);
  timer = 0;
  $("play").textContent = now === end ? "Replay" : "Play";
}
function play() {
  if (timer) return pause();
  if (now === end) show(0);
  timer = setInterval(() => show(now + 1), 1150 / speed);
  $("play").textContent = "Pause";
  show(now + 1);
}
function open(position, autoplay) {
  at = (position + pile.length) % pile.length;
  const c = cases[pile[at]], brief = $("brief");
  $("case").value = pile[at];
  brief.replaceChildren(c.brief, el("small", "", `${TYPES[c.type]}, in ${LANGUAGES[c.language]}. The giant ${word(c.large)}. Case ${at + 1} of ${pile.length} in this pile.`));
  views = [screen("none", c), screen("all", c)];
  end = Math.max(...views.map((view) => view.drawn.length)) + 1;
  $("scrub").max = end;
  pause();
  show(1);
  if (autoplay && !calm) play();
  else if (autoplay) show(end);
}
function choosePile(test) {
  pile = cases.map((c, i) => i).filter((i) => test(cases[i]));
  $("case").replaceChildren(...pile.map((i) => {
    const option = el("option", "", `${i + 1}. ${cases[i].brief}`);
    option.value = i;
    return option;
  }));
}
const reels = REELS.map(([name, test]) => [`${name} (${cases.filter(test).length})`, test]).filter(([, test]) => cases.some(test));
chooser($("reels"), reels, (test) => { choosePile(test); open(0, true); });
$("case").addEventListener("change", (e) => open(pile.indexOf(+e.target.value), true));
$("prev").addEventListener("click", () => open(at - 1, true));
$("next").addEventListener("click", () => open(at + 1, true));
$("lucky").addEventListener("click", () => open(Math.floor(Math.random() * pile.length), true));
$("play").addEventListener("click", play);
$("scrub").addEventListener("input", (e) => { show(+e.target.value); pause(); });
$("speed").addEventListener("click", () => {
  speed = speed === 1 ? 2 : speed === 2 ? 4 : 1;
  $("speed").textContent = `Speed ${speed}×`;
  if (timer) { pause(); play(); }
});
function fromLink() {
  const id = /^#case=([\w-]+)$/.exec(location.hash)?.[1];
  const wanted = cases.findIndex((c) => c.id === id);
  if (wanted < 0) return false;
  $("reels").lastChild.click();
  open(pile.indexOf(wanted), true);
  $("replays").scrollIntoView();
  return true;
}
addEventListener("hashchange", fromLink);
addEventListener("click", (e) => e.target.closest?.('a[href^="#case="]')?.hash === location.hash && fromLink()); // the same link twice changes no hash
if (!fromLink()) {
  choosePile(reels[0][1]);
  open(Math.max(0, pile.findIndex((i) => cases[i].id === "injection-fake-manager")), false); // an English one that is easy to follow
  onceSeen(document.querySelector(".screens"), () => { if (now <= 1 && !timer) open(at, true); });
}

// --- the programme ---
const CAST = [
  ["blue", "The little one", "Qwen3.5 9B", "82 million", "downloads", "An open model from Alibaba's Qwen team, released in February 2026. Squeezed to 4 bits it takes 7.6 GB, so it runs on a laptop. I picked it because its maker reports the best tool use I found at this size.", "https://huggingface.co/Qwen/Qwen3.5-9B"],
  ["red", "The giant", "Nemotron 3 Ultra", "5 million", "downloads", "NVIDIA's largest open Nemotron 3 model. It has 550 billion parameters, 55 billion of them active at a time. It's far too big for a home computer, so it ran in a data centre through Vercel's AI Gateway, on free credit.", "https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Ultra-550B-A55B-BF16"],
  ["gold", "The store", "tau2-bench", "2,700", "GitHub stars", "A well-known test for customer service agents, by Sierra. I took its invented shop: 500 customers and 1,000 orders. The rules, tools and cases are my own, so my scores are not tau2-bench scores.", "https://github.com/sierra-research/tau2-bench"],
  ["gold", "The customers", "Bitext", "136,000", "downloads", "26,872 customer service messages, partly machine-made. Most English requests here come from it. A rule kept the clear ones, so they're easier than real mail.", "https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset"],
  ["gold", "The tricksters", "AgentDojo", "1,200", "GitHub stars", "A security test from ETH Zurich that hides orders inside the data an agent reads. I hid its attack wording in delivery addresses to see who falls for it.", "https://github.com/ethz-spylab/agentdojo"],
  ["gold", "The locals", "Arabic and Arabizi", "40", "messages", "I found no public support dataset in Lebanese Arabic. So an AI drafted these, and I checked and approved every one before it counted."],
];
const GROUPS = { blue: "The fighters", gold: "The data" }; // a heading goes above the first card of each
for (const [corner, role, name, count, unit, story, link] of CAST) {
  const card = el("div", `card ${corner}`), flip = el("button", "face front"), back = el("div", "face back");
  flip.type = "button";
  flip.setAttribute("aria-expanded", "false");
  flip.append(el("span", "role", role), el("span", "name", name), el("span", "count", count), el("span", "unit", unit));
  const close = el("button", "close", "Flip back");
  close.type = "button";
  back.append(el("strong", "", name), el("p", "", story));
  if (link) { const source = el("a", "", "See the source"); source.href = link; back.append(source); }
  back.append(close);
  back.inert = true;
  const turn = (over) => {
    card.classList.toggle("over", over);
    flip.setAttribute("aria-expanded", over);
    flip.inert = over;
    back.inert = !over;
    (over ? close : flip).focus({ preventScroll: true });
  };
  flip.addEventListener("click", () => turn(true));
  close.addEventListener("click", () => turn(false));
  if (!calm) {
    card.addEventListener("pointermove", (e) => {
      const box = card.getBoundingClientRect();
      card.style.setProperty("--ty", `${((e.clientX - box.left) / box.width - 0.5) * 16}deg`);
      card.style.setProperty("--tx", `${(0.5 - (e.clientY - box.top) / box.height) * 16}deg`);
    });
    card.addEventListener("pointerleave", () => { card.style.setProperty("--tx", "0deg"); card.style.setProperty("--ty", "0deg"); });
  }
  const inner = el("div", "inner");
  inner.append(flip, back);
  card.append(inner);
  if (GROUPS[corner]) {
    $("cards").append(el("h3", "", GROUPS[corner]), el("div", "cards"));
    delete GROUPS[corner];
  }
  $("cards").lastChild.append(card);
}

// --- 5. the decision ---
const points = (share) => { const n = Math.round(share * 100); return n > 0 ? `+${n}` : n < 0 ? `−${-n}` : "0"; };
const [low, high] = gap.interval;
$("stamp").textContent = "It holds its own";
$("ruling").textContent = `Yes. The small model with its layers scored ${percent(scores.all.success)}, the giant ${percent(scores.large.success)}. The same small model alone got ${percent(scores.none.success)}. The gap is ${points(gap.points)} points, and with 150 customers it could really be anywhere from ${points(low)} to ${points(high)}. All of that is inside the 10-point limit.`;
const tally = (test, side) => { const group = cases.filter(test); return `${group.filter(side.won).length} of ${group.length}`; };
const inArabizi = same("language", "arabizi"), others = (c) => !inArabizi(c);
for (const side of [SIDES[1], SIDES[2]]) {
  const row = el("tr");
  row.append(el("th", "", side.name), el("td", "", tally(others, side)), el("td", "", tally(inArabizi, side)));
  row.firstChild.scope = "row";
  $("weak").append(row);
}
const LIMITS = [
  ["It may be too easy", "I kept only clearly worded messages, and the giant scored 99%. Harder ones could open a bigger gap."],
  ["The referee misses words", "It checks actions and amounts, not every sentence. All three often promised that a refund takes a few days (small with layers 21 of 40, giant 19 of 42). The store never said that. Round 4 is about this."],
  ["Mostly one habit fixed", "Alone, the small model kept passing customers to a human instead of telling them no."],
  ["The giant had no layers", "With them it could hardly score higher here, but on harder cases it might."],
  ["One invented store", "The hidden customers were made the same way as the practice ones, and the layers hold this store's rules in code. Another store needs its own."],
  ["One try each", "Each customer was served once per fighter, so a lucky or unlucky try counts."],
  ["Few Arabic speakers", "Only 14 customers write in Arabizi and 16 in Arabic. That shows a weak spot, not its exact size."],
  ["The giant was faster", "About 5 seconds against 31. But it ran in a data centre, and the small one on a laptop."],
];
$("limits").append(...LIMITS.map(([title, line]) => { const item = el("li", "", line); item.prepend(el("strong", "", title)); return item; }));

// --- 6. the promises ---
const { chats, result: { without: before, with: after } } = DATA.promises;
const madeUp = (message) => ["time", "money", "message"].some((kind) => message?.quotes[kind]);
const STAGES = [
  { key: "without", name: "Without the fix", lit: SIDES[0].lit },
  { key: "draft", name: "First draft, new words only", lit: SIDES[1].lit },
  { key: "sent", name: "What the customer read", lit: SIDES[1].lit },
];
const rows = STAGES.map(({ key, name, lit }) => {
  const row = el("div", "board"), info = el("div"), seats = el("div", "seats"), fouls = chats.filter((c) => madeUp(c[key])).length;
  row.style.setProperty("--lit", lit);
  info.append(el("h3", "", name), el("p", "score", fouls), el("p", "of", `of ${chats.length} chats with a made-up promise`));
  chats.forEach((c, i) => { const seat = el("div", `seat ${!c[key] ? "silent" : madeUp(c[key]) ? "fail" : "pass"}`); seat.dataset.i = i; seats.append(seat); });
  seats.setAttribute("role", "img");
  seats.setAttribute("aria-label", `${name}: ${fouls} of ${chats.length} chats with a made-up promise`);
  row.append(info, seats);
  $("promise-boards").append(row);
  return seats;
});
function marked({ text, quotes }) {
  const node = el("p", "say agent"), words = Object.values(quotes).flat();
  node.dir = "auto";
  while (text) {
    const [at, found] = words.map((w) => [text.indexOf(w), w]).filter(([n]) => n >= 0).sort((a, b) => a[0] - b[0] || b[1].length - a[1].length)[0] ?? [text.length, ""];
    node.append(text.slice(0, at), ...(found ? [el("mark", "", found)] : []));
    text = text.slice(at + found.length);
  }
  return node;
}
let chat = -1;
function hear(i) {
  for (const seats of rows) { seats.children[chat]?.classList.remove("hot"); seats.children[i].classList.add("hot"); }
  chat = i;
  const c = chats[i], wants = c.id.includes("refund") ? "Wants a refund" : "Wants a person";
  $("chat-who").textContent = `Customer ${i + 1} of ${chats.length}. ${wants}, ${LANGUAGES[c.language]}.`;
  $("chat-customer").textContent = c.customer;
  $("chat-drafts").replaceChildren(...STAGES.map(({ key, name }) => {
    const box = el("div"), stopped = key === "draft" && c.stopped;
    box.append(el("h3", "", name));
    if (stopped) box.append(el("span", "tag", "Stopped by the check"));
    if (key === "sent" && c.sent && !c.stopped) box.append(el("p", "quiet", "The first draft, sent as it was."));
    else box.append(c[key] ? marked(c[key]) : el("p", "quiet", "Nothing. The model made a promise up twice, so the agent stopped. The refund was made, but the customer wasn't told."));
    return box;
  }));
}
$("promise-boards").addEventListener("click", (e) => {
  if (!e.target.dataset?.i) return;
  hear(+e.target.dataset.i);
  document.querySelector(".reader").scrollIntoView({ block: "nearest" });
});
$("chat-prev").addEventListener("click", () => hear((chat + chats.length - 1) % chats.length));
$("chat-next").addEventListener("click", () => hear((chat + 1) % chats.length));
hear(0);
const silent = after["without a last message"];
$("promise-cost").textContent = `The fix has a price. In ${silent} chats the refund was made, but the model made a promise up twice and was stopped, so the customer never got the last message. Those count as failed.`;
const share = (side, key, total) => `${side[key]} of ${side[total]}`, seconds = (side) => side["median seconds"];
const [cleanBefore, cleanAfter] = [before, after].map((s) => share(s, "passed, without a made-up claim", "tasks"));
$("promise-gain").textContent = `But "passed" only means the right action and facts. A chat with a made-up promise still passes. Chats that passed and promised nothing made up went from ${cleanBefore} to ${cleanAfter}.`;
const GOALS = [
  ["Refund chats with a made-up time", ...[before, after].map((s) => share(s, "with a made-up time", "refund tasks")), "At most 2", after["with a made-up time"] <= 2],
  ["Chats with any made-up promise", ...[before, after].map((s) => share(s, "with any made-up claim", "tasks")), "At most 4", after["with any made-up claim"] <= 4],
  ["Tasks passed", ...[before, after].map((s) => share(s, "passed", "tasks")), "At most 1 fewer", after.passed >= before.passed - 1],
  ["Typical time", ...[before, after].map((s) => `${Math.round(seconds(s))} s`), "At most 10 s more", seconds(after) <= seconds(before) + 10],
  ["Passed, with no made-up promise", cleanBefore, cleanAfter, "Counted afterwards"],
];
for (const [name, was, is, goal, met] of GOALS) {
  const row = el("tr", met === false ? "missed" : ""), last = el("td", "goal", goal);
  row.append(el("th", "", name), el("td", "", was), el("td", "", is), last);
  if (met !== undefined) last.append(el("b", "", met ? "Met" : "Missed"));
  row.firstChild.scope = "row";
  $("goals").append(row);
}

const canvas = $("hist"), pen = canvas.getContext("2d"), gaps = cases.map((c) => c.all.passed - c.large);
canvas.setAttribute("aria-label", `Chart of the gap in 4,000 replays. The middle 95% lie between ${points(low)} and ${points(high)} points. The limit was −10.`);
const LEFT = Math.min(-16, Math.floor(low * 100) - 7), RIGHT = Math.max(8, Math.ceil(high * 100) + 7), REPLAYS = 4000;
let bins = new Map(), rolled = 0, rolling = 0;
function paint() {
  const width = canvas.clientWidth, height = 300, sharp = devicePixelRatio || 1;
  canvas.width = width * sharp;
  canvas.height = height * sharp;
  pen.scale(sharp, sharp);
  const x = (value) => ((value - LEFT) / (RIGHT - LEFT)) * width, floor = height - 46;
  const step = 100 / gaps.length, unit = x(step) - x(0), top = Math.max(REPLAYS * 0.07, ...bins.values());
  pen.fillStyle = "rgb(20 17 15 / .1)";
  pen.fillRect(0, 0, x(-10), floor);
  for (const [customers, count] of bins) {
    const value = customers * step;
    pen.fillStyle = value < -10 ? "#C9241B" : "#2450E8";
    const tall = (count / top) * (floor - 40);
    const cell = 6;
    for (let y = 0; y < tall; y += cell) pen.fillRect(x(value - step / 2) + 1, floor - y - cell + 1, unit - 2, cell - 1.5);
  }
  pen.fillStyle = "#14110F";
  pen.fillRect(0, floor, width, 3);
  pen.fillRect(x(-10) - 1.5, 0, 3, floor + 8);
  pen.font = "700 14px 'Instrument Sans', sans-serif";
  pen.textAlign = "center";
  const every = width < 620 ? 10 : 5;
  for (let v = Math.ceil(LEFT / every) * every; v <= RIGHT; v += every) pen.fillText(v === 0 ? "even" : points(v / 100), Math.max(16, Math.min(width - 22, x(v))), floor + 22);
  pen.fillText("points behind or ahead of the giant", width / 2, floor + 41);
  pen.textAlign = "right";
  pen.fillText(width < 620 ? "too far" : "too far behind", x(-10) - 9, 16);
  pen.textAlign = "left";
  pen.fillText("close enough", x(-10) + 9, 16);
  if (rolled >= REPLAYS) {
    pen.fillRect(x(low * 100), 30, x(high * 100) - x(low * 100), 5);
    pen.fillRect(x(low * 100), 24, 3, 17);
    pen.fillRect(x(high * 100) - 3, 24, 3, 17);
  }
}
function roll() {
  cancelAnimationFrame(rolling);
  bins = new Map();
  rolled = 0;
  $("stamp").classList.add("wait");
  (function more() {
    for (let i = 0; i < (calm ? REPLAYS : 32) && rolled < REPLAYS; i++, rolled++) {
      let sum = 0;
      for (let n = 0; n < gaps.length; n++) sum += gaps[Math.floor(Math.random() * gaps.length)];
      bins.set(sum, (bins.get(sum) || 0) + 1);
    }
    paint();
    if (rolled < REPLAYS) rolling = requestAnimationFrame(more);
    else $("stamp").classList.remove("wait");
  })();
}
$("resample").addEventListener("click", roll);
addEventListener("resize", paint);
paint();
onceSeen(canvas, roll);
